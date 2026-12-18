"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ChartConfig } from "@/lib/types";

const PALETTE = ["#38bdf8", "#34d399", "#fbbf24", "#a78bfa", "#fb7185", "#60a5fa", "#2dd4bf"];

interface Props {
  data: Record<string, unknown>[];
  columns: string[];
  chartConfig: ChartConfig;
}

function toNumber(v: unknown): number {
  if (typeof v === "number") return v;
  const n = Number(v);
  return Number.isFinite(n) ? n : 0;
}

export function DataChart({ data, columns, chartConfig }: Props) {
  if (!data.length || !columns.length) return null;

  const numericCols = columns.filter((col) =>
    data.slice(0, 10).some((row) => typeof row[col] === "number" || (!Number.isNaN(Number(row[col])) && row[col] !== "" && row[col] !== null))
  );
  const categoricalCols = columns.filter((col) => !numericCols.includes(col));

  const chartType = chartConfig.chart_type || (data.length === 1 && numericCols.length >= 1 ? "metric" : "bar");
  const xKey =
    chartConfig.x_axis && columns.includes(chartConfig.x_axis)
      ? chartConfig.x_axis
      : categoricalCols[0] || columns[0];
  const yKey =
    chartConfig.y_axis && columns.includes(chartConfig.y_axis)
      ? chartConfig.y_axis
      : numericCols[0] || columns[1] || columns[0];

  const rows = data.slice(0, 30).map((row) => ({
    ...row,
    [yKey]: toNumber(row[yKey]),
    [xKey]: typeof row[xKey] === "number" ? row[xKey] : String(row[xKey] ?? ""),
  }));

  if (chartType === "metric" && data.length === 1) {
    return (
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {columns.map((col) => {
          const val = data[0][col];
          const formatted =
            typeof val === "number"
              ? val.toLocaleString(undefined, { maximumFractionDigits: 2 })
              : String(val ?? "—");
          return (
            <div key={col} className="rounded-xl border border-border bg-surface p-5">
              <div className="text-xs font-medium uppercase tracking-wider text-slate-400">
                {col.replace(/_/g, " ")}
              </div>
              <div className="mt-2 font-mono text-3xl font-semibold text-sky-300">{formatted}</div>
            </div>
          );
        })}
      </div>
    );
  }

  if (chartType === "table" || chartType === "none" || numericCols.length === 0) {
    return null;
  }

  return (
    <div className="rounded-xl border border-border bg-surface p-4">
      <div className="mb-3 flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
          {chartConfig.title || `${yKey} by ${xKey}`}
        </span>
        <span className="rounded-md border border-border bg-panel px-2 py-0.5 font-mono text-[10px] text-slate-400">
          {chartType}
        </span>
      </div>

      <div className="h-72 w-full">
        <ResponsiveContainer width="100%" height="100%">
          {chartType === "line" ? (
            <LineChart data={rows} margin={{ top: 8, right: 20, left: 4, bottom: 18 }}>
              <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
              <XAxis dataKey={xKey} tick={{ fill: "#94a3b8", fontSize: 11 }} />
              <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
              <Tooltip
                contentStyle={{ background: "#0f172a", border: "1px solid #334155", borderRadius: 8, fontSize: 12 }}
              />
              <Line type="monotone" dataKey={yKey} stroke="#38bdf8" strokeWidth={2.5} dot={{ r: 3 }} />
            </LineChart>
          ) : chartType === "pie" ? (
            <PieChart>
              <Pie data={rows.slice(0, 8)} dataKey={yKey} nameKey={xKey} outerRadius={105} label>
                {rows.slice(0, 8).map((_, idx) => (
                  <Cell key={idx} fill={PALETTE[idx % PALETTE.length]} />
                ))}
              </Pie>
              <Tooltip
                contentStyle={{ background: "#0f172a", border: "1px solid #334155", borderRadius: 8, fontSize: 12 }}
              />
            </PieChart>
          ) : chartType === "scatter" ? (
            <ScatterChart margin={{ top: 8, right: 20, left: 4, bottom: 18 }}>
              <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
              <XAxis dataKey={xKey} type="number" tick={{ fill: "#94a3b8", fontSize: 11 }} />
              <YAxis dataKey={yKey} type="number" tick={{ fill: "#94a3b8", fontSize: 11 }} />
              <Tooltip
                contentStyle={{ background: "#0f172a", border: "1px solid #334155", borderRadius: 8, fontSize: 12 }}
              />
              <Scatter data={rows} fill="#38bdf8" />
            </ScatterChart>
          ) : chartType === "horizontal_bar" ? (
            <BarChart data={rows.slice(0, 12)} layout="vertical" margin={{ top: 4, right: 20, left: 60, bottom: 4 }}>
              <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
              <XAxis type="number" tick={{ fill: "#94a3b8", fontSize: 11 }} />
              <YAxis type="category" dataKey={yKey === xKey ? xKey : categoricalCols[0] || xKey} tick={{ fill: "#94a3b8", fontSize: 11 }} width={110} />
              <Tooltip
                contentStyle={{ background: "#0f172a", border: "1px solid #334155", borderRadius: 8, fontSize: 12 }}
              />
              <Bar dataKey={numericCols[0] || yKey} fill="#38bdf8" radius={[0, 4, 4, 0]} />
            </BarChart>
          ) : (
            <BarChart data={rows.slice(0, 15)} margin={{ top: 8, right: 20, left: 4, bottom: 20 }}>
              <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
              <XAxis dataKey={xKey} tick={{ fill: "#94a3b8", fontSize: 11 }} />
              <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
              <Tooltip
                contentStyle={{ background: "#0f172a", border: "1px solid #334155", borderRadius: 8, fontSize: 12 }}
              />
              <Bar dataKey={yKey} fill="#38bdf8" radius={[4, 4, 0, 0]} />
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>
    </div>
  );
}
