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

const PALETTE = ["#171717", "#0F766E", "#B45309", "#57534E", "#BE123C", "#047857", "#6D28D9"];

const TOOLTIP_STYLE = {
  backgroundColor: "#FFFFFF",
  border: "1px solid #D0D0CA",
  borderRadius: "6px",
  fontSize: "12px",
  color: "#171717",
  boxShadow: "0 2px 6px rgba(0, 0, 0, 0.06)",
};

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
    data.slice(0, 10).some(
      (row) =>
        typeof row[col] === "number" ||
        (!Number.isNaN(Number(row[col])) && row[col] !== "" && row[col] !== null)
    )
  );
  const categoricalCols = columns.filter((col) => !numericCols.includes(col));

  const chartType =
    chartConfig.chart_type ||
    (data.length === 1 && numericCols.length >= 1 ? "metric" : "bar");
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
            <div key={col} className="rounded-lg border border-line bg-surface px-4 py-3.5">
              <div className="text-[11px] font-medium text-ink-muted">
                {col.replace(/_/g, " ")}
              </div>
              <div className="tabular-nums mt-1 font-mono text-2xl font-semibold tracking-tight text-ink">
                {formatted}
              </div>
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
    <section className="rounded-lg border border-line bg-surface">
      <div className="flex items-center justify-between border-b border-line px-4 py-2.5">
        <h3 className="text-xs font-medium text-ink">
          {chartConfig.title || `${yKey.replace(/_/g, " ")} by ${xKey.replace(/_/g, " ")}`}
        </h3>
        <span className="rounded border border-line bg-panel px-1.5 py-0.5 font-mono text-[10px] text-ink-secondary">
          {chartType.replace(/_/g, " ")}
        </span>
      </div>

      <div className="h-72 w-full p-4">
        <ResponsiveContainer width="100%" height="100%">
          {chartType === "line" ? (
            <LineChart data={rows} margin={{ top: 8, right: 20, left: 4, bottom: 18 }}>
              <CartesianGrid stroke="#E4E4E0" strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey={xKey}
                tick={{ fill: "#52524E", fontSize: 11 }}
                axisLine={{ stroke: "#D0D0CA" }}
                tickLine={false}
              />
              <YAxis
                tick={{ fill: "#52524E", fontSize: 11 }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip contentStyle={TOOLTIP_STYLE} />
              <Line
                type="monotone"
                dataKey={yKey}
                stroke="#0F766E"
                strokeWidth={2}
                dot={{ r: 3, fill: "#0F766E", strokeWidth: 0 }}
                activeDot={{ r: 4, fill: "#171717" }}
              />
            </LineChart>
          ) : chartType === "pie" ? (
            <PieChart>
              <Pie
                data={rows.slice(0, 8)}
                dataKey={yKey}
                nameKey={xKey}
                outerRadius={102}
                innerRadius={48}
                stroke="#FFFFFF"
                strokeWidth={2}
                label
              >
                {rows.slice(0, 8).map((_, idx) => (
                  <Cell key={idx} fill={PALETTE[idx % PALETTE.length]} />
                ))}
              </Pie>
              <Tooltip contentStyle={TOOLTIP_STYLE} />
            </PieChart>
          ) : chartType === "scatter" ? (
            <ScatterChart margin={{ top: 8, right: 20, left: 4, bottom: 18 }}>
              <CartesianGrid stroke="#E4E4E0" strokeDasharray="3 3" />
              <XAxis
                dataKey={xKey}
                type="number"
                tick={{ fill: "#52524E", fontSize: 11 }}
                axisLine={{ stroke: "#D0D0CA" }}
                tickLine={false}
              />
              <YAxis
                dataKey={yKey}
                type="number"
                tick={{ fill: "#52524E", fontSize: 11 }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip contentStyle={TOOLTIP_STYLE} />
              <Scatter data={rows} fill="#0F766E" />
            </ScatterChart>
          ) : chartType === "horizontal_bar" ? (
            <BarChart
              data={rows.slice(0, 12)}
              layout="vertical"
              margin={{ top: 4, right: 20, left: 60, bottom: 4 }}
            >
              <CartesianGrid stroke="#E4E4E0" strokeDasharray="3 3" horizontal={false} />
              <XAxis
                type="number"
                tick={{ fill: "#52524E", fontSize: 11 }}
                axisLine={{ stroke: "#D0D0CA" }}
                tickLine={false}
              />
              <YAxis
                type="category"
                dataKey={yKey === xKey ? xKey : categoricalCols[0] || xKey}
                tick={{ fill: "#52524E", fontSize: 11 }}
                axisLine={false}
                tickLine={false}
                width={110}
              />
              <Tooltip contentStyle={TOOLTIP_STYLE} />
              <Bar dataKey={numericCols[0] || yKey} fill="#171717" radius={[0, 3, 3, 0]} />
            </BarChart>
          ) : (
            <BarChart data={rows.slice(0, 15)} margin={{ top: 8, right: 20, left: 4, bottom: 20 }}>
              <CartesianGrid stroke="#E4E4E0" strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey={xKey}
                tick={{ fill: "#52524E", fontSize: 11 }}
                axisLine={{ stroke: "#D0D0CA" }}
                tickLine={false}
              />
              <YAxis
                tick={{ fill: "#52524E", fontSize: 11 }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip contentStyle={TOOLTIP_STYLE} />
              <Bar dataKey={yKey} fill="#171717" radius={[3, 3, 0, 0]} />
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>
    </section>
  );
}
