import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, Run } from "../api/client";
import NodeStatusBadge from "../components/NodeStatusBadge";

export default function RunList() {
  const [runs, setRuns] = useState<Run[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.runs
      .list()
      .then(setRuns)
      .finally(() => setLoading(false));
  }, []);

  if (loading)
    return <div className="text-slate-500 py-12 text-center">Loading...</div>;

  return (
    <div>
      <h1 className="text-2xl font-semibold text-slate-900 mb-6">Runs</h1>
      <div className="space-y-2">
        {runs.map((run) => (
          <Link
            key={run.id}
            to={`/runs/${run.id}`}
            className="block bg-white border border-slate-200 rounded-lg p-4 hover:border-violet-300"
          >
            <div className="flex justify-between items-start">
              <div>
                <p className="font-medium text-slate-900">
                  {run.experiment_name ?? run.experiment_id}
                </p>
                <p className="text-xs font-mono text-slate-400 mt-1">
                  {run.id}
                </p>
              </div>
              <div className="text-right">
                <NodeStatusBadge status={run.status} />
                <p className="text-xs text-slate-500 mt-1">
                  Last step{" "}
                  {run.last_step_at
                    ? new Date(run.last_step_at).toLocaleString()
                    : "—"}
                </p>
              </div>
            </div>
            {run.external_job_id && (
              <p className="text-xs text-slate-500 mt-2">
                {run.external_job_provider}: {run.external_job_id}
              </p>
            )}
          </Link>
        ))}
      </div>
    </div>
  );
}
