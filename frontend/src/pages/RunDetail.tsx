import { ArrowLeft, RefreshCw, RotateCcw, XCircle } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, RunDetail as RunDetailType } from "../api/client";
import DatasetPanel from "../components/DatasetPanel";
import NodeStatusBadge from "../components/NodeStatusBadge";

type RunTab = "run" | "dataset";

const ACTIVE_RUN_STATUSES = new Set([
  "pending",
  "running",
  "awaiting_external",
]);
const CANCELLABLE_STEP_STATUSES = new Set(["pending", "running"]);
const RESTARTABLE_STEP_STATUSES = new Set(["cancelled", "failed", "skipped"]);

function TabButton({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`px-4 py-2 text-sm border-b-2 -mb-px ${
        active
          ? "border-violet-600 text-violet-700 font-medium"
          : "border-transparent text-slate-500 hover:text-slate-700"
      }`}
    >
      {children}
    </button>
  );
}

export default function RunDetail() {
  const { id } = useParams<{ id: string }>();
  const [run, setRun] = useState<RunDetailType | null>(null);
  const [polling, setPolling] = useState(false);
  const [cancellingStepId, setCancellingStepId] = useState<string | null>(null);
  const [restartingStepId, setRestartingStepId] = useState<string | null>(null);
  const [tab, setTab] = useState<RunTab>("run");

  const load = useCallback(async () => {
    if (!id) return;
    setRun(await api.runs.get(id));
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  const runStatus = run?.status;

  useEffect(() => {
    if (!id || !runStatus || !ACTIVE_RUN_STATUSES.has(runStatus)) return;
    const timer = window.setInterval(() => {
      void api.runs
        .get(id)
        .then(setRun)
        .catch(() => undefined);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [id, runStatus]);

  const poll = async () => {
    if (!id) return;
    setPolling(true);
    try {
      setRun(await api.runs.get(id));
      await api.runs.poll(id);
      setRun(await api.runs.get(id));
    } finally {
      setPolling(false);
    }
  };

  const cancelStep = async (stepId: string) => {
    if (!id) return;
    setCancellingStepId(stepId);
    try {
      setRun(await api.runs.cancelStep(id, stepId));
    } finally {
      setCancellingStepId(null);
    }
  };

  const restartStep = async (stepId: string) => {
    if (!id) return;
    setRestartingStepId(stepId);
    try {
      setRun(await api.runs.restartStep(id, stepId));
    } finally {
      setRestartingStepId(null);
    }
  };

  if (!run)
    return <div className="text-slate-500 py-12 text-center">Loading...</div>;

  return (
    <div>
      <Link
        to="/runs"
        className="text-sm text-slate-500 hover:text-violet-600 flex items-center gap-1 mb-4"
      >
        <ArrowLeft className="w-4 h-4" /> Back to runs
      </Link>

      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">
            {run.experiment_name}
          </h1>
          <p className="text-xs font-mono text-slate-400 mt-1">{run.id}</p>
        </div>
        <div className="flex items-center gap-3">
          <NodeStatusBadge status={run.status} size="lg" />
          {run.status === "awaiting_external" && (
            <button
              type="button"
              onClick={poll}
              disabled={polling}
              className="text-sm border border-slate-200 px-3 py-1 rounded flex items-center gap-1 hover:bg-slate-50"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Poll job
            </button>
          )}
        </div>
      </div>

      <div className="border-b border-slate-200 mb-6 flex gap-1">
        <TabButton active={tab === "run"} onClick={() => setTab("run")}>
          Run
        </TabButton>
        <TabButton active={tab === "dataset"} onClick={() => setTab("dataset")}>
          Dataset
        </TabButton>
      </div>

      {tab === "run" && (
        <div className="space-y-6">
          <div className="space-y-4">
            {run.external_job_id && (
              <div className="bg-white border border-slate-200 rounded p-4 text-sm">
                <p>
                  <span className="text-slate-500">External job:</span>{" "}
                  {run.external_job_provider} / {run.external_job_id}
                </p>
              </div>
            )}
            {run.context && Object.keys(run.context).length > 0 && (
              <div className="bg-white border border-slate-200 rounded p-4">
                <h2 className="text-sm font-medium text-slate-700 mb-2">
                  Context
                </h2>
                <pre className="text-xs font-mono text-slate-600 overflow-auto">
                  {JSON.stringify(run.context, null, 2)}
                </pre>
              </div>
            )}
            <div className="bg-white border border-slate-200 rounded p-4 text-sm text-slate-600">
              <h2 className="text-sm font-medium text-slate-700 mb-2">Env</h2>
              <p>
                <span className="text-slate-500">Training env:</span>{" "}
                {run.training_env ?? "—"}
              </p>
              <p className="mt-1">
                <span className="text-slate-500">Load env:</span>{" "}
                {run.load_env ?? "—"}
              </p>
            </div>
          </div>

          <div>
            <h2 className="text-sm font-medium text-slate-700 mb-3">Steps</h2>
            <div className="space-y-2">
              {run.step_executions.map((se) => {
                const canCancel =
                  ACTIVE_RUN_STATUSES.has(run.status) &&
                  CANCELLABLE_STEP_STATUSES.has(se.status);
                const canRestart =
                  !ACTIVE_RUN_STATUSES.has(run.status) &&
                  RESTARTABLE_STEP_STATUSES.has(se.status);
                return (
                  <div
                    key={se.id}
                    className="bg-white border border-slate-200 rounded hover:border-violet-300"
                  >
                    <Link
                      to={`/runs/${id}/steps/${encodeURIComponent(se.step_id)}`}
                      className="block p-3"
                    >
                      <div className="flex justify-between items-start gap-3">
                        <div className="min-w-0">
                          <span className="font-medium">{se.step_id}</span>
                          <p className="text-xs text-slate-400 font-mono mt-1">
                            {se.step_type}
                          </p>
                        </div>
                        <NodeStatusBadge status={se.status} />
                      </div>
                      {se.artifact_path && (
                        <p className="text-xs text-slate-500 font-mono mt-1 break-all">
                          {se.artifact_path}
                        </p>
                      )}
                      {se.error_message && (
                        <p className="text-sm text-red-600 mt-2">
                          {se.error_message}
                        </p>
                      )}
                    </Link>
                    {(canCancel || canRestart) && (
                      <div className="flex items-center gap-2 px-3 pb-3 -mt-1">
                        {canRestart && (
                          <button
                            type="button"
                            onClick={() => void restartStep(se.step_id)}
                            disabled={restartingStepId === se.step_id}
                            className="text-xs border border-violet-200 text-violet-700 px-2 py-1 rounded flex items-center gap-1 hover:bg-violet-50 disabled:opacity-50"
                          >
                            <RotateCcw className="w-3.5 h-3.5" />
                            {restartingStepId === se.step_id
                              ? "Restarting…"
                              : "Restart"}
                          </button>
                        )}
                        {canCancel && (
                          <button
                            type="button"
                            onClick={() => void cancelStep(se.step_id)}
                            disabled={cancellingStepId === se.step_id}
                            className="text-xs border border-amber-200 text-amber-700 px-2 py-1 rounded flex items-center gap-1 hover:bg-amber-50 disabled:opacity-50"
                          >
                            <XCircle className="w-3.5 h-3.5" />
                            {cancellingStepId === se.step_id
                              ? "Cancelling…"
                              : "Cancel"}
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {tab === "dataset" && id && <DatasetPanel runId={id} />}
    </div>
  );
}
