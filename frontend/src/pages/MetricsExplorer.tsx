import { useEffect, useMemo, useState } from "react";
import {
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, ModelArtifact } from "../api/client";

const PALETTE = [
  "#7c3aed",
  "#2563eb",
  "#059669",
  "#d97706",
  "#dc2626",
  "#0891b2",
  "#9333ea",
  "#ca8a04",
];

interface MetricPoint {
  t: number;
  value: number;
  name: string;
  version: string;
  experimentName: string | null;
}

function isNumericMetric(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function collectNumericMetricKeys(artifacts: ModelArtifact[]): string[] {
  const keys = new Set<string>();
  for (const artifact of artifacts) {
    if (!artifact.metrics) continue;
    for (const [key, value] of Object.entries(artifact.metrics)) {
      if (isNumericMetric(value)) keys.add(key);
    }
  }
  return [...keys].sort();
}

function formatMetricValue(key: string, value: number): string {
  if (key === "mdape" || key.includes("coverage")) {
    return `${(value * 100).toFixed(2)}%`;
  }
  return Number.isInteger(value) ? String(value) : value.toFixed(4);
}

function formatDate(ts: number): string {
  return new Date(ts).toLocaleString();
}

function MetricTooltip({
  active,
  payload,
  metricKey,
}: {
  active?: boolean;
  payload?: { payload: MetricPoint }[];
  metricKey: string;
}) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="bg-white border border-slate-200 rounded-lg shadow-sm px-3 py-2 text-xs">
      <p className="font-medium text-slate-900">{point.name}</p>
      <p className="text-slate-500">v{point.version}</p>
      {point.experimentName && (
        <p className="text-slate-500">{point.experimentName}</p>
      )}
      <p className="mt-1 text-slate-700">
        {metricKey}:{" "}
        <span className="font-medium tabular-nums">
          {formatMetricValue(metricKey, point.value)}
        </span>
      </p>
      <p className="text-slate-500">{formatDate(point.t)}</p>
    </div>
  );
}

function MetricChart({
  metricKey,
  artifacts,
  selectedNames,
  colorByName,
}: {
  metricKey: string;
  artifacts: ModelArtifact[];
  selectedNames: Set<string>;
  colorByName: Map<string, string>;
}) {
  const seriesByName = useMemo(() => {
    const grouped = new Map<string, MetricPoint[]>();
    for (const artifact of artifacts) {
      const value = artifact.metrics?.[metricKey];
      if (!isNumericMetric(value)) continue;
      const t = Date.parse(artifact.created_at);
      if (!Number.isFinite(t)) continue;
      const points = grouped.get(artifact.name) ?? [];
      points.push({
        t,
        value,
        name: artifact.name,
        version: artifact.version,
        experimentName: artifact.experiment_name,
      });
      grouped.set(artifact.name, points);
    }
    return grouped;
  }, [artifacts, metricKey]);

  const visibleNames = [...seriesByName.keys()]
    .filter((name) => selectedNames.has(name))
    .sort();

  if (visibleNames.length === 0) {
    return (
      <div className="bg-white border border-slate-200 rounded-lg p-4">
        <h2 className="text-sm font-medium text-slate-900 mb-2">{metricKey}</h2>
        <p className="text-sm text-slate-500 py-8 text-center">
          No data for selected models.
        </p>
      </div>
    );
  }

  return (
    <div className="bg-white border border-slate-200 rounded-lg p-4">
      <h2 className="text-sm font-medium text-slate-900 mb-4">{metricKey}</h2>
      <div className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          <ScatterChart margin={{ top: 8, right: 16, bottom: 8, left: 8 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis
              type="number"
              dataKey="t"
              scale="time"
              domain={["dataMin", "dataMax"]}
              tickFormatter={(ts) => new Date(ts).toLocaleDateString()}
              tick={{ fontSize: 11, fill: "#64748b" }}
            />
            <YAxis
              type="number"
              dataKey="value"
              tick={{ fontSize: 11, fill: "#64748b" }}
              tickFormatter={(v) => formatMetricValue(metricKey, v)}
            />
            <Tooltip
              content={<MetricTooltip metricKey={metricKey} />}
              cursor={{ strokeDasharray: "3 3" }}
            />
            {visibleNames.map((name) => (
              <Scatter
                key={name}
                name={name}
                data={seriesByName.get(name) ?? []}
                fill={colorByName.get(name) ?? "#7c3aed"}
              />
            ))}
          </ScatterChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export default function MetricsExplorer() {
  const [artifacts, setArtifacts] = useState<ModelArtifact[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedNames, setSelectedNames] = useState<Set<string>>(new Set());

  useEffect(() => {
    api.artifacts
      .list()
      .then((items) => {
        setArtifacts(items);
        setSelectedNames(new Set(items.map((a) => a.name)));
      })
      .finally(() => setLoading(false));
  }, []);

  const modelNames = useMemo(
    () => [...new Set(artifacts.map((a) => a.name))].sort(),
    [artifacts],
  );

  const metricKeys = useMemo(
    () => collectNumericMetricKeys(artifacts),
    [artifacts],
  );

  const colorByName = useMemo(() => {
    const map = new Map<string, string>();
    modelNames.forEach((name, index) => {
      map.set(name, PALETTE[index % PALETTE.length]);
    });
    return map;
  }, [modelNames]);

  const allSelected =
    modelNames.length > 0 &&
    modelNames.every((name) => selectedNames.has(name));
  const noneSelected = modelNames.every((name) => !selectedNames.has(name));

  function toggleName(name: string) {
    setSelectedNames((prev) => {
      const next = new Set(prev);
      if (next.has(name)) next.delete(name);
      else next.add(name);
      return next;
    });
  }

  function selectAll() {
    setSelectedNames(new Set(modelNames));
  }

  function selectNone() {
    setSelectedNames(new Set());
  }

  if (loading) {
    return (
      <div className="text-slate-500 py-12 text-center">Loading metrics...</div>
    );
  }

  return (
    <div>
      <h1 className="text-2xl font-semibold text-slate-900 mb-2">
        Metrics explorer
      </h1>
      <p className="text-sm text-slate-500 mb-6">
        Scatter plots of registered model metrics over time. Filter by model
        name to compare experiments.
      </p>

      {modelNames.length > 0 && (
        <div className="bg-white border border-slate-200 rounded-lg p-4 mb-6">
          <div className="flex items-center justify-between gap-4 mb-3">
            <h2 className="text-sm font-medium text-slate-900">Models</h2>
            <div className="flex gap-2 text-xs">
              <button
                type="button"
                onClick={selectAll}
                disabled={allSelected}
                className="text-violet-700 hover:text-violet-900 disabled:text-slate-300"
              >
                Select all
              </button>
              <span className="text-slate-300">|</span>
              <button
                type="button"
                onClick={selectNone}
                disabled={noneSelected}
                className="text-violet-700 hover:text-violet-900 disabled:text-slate-300"
              >
                Select none
              </button>
            </div>
          </div>
          <div className="flex flex-wrap gap-3">
            {modelNames.map((name) => (
              <label
                key={name}
                className="inline-flex items-center gap-2 text-sm text-slate-700 cursor-pointer"
              >
                <input
                  type="checkbox"
                  checked={selectedNames.has(name)}
                  onChange={() => toggleName(name)}
                  className="rounded border-slate-300 text-violet-600 focus:ring-violet-500"
                />
                <span
                  className="w-2.5 h-2.5 rounded-full shrink-0"
                  style={{ backgroundColor: colorByName.get(name) }}
                />
                {name}
              </label>
            ))}
          </div>
        </div>
      )}

      {metricKeys.length === 0 ? (
        <p className="text-slate-500 text-center py-12">
          No numeric metrics found in registered model artifacts.
        </p>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          {metricKeys.map((metricKey) => (
            <MetricChart
              key={metricKey}
              metricKey={metricKey}
              artifacts={artifacts}
              selectedNames={selectedNames}
              colorByName={colorByName}
            />
          ))}
        </div>
      )}
    </div>
  );
}
