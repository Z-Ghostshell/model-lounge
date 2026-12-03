import { ArrowLeft, Play } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  api,
  ExperimentDetail as ExperimentDetailType,
  Run,
} from "../api/client";
import ExperimentGraph from "../components/ExperimentGraph";
import NodeStatusBadge from "../components/NodeStatusBadge";

export default function ExperimentDetail() {
  const navigate = useNavigate();
  const { id } = useParams<{ id: string }>();
  const [experiment, setExperiment] = useState<ExperimentDetailType | null>(
    null,
  );
  const [runs, setRuns] = useState<Run[]>([]);
  const [contextJson, setContextJson] = useState("{}");
  const [loading, setLoading] = useState(true);
  const [triggering, setTriggering] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    const [exp, runList] = await Promise.all([
      api.experiments.get(id),
      api.runs.listForExperiment(id),
    ]);
    setExperiment(exp);
    setRuns(runList);
    setLoading(false);
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  const triggerRun = async () => {
    if (!id) return;
    setTriggering(true);
    try {
      let context: Record<string, unknown> = {};
      try {
        context = JSON.parse(contextJson) as Record<string, unknown>;
      } catch {
        alert("Invalid JSON context");
        return;
      }
      const run = await api.runs.trigger(id, { context });
      navigate(`/runs/${run.id}`);
    } finally {
      setTriggering(false);
    }
  };

  if (loading || !experiment) {
    return <div className="text-slate-500 py-12 text-center">Loading...</div>;
  }

  return (
    <div>
      <Link
        to="/experiments"
        className="text-sm text-slate-500 hover:text-violet-600 flex items-center gap-1 mb-4"
      >
        <ArrowLeft className="w-4 h-4" /> Back to experiments
      </Link>

      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">
            {experiment.name}
          </h1>
          {experiment.description && (
            <p className="text-sm text-slate-500 mt-1">
              {experiment.description}
            </p>
          )}
        </div>
        <button
          type="button"
          onClick={triggerRun}
          disabled={triggering}
          className="bg-violet-600 text-white px-4 py-2 rounded flex items-center gap-2 hover:bg-violet-700 disabled:opacity-50"
        >
          <Play className="w-4 h-4" />
          {triggering ? "Triggering..." : "Trigger run"}
        </button>
      </div>

      <div className="mb-4">
        <label className="text-sm text-slate-600 block mb-1">
          Run context (JSON)
        </label>
        <textarea
          className="w-full border border-slate-200 rounded p-2 font-mono text-sm h-24"
          value={contextJson}
          onChange={(e) => setContextJson(e.target.value)}
        />
      </div>

      <div className="bg-white border border-slate-200 rounded-lg h-80 mb-6">
        <ExperimentGraph
          nodes={experiment.definition.nodes}
          edges={experiment.definition.edges}
          defaultNodeEnv={experiment.definition.default_training_env}
        />
      </div>

      <h2 className="text-lg font-medium mb-3">Recent runs</h2>
      <div className="space-y-2">
        {runs.map((run) => (
          <Link
            key={run.id}
            to={`/runs/${run.id}`}
            className="block bg-white border border-slate-200 rounded p-3 hover:border-violet-300"
          >
            <div className="flex justify-between text-sm">
              <span className="font-mono text-slate-700">
                {run.id.slice(0, 8)}...
              </span>
              <div className="text-right">
                <NodeStatusBadge status={run.status} />
                <p className="text-xs text-slate-400 mt-0.5">
                  Last step{" "}
                  {run.last_step_at
                    ? new Date(run.last_step_at).toLocaleString()
                    : "—"}
                </p>
              </div>
            </div>
          </Link>
        ))}
        {runs.length === 0 && (
          <p className="text-slate-500 text-sm">No runs yet.</p>
        )}
      </div>
    </div>
  );
}
