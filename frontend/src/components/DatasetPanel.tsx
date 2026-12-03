import { useEffect, useState } from "react";
import { api, DatasetArtifact } from "../api/client";
import FeatureStatisticsPanel from "./FeatureStatisticsPanel";

interface LabelHistogramBin {
  start: number;
  end: number;
  count: number;
}

interface LabelStatistics {
  column?: string;
  present?: number;
  null_rate?: number;
  min?: number;
  max?: number;
  mean?: number;
  std?: number;
  p10?: number;
  p25?: number;
  p50?: number;
  p75?: number;
  p90?: number;
  histogram?: LabelHistogramBin[];
  derived?: Record<string, number>;
}

function SummaryChip({
  label,
  value,
}: {
  label: string;
  value: string | number;
}) {
  return (
    <div className="bg-white border border-slate-200 rounded-lg px-3 py-2 min-w-[120px]">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="text-lg font-semibold text-slate-900">{value}</p>
    </div>
  );
}

function formatNumber(value: number | undefined | null, digits = 2): string {
  if (value === null || value === undefined) return "—";
  return Number.isInteger(value) ? String(value) : value.toFixed(digits);
}

function LabelStatisticsPanel({
  labelStats,
  targetColumn,
}: {
  labelStats: LabelStatistics;
  targetColumn: string | null;
}) {
  const histogram = labelStats.histogram ?? [];
  const maxCount = histogram.reduce((max, bin) => Math.max(max, bin.count), 0);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-3">
        <SummaryChip
          label="Target"
          value={targetColumn ?? labelStats.column ?? "—"}
        />
        <SummaryChip label="Present" value={labelStats.present ?? 0} />
        <SummaryChip
          label="Null rate"
          value={
            labelStats.null_rate != null
              ? `${(labelStats.null_rate * 100).toFixed(1)}%`
              : "—"
          }
        />
        <SummaryChip label="P50" value={formatNumber(labelStats.p50)} />
        <SummaryChip label="Mean" value={formatNumber(labelStats.mean)} />
        {labelStats.derived?.rate_p50 != null && (
          <SummaryChip
            label="Rate P50 ($)"
            value={formatNumber(labelStats.derived.rate_p50)}
          />
        )}
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm">
        <div className="bg-slate-50 rounded p-3">
          <p className="text-xs text-slate-500">Min</p>
          <p className="font-mono">{formatNumber(labelStats.min)}</p>
        </div>
        <div className="bg-slate-50 rounded p-3">
          <p className="text-xs text-slate-500">P10 / P90</p>
          <p className="font-mono">
            {formatNumber(labelStats.p10)} / {formatNumber(labelStats.p90)}
          </p>
        </div>
        <div className="bg-slate-50 rounded p-3">
          <p className="text-xs text-slate-500">P25 / P75</p>
          <p className="font-mono">
            {formatNumber(labelStats.p25)} / {formatNumber(labelStats.p75)}
          </p>
        </div>
        <div className="bg-slate-50 rounded p-3">
          <p className="text-xs text-slate-500">Max / Std</p>
          <p className="font-mono">
            {formatNumber(labelStats.max)} / {formatNumber(labelStats.std)}
          </p>
        </div>
      </div>

      {histogram.length > 0 && (
        <div>
          <p className="text-sm font-medium text-slate-700 mb-2">
            Label distribution
          </p>
          <div className="space-y-1">
            {histogram.map((bin) => (
              <div
                key={`${bin.start}-${bin.end}`}
                className="flex items-center gap-2 text-xs"
              >
                <span className="w-28 font-mono text-slate-500 shrink-0">
                  {formatNumber(bin.start)}–{formatNumber(bin.end)}
                </span>
                <div className="flex-1 bg-slate-100 rounded h-4 overflow-hidden">
                  <div
                    className="h-full bg-violet-500/70"
                    style={{
                      width:
                        maxCount > 0
                          ? `${(bin.count / maxCount) * 100}%`
                          : "0%",
                    }}
                  />
                </div>
                <span className="w-10 text-right text-slate-600">
                  {bin.count}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export default function DatasetPanel({ runId }: { runId: string }) {
  const [datasets, setDatasets] = useState<DatasetArtifact[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    api.runs
      .datasets(runId)
      .then(setDatasets)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, [runId]);

  if (loading) {
    return (
      <div className="text-slate-500 py-8 text-center">Loading dataset...</div>
    );
  }

  if (error) {
    return <div className="text-red-600 py-8 text-center">{error}</div>;
  }

  if (datasets.length === 0) {
    return (
      <div className="text-sm text-slate-500 py-12 text-center border border-slate-200 rounded-lg bg-slate-50">
        <p>No dataset registered for this run.</p>
        <p className="mt-2 text-xs">
          Add a{" "}
          <code className="font-mono bg-slate-100 px-1">
            sink.dataset_register
          </code>{" "}
          step after your featurization step in the experiment DAG.
        </p>
      </div>
    );
  }

  const dataset = datasets[0];
  const labelStats = (dataset.label_statistics ??
    null) as LabelStatistics | null;

  return (
    <div className="space-y-6">
      <div className="bg-white border border-slate-200 rounded-lg p-4">
        <div className="flex justify-between items-start gap-4">
          <div>
            <h2 className="text-lg font-medium text-slate-900">
              {dataset.name}
            </h2>
            <p className="text-xs font-mono text-slate-500 mt-1 break-all">
              {dataset.uri}
            </p>
          </div>
          <span className="text-xs bg-slate-100 px-2 py-0.5 rounded shrink-0">
            {dataset.format}
          </span>
        </div>
        <div className="flex flex-wrap gap-3 mt-4">
          <SummaryChip label="Rows" value={dataset.row_count} />
          <SummaryChip
            label="Features"
            value={dataset.feature_columns.length}
          />
          <SummaryChip label="Target" value={dataset.target_column ?? "—"} />
          {dataset.source_signal_slugs.length > 0 && (
            <SummaryChip
              label="Signals"
              value={dataset.source_signal_slugs.join(", ")}
            />
          )}
        </div>
      </div>

      {labelStats && (
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <h3 className="text-base font-medium text-slate-900 mb-4">
            Label statistics
          </h3>
          <LabelStatisticsPanel
            labelStats={labelStats}
            targetColumn={dataset.target_column}
          />
        </div>
      )}

      <div className="bg-white border border-slate-200 rounded-lg p-4">
        <h3 className="text-base font-medium text-slate-900 mb-4">
          Column statistics
        </h3>
        <FeatureStatisticsPanel
          statistics={dataset.column_statistics}
          sampleSize={dataset.row_count}
          snapshotAt={dataset.created_at}
          featureColumns={dataset.feature_columns}
          targetColumn={dataset.target_column}
        />
      </div>
    </div>
  );
}
