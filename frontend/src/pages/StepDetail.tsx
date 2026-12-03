import { ArrowLeft, Eye, RotateCcw, XCircle } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  api,
  ArtifactContentResponse,
  ArtifactFileEntry,
  RunDetail as RunDetailType,
  RunLogLine,
  RunStepEnvironment,
  StepExecution,
} from "../api/client";
import NodeStatusBadge from "../components/NodeStatusBadge";

const ACTIVE_RUN_STATUSES = new Set([
  "pending",
  "running",
  "awaiting_external",
]);
const ACTIVE_STEP_STATUSES = new Set(["pending", "running"]);
const CANCELLABLE_STEP_STATUSES = new Set(["pending", "running"]);
const RESTARTABLE_STEP_STATUSES = new Set(["cancelled", "failed", "skipped"]);

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatDuration(ms: number | null): string {
  if (ms == null) return "—";
  if (ms < 1000) return `${ms} ms`;
  return `${(ms / 1000).toFixed(2)} s`;
}

function logLevelClass(level: string): string {
  switch (level.toUpperCase()) {
    case "ERROR":
    case "CRITICAL":
      return "text-red-600";
    case "WARNING":
    case "WARN":
      return "text-amber-600";
    case "DEBUG":
      return "text-slate-400";
    default:
      return "text-slate-600";
  }
}

function EnvVariableTable({
  title,
  variables,
}: {
  title: string;
  variables: RunStepEnvironment["training_variables"];
}) {
  const configured = variables.filter((v) => v.configured);
  if (configured.length === 0) return null;
  return (
    <div>
      <h3 className="text-xs font-medium text-slate-500 uppercase tracking-wide mb-2">
        {title}
      </h3>
      <div className="divide-y divide-slate-100 border border-slate-200 rounded overflow-hidden">
        {configured.map((v) => (
          <div
            key={v.key}
            className="px-3 py-2 text-sm grid grid-cols-[1fr_auto] gap-x-4 gap-y-0.5 bg-white"
          >
            <span className="font-mono text-slate-700">{v.key}</span>
            <span className="text-slate-500 text-xs text-right">
              {v.source ?? "configured"}
            </span>
            <span className="col-span-2 font-mono text-xs text-slate-500 break-all">
              {v.is_secret ? (v.value_masked ?? "••••••") : (v.value ?? "—")}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

function StepArtifactBrowser({
  runId,
  stepId,
}: {
  runId: string;
  stepId: string;
}) {
  const [files, setFiles] = useState<ArtifactFileEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [preview, setPreview] = useState<ArtifactContentResponse | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);

  useEffect(() => {
    api.runs
      .listStepArtifacts(runId, stepId)
      .then((resp) => setFiles(resp.files))
      .catch(() => setFiles([]))
      .finally(() => setLoading(false));
  }, [runId, stepId]);

  const loadPreview = useCallback(
    async (path: string) => {
      setPreviewLoading(true);
      try {
        const content = await api.runs.getStepArtifactContent(
          runId,
          stepId,
          path,
        );
        setPreview(content);
      } catch {
        setPreview(null);
      } finally {
        setPreviewLoading(false);
      }
    },
    [runId, stepId],
  );

  if (loading) {
    return <p className="text-sm text-slate-500">Loading artifacts...</p>;
  }
  if (files.length === 0) {
    return <p className="text-sm text-slate-500">No artifact files.</p>;
  }

  return (
    <div className="border border-slate-200 rounded-lg overflow-hidden">
      <div className="divide-y divide-slate-100">
        {files.map((f) => (
          <div
            key={f.path}
            className="px-4 py-2 flex items-center justify-between text-sm bg-white"
          >
            <div className="min-w-0">
              <p className="font-mono text-slate-700 truncate">{f.path}</p>
              <p className="text-xs text-slate-400">
                {formatBytes(f.size_bytes)}
              </p>
            </div>
            {f.previewable && (
              <button
                type="button"
                onClick={() => void loadPreview(f.path)}
                className="text-xs text-violet-600 hover:text-violet-800 flex items-center gap-1 shrink-0 ml-3"
              >
                <Eye className="w-3.5 h-3.5" />
                Preview
              </button>
            )}
          </div>
        ))}
      </div>
      {previewLoading && (
        <div className="px-4 py-3 text-xs text-slate-400 border-t border-slate-200">
          Loading preview...
        </div>
      )}
      {preview && !previewLoading && (
        <div className="border-t border-slate-200 p-4 bg-white">
          <div className="flex items-center justify-between mb-2">
            <p className="text-xs font-mono text-slate-500">
              {preview.path}
              {preview.truncated && (
                <span className="text-amber-600 ml-2">(truncated)</span>
              )}
            </p>
            <button
              type="button"
              onClick={() => setPreview(null)}
              className="text-xs text-slate-400 hover:text-slate-600"
            >
              Close
            </button>
          </div>
          <pre className="text-xs font-mono text-slate-700 bg-slate-50 rounded p-3 overflow-auto max-h-96">
            {preview.content}
          </pre>
        </div>
      )}
    </div>
  );
}

export default function StepDetail() {
  const { id: runId, stepId } = useParams<{
    id: string;
    stepId: string;
  }>();
  const [run, setRun] = useState<RunDetailType | null>(null);
  const [step, setStep] = useState<StepExecution | null>(null);
  const [environment, setEnvironment] = useState<RunStepEnvironment | null>(
    null,
  );
  const [logs, setLogs] = useState<RunLogLine[]>([]);
  const [loading, setLoading] = useState(true);
  const [cancelling, setCancelling] = useState(false);
  const [restarting, setRestarting] = useState(false);

  const load = useCallback(async () => {
    if (!runId || !stepId) return;
    const [runData, stepData, envData, logsData] = await Promise.all([
      api.runs.get(runId),
      api.runs.getStep(runId, stepId),
      api.runs.getStepEnvironment(runId, stepId).catch(() => null),
      api.runs.getStepLogs(runId, stepId).catch(() => ({
        lines: [],
        next_after_seq: 0,
        has_more: false,
      })),
    ]);
    setRun(runData);
    setStep(stepData);
    setEnvironment(envData);
    setLogs(logsData.lines);
    setLoading(false);
  }, [runId, stepId]);

  useEffect(() => {
    void load();
  }, [load]);

  const stepStatus = step?.status;

  useEffect(() => {
    if (!runId || !stepId || !stepStatus) return;
    if (!ACTIVE_STEP_STATUSES.has(stepStatus)) return;
    const timer = window.setInterval(() => {
      void Promise.all([
        api.runs.getStep(runId, stepId),
        api.runs.getStepLogs(runId, stepId),
      ])
        .then(([stepData, logsData]) => {
          setStep(stepData);
          setLogs(logsData.lines);
        })
        .catch(() => undefined);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [runId, stepId, stepStatus]);

  const cancelStep = async () => {
    if (!runId || !stepId) return;
    setCancelling(true);
    try {
      const runData = await api.runs.cancelStep(runId, stepId);
      setRun(runData);
      setStep(
        runData.step_executions.find((se) => se.step_id === stepId) ?? null,
      );
    } finally {
      setCancelling(false);
    }
  };

  const restartStep = async () => {
    if (!runId || !stepId) return;
    setRestarting(true);
    try {
      const runData = await api.runs.restartStep(runId, stepId);
      setRun(runData);
      setStep(
        runData.step_executions.find((se) => se.step_id === stepId) ?? null,
      );
    } finally {
      setRestarting(false);
    }
  };

  if (loading || !run || !step || !runId || !stepId) {
    return <div className="text-slate-500 py-12 text-center">Loading...</div>;
  }

  const canCancel =
    ACTIVE_RUN_STATUSES.has(run.status) &&
    CANCELLABLE_STEP_STATUSES.has(step.status);
  const canRestart =
    !ACTIVE_RUN_STATUSES.has(run.status) &&
    RESTARTABLE_STEP_STATUSES.has(step.status);

  return (
    <div>
      <Link
        to={`/runs/${runId}`}
        className="text-sm text-slate-500 hover:text-violet-600 flex items-center gap-1 mb-4"
      >
        <ArrowLeft className="w-4 h-4" /> Back to run
      </Link>

      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">
            {step.step_id}
          </h1>
          <p className="text-sm text-slate-500 mt-1">{run.experiment_name}</p>
          <p className="text-xs font-mono text-slate-400 mt-1">
            {step.step_type}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {canRestart && (
            <button
              type="button"
              onClick={() => void restartStep()}
              disabled={restarting}
              className="text-xs border border-violet-200 text-violet-700 px-2 py-1 rounded flex items-center gap-1 hover:bg-violet-50 disabled:opacity-50"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              {restarting ? "Restarting…" : "Restart"}
            </button>
          )}
          {canCancel && (
            <button
              type="button"
              onClick={() => void cancelStep()}
              disabled={cancelling}
              className="text-xs border border-amber-200 text-amber-700 px-2 py-1 rounded flex items-center gap-1 hover:bg-amber-50 disabled:opacity-50"
            >
              <XCircle className="w-3.5 h-3.5" />
              {cancelling ? "Cancelling…" : "Cancel"}
            </button>
          )}
          <NodeStatusBadge status={step.status} size="lg" />
        </div>
      </div>

      <div className="space-y-4">
        <div className="bg-white border border-slate-200 rounded-lg p-4 text-sm text-slate-600">
          <h2 className="text-sm font-medium text-slate-700 mb-3">Overview</h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div>
              <p className="text-xs text-slate-500">Started</p>
              <p>
                {step.started_at
                  ? new Date(step.started_at).toLocaleString()
                  : "—"}
              </p>
            </div>
            <div>
              <p className="text-xs text-slate-500">Finished</p>
              <p>
                {step.finished_at
                  ? new Date(step.finished_at).toLocaleString()
                  : "—"}
              </p>
            </div>
            <div>
              <p className="text-xs text-slate-500">Duration</p>
              <p>{formatDuration(step.duration_ms)}</p>
            </div>
            <div>
              <p className="text-xs text-slate-500">Execution ID</p>
              <p className="font-mono text-xs break-all">{step.id}</p>
            </div>
          </div>
          {step.artifact_path && (
            <p className="mt-3 text-xs font-mono text-slate-500 break-all">
              <span className="text-slate-400">Artifact:</span>{" "}
              {step.artifact_path}
            </p>
          )}
          {step.error_message && (
            <p className="mt-3 text-sm text-red-600">{step.error_message}</p>
          )}
        </div>

        {environment && (
          <div className="bg-white border border-slate-200 rounded-lg p-4">
            <h2 className="text-sm font-medium text-slate-700 mb-3">
              Environment
            </h2>
            <div className="text-sm text-slate-600 mb-4 space-y-1">
              <p>
                <span className="text-slate-500">Training env:</span>{" "}
                {environment.training_env_name ?? "—"}
              </p>
              <p>
                <span className="text-slate-500">Load env:</span>{" "}
                {environment.load_env_name ?? "—"}
              </p>
            </div>
            {environment.warnings.length > 0 && (
              <ul className="mb-4 text-sm text-amber-700 space-y-1">
                {environment.warnings.map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            )}
            <div className="space-y-4">
              <EnvVariableTable
                title="Training variables"
                variables={environment.training_variables}
              />
              <EnvVariableTable
                title="Load variables"
                variables={environment.load_variables}
              />
            </div>
          </div>
        )}

        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <h2 className="text-sm font-medium text-slate-700 mb-3">Logs</h2>
          {logs.length === 0 ? (
            <p className="text-sm text-slate-500">No log lines yet.</p>
          ) : (
            <div className="bg-slate-950 rounded-lg p-3 overflow-auto max-h-96 font-mono text-xs">
              {logs.map((line) => (
                <div key={line.seq} className="flex gap-2 py-0.5">
                  <span className="text-slate-500 shrink-0">
                    {new Date(line.ts).toLocaleTimeString()}
                  </span>
                  <span
                    className={`shrink-0 w-12 ${logLevelClass(line.level)}`}
                  >
                    {line.level}
                  </span>
                  <span className="text-slate-300 break-all">
                    {line.message}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <h2 className="text-sm font-medium text-slate-700 mb-3">Artifacts</h2>
          <StepArtifactBrowser runId={runId} stepId={stepId} />
        </div>
      </div>
    </div>
  );
}
