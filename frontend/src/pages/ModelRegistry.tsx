import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, ModelArtifact } from "../api/client";

function InlineMetrics({
  metrics,
}: {
  metrics: Record<string, unknown> | null;
}) {
  if (!metrics) return null;
  const badges: { label: string; value: string }[] = [];
  if (typeof metrics.mdape === "number") {
    badges.push({
      label: "MdAPE",
      value: `${(metrics.mdape * 100).toFixed(1)}%`,
    });
  }
  if (typeof metrics.rank_corr_within_group === "number") {
    badges.push({
      label: "Rank corr",
      value: (metrics.rank_corr_within_group as number).toFixed(3),
    });
  }
  if (badges.length === 0) return null;
  return (
    <div className="flex gap-2 mt-2">
      {badges.map((b) => (
        <span
          key={b.label}
          className="text-xs bg-violet-50 text-violet-700 border border-violet-200 px-2 py-0.5 rounded"
        >
          {b.label}: <span className="font-medium tabular-nums">{b.value}</span>
        </span>
      ))}
    </div>
  );
}

export default function ModelRegistry() {
  const [artifacts, setArtifacts] = useState<ModelArtifact[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.artifacts
      .list()
      .then(setArtifacts)
      .finally(() => setLoading(false));
  }, []);

  if (loading)
    return <div className="text-slate-500 py-12 text-center">Loading...</div>;

  return (
    <div>
      <h1 className="text-2xl font-semibold text-slate-900 mb-6">
        Model registry
      </h1>
      <div className="space-y-3">
        {artifacts.map((a) => (
          <Link
            key={a.id}
            to={`/models/${a.id}`}
            className="block bg-white border border-slate-200 rounded-lg p-4 hover:border-violet-300 cursor-pointer transition-colors"
          >
            <div className="flex justify-between items-start">
              <div>
                <p className="font-medium text-slate-900">
                  {a.name} <span className="text-slate-400">v{a.version}</span>
                </p>
                {a.experiment_name && (
                  <p className="text-xs text-slate-400 mt-0.5">
                    {a.experiment_name}
                  </p>
                )}
                <p
                  className="text-xs text-slate-400 mt-0.5"
                  title={new Date(a.created_at).toLocaleString()}
                >
                  Registered {new Date(a.created_at).toLocaleString()}
                </p>
                <p className="text-xs font-mono text-slate-500 mt-1 break-all">
                  {a.uri}
                </p>
              </div>
              <span className="text-xs bg-slate-100 px-2 py-0.5 rounded">
                {a.format}
              </span>
            </div>
            <InlineMetrics metrics={a.metrics} />
            {a.source_signal_slugs.length > 0 && (
              <p className="text-xs text-slate-500 mt-2">
                Signals: {a.source_signal_slugs.join(", ")}
              </p>
            )}
          </Link>
        ))}
        {artifacts.length === 0 && (
          <p className="text-slate-500 text-center py-8">
            No model artifacts registered yet.
          </p>
        )}
      </div>
    </div>
  );
}
