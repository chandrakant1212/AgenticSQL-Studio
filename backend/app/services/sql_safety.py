"""
SQL Safety Validation Service (AST-hardened).

Enforces multi-layer read-only guarantees on every generated SQL query:
1. Pattern guardrails for destructive keywords, file I/O, and comment smuggling.
2. Single-statement enforcement (via both sqlparse and sqlglot).
3. True AST parsing and recursive node walk via sqlglot:
   - Root must be SELECT / UNION / INTERSECT / EXCEPT / Subquery.
   - Blocks write CTEs (e.g. WITH x AS (DELETE ... RETURNING *) SELECT ...).
   - Blocks dangerous Postgres/SQLite functions (pg_sleep, pg_read_file, etc.).
   - Extracts referenced tables and structured audit metadata.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any

import sqlparse

try:
    import sqlglot
    from sqlglot import exp

    HAS_SQLGLOT = True
except ImportError:  # pragma: no cover - graceful fallback
    sqlglot = None  # type: ignore[assignment]
    exp = None  # type: ignore[assignment]
    HAS_SQLGLOT = False

logger = logging.getLogger(__name__)

# Operations that are strictly blocked
BLOCKED_KEYWORDS = {
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "TRUNCATE",
    "CREATE", "GRANT", "REVOKE", "EXECUTE", "EXEC",
    "COPY", "VACUUM", "REINDEX", "CLUSTER", "COMMENT",
    "LOCK", "UNLOCK", "PREPARE", "DEALLOCATE",
    "ATTACH", "DETACH", "PRAGMA", "DISCARD",
}

# Patterns that indicate destructive operations or smuggling attempts
BLOCKED_PATTERNS = [
    r"\bINSERT\s+INTO\b",
    r"\bUPDATE\s+\w+\s+SET\b",
    r"\bDELETE\s+FROM\b",
    r"\bDROP\s+(TABLE|DATABASE|INDEX|VIEW|SCHEMA|SEQUENCE|FUNCTION|ROLE|USER|TRIGGER)\b",
    r"\bALTER\s+(TABLE|DATABASE|INDEX|VIEW|SCHEMA|SEQUENCE|ROLE|USER)\b",
    r"\bTRUNCATE\s+(TABLE\s+)?\w+",
    r"\bCREATE\s+(TABLE|DATABASE|INDEX|VIEW|SCHEMA|SEQUENCE|FUNCTION|ROLE|USER|TRIGGER)\b",
    r"\bGRANT\b",
    r"\bREVOKE\b",
    r"\bCOPY\b",
    r"\bATTACH\s+(DATABASE)?\b",
    r"\bDETACH\s+(DATABASE)?\b",
    r"\bPRAGMA\b",
    r"\bINTO\s+OUTFILE\b",
    r"\bINTO\s+DUMPFILE\b",
    r"\bLOAD\s+DATA\b",
    r"\bLOAD_EXTENSION\b",
    r";\s*(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE|COPY|PRAGMA|ATTACH)",
]

# Dangerous server-side functions (DoS / SSRF / file read / privilege escalation)
BLOCKED_FUNCTIONS = {
    "pg_sleep",
    "pg_read_file",
    "pg_read_binary_file",
    "pg_ls_dir",
    "pg_stat_file",
    "pg_write_file",
    "pg_terminate_backend",
    "pg_cancel_backend",
    "lo_import",
    "lo_export",
    "dblink",
    "dblink_exec",
    "dblink_connect",
    "query_to_xml",
    "set_config",
    "load_extension",
}

if HAS_SQLGLOT:
    ALLOWED_ROOT_TYPES = tuple(
        t
        for t in (
            getattr(exp, "Select", None),
            getattr(exp, "Union", None),
            getattr(exp, "Intersect", None),
            getattr(exp, "Except", None),
            getattr(exp, "Subquery", None),
        )
        if t is not None
    )
    FORBIDDEN_AST_TYPES = tuple(
        t
        for t in (
            getattr(exp, "Insert", None),
            getattr(exp, "Update", None),
            getattr(exp, "Delete", None),
            getattr(exp, "Drop", None),
            getattr(exp, "Alter", None),
            getattr(exp, "Create", None),
            getattr(exp, "Merge", None),
            getattr(exp, "Command", None),
            getattr(exp, "TruncateTable", None),
            getattr(exp, "Grant", None),
            getattr(exp, "Revoke", None),
            getattr(exp, "Into", None),
            getattr(exp, "Attach", None),
            getattr(exp, "Copy", None),
            getattr(exp, "Pragma", None),
        )
        if t is not None
    )
else:
    ALLOWED_ROOT_TYPES = ()
    FORBIDDEN_AST_TYPES = ()


@dataclass
class ValidationResult:
    """Result of SQL safety validation."""

    is_valid: bool
    cleaned_sql: str
    reason: str = ""
    engine: str = "sqlglot_ast" if HAS_SQLGLOT else "sqlparse_fallback"
    statement_type: str = ""
    referenced_tables: list[str] = field(default_factory=list)
    blocked_rule: str = ""
    checks_passed: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize validation metadata for audit trails and UI badges."""
        return {
            "is_valid": self.is_valid,
            "reason": self.reason,
            "engine": self.engine,
            "statement_type": self.statement_type,
            "referenced_tables": self.referenced_tables,
            "blocked_rule": self.blocked_rule,
            "checks_passed": self.checks_passed,
        }


def _extract_func_name(node: Any) -> str:
    """Safely extract lowercase SQL function name from a sqlglot node."""
    if exp is None:
        return ""
    if isinstance(node, exp.Anonymous):
        return (node.name or "").lower()
    if isinstance(node, exp.Func):
        try:
            sql_name = node.sql_name()
            if sql_name:
                return sql_name.lower()
        except Exception:
            pass
        return type(node).__name__.lower()
    return ""


def _parse_with_sqlglot(sql: str) -> tuple[list[Any] | None, str]:
    """Parse SQL into AST statements using postgres dialect, then generic fallback."""
    if not HAS_SQLGLOT or sqlglot is None:
        return None, "sqlglot_unavailable"
    last_err = ""
    for dialect in ("postgres", "sqlite", None):
        try:
            parsed = [s for s in sqlglot.parse(sql, read=dialect) if s is not None]
            return parsed, ""
        except Exception as e:
            last_err = str(e)
    return None, last_err


def validate_sql(sql: str) -> ValidationResult:
    """
    Validate a SQL query for read-only safety using pattern checks,
    single-statement enforcement, and recursive sqlglot AST inspection.
    """
    checks_passed: list[str] = []

    if not sql or not sql.strip():
        return ValidationResult(
            is_valid=False,
            cleaned_sql="",
            reason="Empty SQL query",
            blocked_rule="non_empty",
            checks_passed=checks_passed,
        )

    cleaned = sql.strip()
    clean_for_check = cleaned.rstrip(";").strip()
    checks_passed.append("non_empty")

    # Layer 1: Block known destructive / smuggling patterns (also catches comment payloads)
    for pattern in BLOCKED_PATTERNS:
        match = re.search(pattern, cleaned, re.IGNORECASE)
        if match:
            logger.warning("Blocked SQL pattern '%s' in: %s", match.group(), cleaned[:120])
            return ValidationResult(
                is_valid=False,
                cleaned_sql=cleaned,
                reason=f"Blocked operation detected: {match.group()}",
                blocked_rule="blocked_pattern",
                checks_passed=checks_passed,
            )
    checks_passed.append("pattern_scan")

    # Layer 2: Multi-statement check via sqlparse
    statements = [s for s in sqlparse.split(cleaned) if s.strip()]
    if len(statements) > 1:
        logger.warning("Multiple SQL statements detected: %d", len(statements))
        return ValidationResult(
            is_valid=False,
            cleaned_sql=cleaned,
            reason="Multiple SQL statements are not allowed. Only single queries are permitted.",
            blocked_rule="single_statement",
            checks_passed=checks_passed,
        )
    # Also block trailing semicolon followed by SQL comment (e.g. `SELECT 1; -- payload`)
    if re.search(r";\s*--", cleaned):
        return ValidationResult(
            is_valid=False,
            cleaned_sql=cleaned,
            reason="Trailing comment after semicolon is blocked for injection safety.",
            blocked_rule="comment_after_semicolon",
            checks_passed=checks_passed,
        )
    checks_passed.append("single_statement")

    # Layer 3: True AST validation via sqlglot
    referenced_tables: list[str] = []
    statement_type = ""
    engine_used = "sqlglot_ast"

    if HAS_SQLGLOT and exp is not None:
        parsed_asts, parse_err = _parse_with_sqlglot(clean_for_check)
        if parsed_asts is not None:
            if len(parsed_asts) == 0:
                return ValidationResult(
                    is_valid=False,
                    cleaned_sql=cleaned,
                    reason="Could not parse SQL query into an AST.",
                    blocked_rule="ast_parse",
                    checks_passed=checks_passed,
                )
            if len(parsed_asts) > 1:
                return ValidationResult(
                    is_valid=False,
                    cleaned_sql=cleaned,
                    reason="Multiple SQL statements are not allowed (AST check).",
                    blocked_rule="single_statement_ast",
                    checks_passed=checks_passed,
                )

            tree = parsed_asts[0]
            statement_type = type(tree).__name__.upper()

            # Root must be a read-only query node
            if not isinstance(tree, ALLOWED_ROOT_TYPES):
                logger.warning("Blocked root AST node: %s in: %s", statement_type, cleaned[:120])
                return ValidationResult(
                    is_valid=False,
                    cleaned_sql=cleaned,
                    reason=f"Only SELECT queries are allowed. Found AST node: {statement_type}",
                    statement_type=statement_type,
                    blocked_rule="root_read_only",
                    checks_passed=checks_passed,
                )
            checks_passed.append("ast_root_readonly")

            # Recursive AST walk: block write CTEs, DDL/DML sub-expressions, dangerous funcs
            cte_names = {
                cte.alias.lower()
                for cte in tree.find_all(exp.CTE)
                if cte.alias
            }
            seen_tables: set[str] = set()
            for node in tree.walk():
                if FORBIDDEN_AST_TYPES and isinstance(node, FORBIDDEN_AST_TYPES):
                    node_type = type(node).__name__.upper()
                    logger.warning("Blocked nested AST node %s in: %s", node_type, cleaned[:120])
                    return ValidationResult(
                        is_valid=False,
                        cleaned_sql=cleaned,
                        reason=f"Blocked write/DDL operation inside query AST: {node_type}",
                        statement_type=statement_type,
                        blocked_rule="nested_write_ast",
                        checks_passed=checks_passed,
                    )

                func_name = _extract_func_name(node)
                if func_name and func_name in BLOCKED_FUNCTIONS:
                    logger.warning("Blocked dangerous function '%s' in: %s", func_name, cleaned[:120])
                    return ValidationResult(
                        is_valid=False,
                        cleaned_sql=cleaned,
                        reason=f"Blocked unsafe SQL function: {func_name}",
                        statement_type=statement_type,
                        blocked_rule="dangerous_function",
                        checks_passed=checks_passed,
                    )

                if isinstance(node, exp.Table) and node.name:
                    tbl = node.name.lower()
                    if tbl not in cte_names and tbl not in seen_tables:
                        seen_tables.add(tbl)
                        referenced_tables.append(node.name)

            checks_passed.append("ast_deep_walk")
            checks_passed.append("dangerous_func_scan")
        else:
            # sqlglot couldn't parse (rare dialect edge case) — fail closed on non-SELECT
            logger.debug("sqlglot parse fallback (%s) for: %s", parse_err, cleaned[:100])
            engine_used = "sqlparse_fallback"
            first_word = clean_for_check.split()[0].upper() if clean_for_check.split() else ""
            if first_word not in ("SELECT", "WITH"):
                return ValidationResult(
                    is_valid=False,
                    cleaned_sql=cleaned,
                    reason=f"Query must start with SELECT or WITH. Found: {first_word}",
                    engine=engine_used,
                    blocked_rule="fallback_read_only",
                    checks_passed=checks_passed,
                )
            # Also catch dangerous functions via regex on fallback path
            for fn in BLOCKED_FUNCTIONS:
                if re.search(rf"\b{re.escape(fn)}\s*\(", cleaned, re.IGNORECASE):
                    return ValidationResult(
                        is_valid=False,
                        cleaned_sql=cleaned,
                        reason=f"Blocked unsafe SQL function: {fn}",
                        engine=engine_used,
                        blocked_rule="dangerous_function",
                        checks_passed=checks_passed,
                    )
            statement_type = first_word
            checks_passed.append("fallback_read_only")
    else:
        engine_used = "sqlparse_fallback"

    # Layer 4: Sanity cross-check with sqlparse statement type
    try:
        parsed_sp = sqlparse.parse(cleaned)
        for statement in parsed_sp:
            stmt_type = statement.get_type()
            if stmt_type and stmt_type not in ("SELECT", "UNKNOWN"):
                return ValidationResult(
                    is_valid=False,
                    cleaned_sql=cleaned,
                    reason=f"Only SELECT queries are allowed. Found: {stmt_type}",
                    engine=engine_used,
                    statement_type=stmt_type,
                    blocked_rule="sqlparse_type",
                    checks_passed=checks_passed,
                )
            if stmt_type == "UNKNOWN" and statement.tokens:
                first_token = str(statement.tokens[0]).strip().upper()
                if first_token not in ("WITH", "SELECT", "("):
                    return ValidationResult(
                        is_valid=False,
                        cleaned_sql=cleaned,
                        reason=f"Query must start with SELECT or WITH. Found: {first_token}",
                        engine=engine_used,
                        statement_type=first_token,
                        blocked_rule="sqlparse_start_token",
                        checks_passed=checks_passed,
                    )
    except Exception as e:
        logger.warning("sqlparse cross-check error: %s", e)

    logger.info(
        "SQL validation passed (%s, tables=%s): %s",
        engine_used, referenced_tables, cleaned[:100],
    )
    return ValidationResult(
        is_valid=True,
        cleaned_sql=cleaned,
        reason="",
        engine=engine_used,
        statement_type=statement_type or "SELECT",
        referenced_tables=referenced_tables,
        checks_passed=checks_passed,
    )
