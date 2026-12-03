import {
  ArrowLeft,
  Check,
  ChevronDown,
  ChevronRight,
  Eye,
  Rocket,
  Trash2,
  X,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  api,
  ArtifactContentResponse,
  ArtifactFileEntry,
  ensureAdminKey,
  InferenceDeployment,
  ModelArtifact,
} from "../api/client";

/* ---------- helpers ---------- */

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

const PCT_KEYS = new Set(["mdape", "coverage", "p10_p90_coverage"]);

function formatMetricValue(key: string, value: unknown): string {
  if (typeof value === "number") {
    if (PCT_KEYS.has(key) || key.includes("coverage")) {
      return `${(value * 100).toFixed(2)}%`;
    }
    return Number.isInteger(value) ? String(value) : value.toFixed(4);
  }
  return String(value);
}

/* ---------- MetricsRenderer ---------- */

function GateBadge({ pass }: { pass: boolean }) {
  return pass ? (
    <span className="inline-flex items-center gap-1 text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded">
      <Check className="w-3 h-3" /> Pass
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 text-xs text-red-700 bg-red-50 border border-red-200 px-2 py-0.5 rounded">
      <X className="w-3 h-3" /> Fail
    </span>
  );
}

function isAllBooleans(obj: Record<string, unknown>): boolean {
  return Object.values(obj).every((v) => typeof v === "boolean");
}

function isAllNumbers(obj: Record<string, unknown>): boolean {
  return Object.values(obj).every((v) => typeof v === "number");
}

function MetricsRenderer({ metrics }: { metrics: Record<string, unknown> }) {
  const scalars: [string, unknown][] = [];
  const boolDicts: [string, Record<string, boolean>][] = [];
  const numDicts: [string, Record<string, number>][] = [];
  const rest: [string, unknown][] = [];

  for (const [key, value] of Object.entries(metrics)) {
    if (typeof value === "number" || typeof value === "string") {
      scalars.push([key, value]);
    } else if (
      value != null &&
      typeof value === "object" &&
      !Array.isArray(value)
    ) {
      const obj = value as Record<string, unknown>;
      if (Object.keys(obj).length === 0) continue;
      if (isAllBooleans(obj)) {
        boolDicts.push([key, obj as Record<string, boolean>]);
      } else if (isAllNumbers(obj)) {
        numDicts.push([key, obj as Record<string, number>]);
      } else {
        rest.push([key, value]);
      }
    } else {
      rest.push([key, value]);
    }
  }

  return (
    <div className="space-y-4">
      {scalars.length > 0 && (
        <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
          {scalars.map(([key, value]) => (
            <div key={key} className="contents">
              <dt className="text-slate-500 font-mono">{key}</dt>
              <dd className="text-slate-900 font-medium tabular-nums">
                {formatMetricValue(key, value)}
              </dd>
            </div>
          ))}
        </dl>
      )}

      {boolDicts.map(([key, obj]) => (
        <div key={key}>
          <h4 className="text-xs font-medium text-slate-500 uppercase tracking-wide mb-2">
            {key.replace(/_/g, " ")}
          </h4>
          <div className="flex flex-wrap gap-2">
            {Object.entries(obj).map(([k, v]) => (
              <div key={k} className="flex items-center gap-2 text-sm">
                <span className="text-slate-600 font-mono text-xs">
                  {k.replace(/_/g, " ")}
                </span>
                <GateBadge pass={v} />
              </div>
            ))}
          </div>
        </div>
      ))}

      {numDicts.map(([key, obj]) => (
        <div key={key}>
          <h4 className="text-xs font-medium text-slate-500 uppercase tracking-wide mb-2">
            {key.replace(/_/g, " ")}
          </h4>
          <table className="text-sm border border-slate-200 rounded">
            <tbody>
              {Object.entries(obj).map(([k, v]) => (
                <tr key={k} className="border-b border-slate-100 last:border-0">
                  <td className="px-3 py-1 text-slate-500 font-mono">{k}</td>
                  <td className="px-3 py-1 text-slate-900 tabular-nums text-right">
                    {v.toFixed(4)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}

      {rest.map(([key, value]) => (
        <div key={key}>
          <h4 className="text-xs font-medium text-slate-500 uppercase tracking-wide mb-1">
            {key.replace(/_/g, " ")}
          </h4>
          <pre className="text-xs font-mono text-slate-600 bg-slate-50 rounded p-2 overflow-auto max-h-40">
            {JSON.stringify(value, null, 2)}
          </pre>
        </div>
      ))}
    </div>
  );
}

/* ---------- MetadataRenderer ---------- */

function MetadataRenderer({ metadata }: { metadata: Record<string, unknown> }) {
  return (
    <dl className="space-y-2 text-sm">
      {Object.entries(metadata).map(([key, value]) => (
        <div key={key}>
          <dt className="text-slate-500 font-mono text-xs">{key}</dt>
          <dd className="text-slate-900 mt-0.5">
            {typeof value === "string" || typeof value === "number" ? (
              <span>{String(value)}</span>
            ) : Array.isArray(value) ? (
              <div className="flex flex-wrap gap-1 mt-1">
                {value.map((item, i) => (
                  <span
                    key={i}
                    className="text-xs bg-slate-100 text-slate-700 px-2 py-0.5 rounded font-mono"
                  >
                    {String(item)}
                  </span>
                ))}
              </div>
            ) : (
              <pre className="text-xs font-mono text-slate-600 bg-slate-50 rounded p-2 overflow-auto max-h-40 mt-1">
                {JSON.stringify(value, null, 2)}
              </pre>
            )}
          </dd>
        </div>
      ))}
    </dl>
  );
}

/* ---------- ArtifactFileBrowser ---------- */

function ArtifactFileBrowser({ runId }: { runId: string }) {
  const [files, setFiles] = useState<ArtifactFileEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [preview, setPreview] = useState<ArtifactContentResponse | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);

  useEffect(() => {
    api.artifactFiles
      .list(runId)
      .then((resp) => setFiles(resp.files))
      .catch(() => setFiles([]))
      .finally(() => setLoading(false));
  }, [runId]);

  const loadPreview = useCallback(
    async (path: string) => {
      setPreviewLoading(true);
      try {
        const content = await api.artifactFiles.getContent(runId, path);
        setPreview(content);
      } catch {
        setPreview(null);
      } finally {
        setPreviewLoading(false);
      }
    },
    [runId],
  );

  if (loading) return null;
  if (files.length === 0) return null;

  return (
    <div className="bg-white border border-slate-200 rounded-lg">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        className="w-full flex items-center gap-2 px-4 py-3 text-sm font-medium text-slate-700 hover:bg-slate-50 rounded-lg"
      >
        {open ? (
          <ChevronDown className="w-4 h-4" />
        ) : (
          <ChevronRight className="w-4 h-4" />
        )}
        Files ({files.length})
      </button>

      {open && (
        <div className="border-t border-slate-200">
          <div className="divide-y divide-slate-100">
            {files.map((f) => (
              <div
                key={f.path}
                className="px-4 py-2 flex items-center justify-between text-sm"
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
                    onClick={() => loadPreview(f.path)}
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
            <div className="px-4 py-3 text-xs text-slate-400">
              Loading preview...
            </div>
          )}

          {preview && !previewLoading && (
            <div className="border-t border-slate-200 p-4">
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
      )}
    </div>
  );
}

/* ---------- Section wrapper ---------- */

function Section({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="bg-white border border-slate-200 rounded-lg p-4">
      <h2 className="text-sm font-medium text-slate-700 mb-3">{title}</h2>
      {children}
    </div>
  );
}

/* ---------- DependenciesSection ---------- */

function suggestTarget(
  role: string,
  candidates: InferenceDeployment[],
): string {
  if (role === "rate_base") {
    const match = candidates.find((d) => /base/i.test(d.name));
    if (match) return match.name;
  }
  return candidates[0]?.name ?? "";
}

function DependenciesSection({
  deployment,
  candidates,
  onChanged,
}: {
  deployment: InferenceDeployment;
  candidates: InferenceDeployment[];
  onChanged: (d: InferenceDeployment) => void;
}) {
  const declared = new Map(
    deployment.dependencies.map((d) => [d.role, d.target_deployment]),
  );
  const roles = Array.from(
    new Set([
      ...deployment.required_roles,
      ...deployment.dependencies.map((d) => d.role),
    ]),
  );

  const servable = candidates.filter(
    (c) => c.name !== deployment.name && c.active && c.status === "ready",
  );
  const candidateNames = Array.from(new Set(servable.map((c) => c.name)));
  const statusByRole = new Map(
    deployment.dependency_status.map((s) => [s.role, s]),
  );

  const [targets, setTargets] = useState<Record<string, string>>(() => {
    const init: Record<string, string> = {};
    for (const role of roles) {
      init[role] =
        declared.get(role) ??
        (deployment.required_roles.includes(role)
          ? suggestTarget(role, servable)
          : "");
    }
    return init;
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSave = async () => {
    if (!(await ensureAdminKey())) return;
    setSaving(true);
    setError(null);
    try {
      const deps = Object.entries(targets)
        .filter(([, target]) => target.trim())
        .map(([role, target]) => ({ role, target_deployment: target.trim() }));
      onChanged(await api.deployments.updateDependencies(deployment.id, deps));
    } catch (err) {
      setError(String(err));
    } finally {
      setSaving(false);
    }
  };

  if (roles.length === 0 && deployment.dependents.length === 0) return null;

  return (
    <Section title="Dependencies">
      {roles.length === 0 ? (
        <p className="text-sm text-slate-400">No dependencies required.</p>
      ) : (
        <div className="space-y-3">
          {roles.map((role) => {
            const st = statusByRole.get(role);
            const required = deployment.required_roles.includes(role);
            const current = targets[role] ?? "";
            const options = Array.from(
              new Set([current, ...candidateNames].filter(Boolean)),
            );
            return (
              <div key={role} className="flex items-center gap-3 text-sm">
                <span className="font-mono text-slate-600 w-32">
                  {role}
                  {required && <span className="text-red-500"> *</span>}
                </span>
                <select
                  value={current}
                  onChange={(e) =>
                    setTargets((t) => ({ ...t, [role]: e.target.value }))
                  }
                  className="border border-slate-200 rounded px-2 py-1 text-sm min-w-[18rem]"
                >
                  <option value="">— none —</option>
                  {options.map((n) => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
                {st &&
                  (st.satisfied ? (
                    <span className="text-xs text-emerald-700">resolved</span>
                  ) : (
                    <span
                      className="text-xs text-red-700"
                      title={st.detail ?? undefined}
                    >
                      unsatisfied
                    </span>
                  ))}
              </div>
            );
          })}
          <div className="flex items-center gap-3 pt-1">
            <button
              type="button"
              onClick={handleSave}
              disabled={saving}
              className="text-sm bg-violet-600 text-white px-3 py-1.5 rounded hover:bg-violet-700 disabled:opacity-50"
            >
              {saving ? "Saving..." : "Save dependencies"}
            </button>
            {error && <span className="text-sm text-red-600">{error}</span>}
          </div>
        </div>
      )}

      {deployment.dependents.length > 0 && (
        <div className="mt-4 border-t border-slate-100 pt-3">
          <h4 className="text-xs font-medium text-slate-500 uppercase tracking-wide mb-2">
            Used as base by
          </h4>
          <div className="flex flex-wrap gap-2">
            {deployment.dependents.map((dep) => (
              <span
                key={dep.id}
                className="text-xs bg-amber-50 text-amber-800 border border-amber-200 px-2 py-0.5 rounded"
              >
                {dep.name} ({dep.role})
              </span>
            ))}
          </div>
        </div>
      )}
    </Section>
  );
}

/* ---------- ModelDetail page ---------- */

export default function ModelDetail() {
  const { id } = useParams<{ id: string }>();
  const [artifact, setArtifact] = useState<ModelArtifact | null>(null);
  const [deployment, setDeployment] = useState<InferenceDeployment | null>(
    null,
  );
  const [allDeployments, setAllDeployments] = useState<InferenceDeployment[]>(
    [],
  );
  const [loading, setLoading] = useState(true);
  const [deploying, setDeploying] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deployError, setDeployError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    api.artifacts
      .get(id)
      .then(setArtifact)
      .finally(() => setLoading(false));
  }, [id]);

  useEffect(() => {
    if (!artifact) return;
    api.deployments
      .list(artifact.name)
      .then((rows) => {
        const match = rows.find((d) => d.model_artifact_id === artifact.id);
        setDeployment(match ?? null);
      })
      .catch(() => setDeployment(null));
  }, [artifact]);

  useEffect(() => {
    api.deployments
      .list()
      .then(setAllDeployments)
      .catch(() => setAllDeployments([]));
  }, [deployment]);

  const handleDeploy = useCallback(async () => {
    if (!artifact || !(await ensureAdminKey())) return;
    setDeploying(true);
    setDeployError(null);
    try {
      const created = await api.deployments.create({
        model_artifact_id: artifact.id,
        replicas: 1,
        set_active: true,
      });
      setDeployment(created);
    } catch (err) {
      setDeployError(String(err));
    } finally {
      setDeploying(false);
    }
  }, [artifact]);

  const handleDeleteDeployment = useCallback(async () => {
    if (!deployment || !(await ensureAdminKey())) return;
    const dependentWarning =
      deployment.dependents.length > 0
        ? `\n\nWARNING: used as a dependency by ${deployment.dependents
            .map((dep) => `${dep.name} (${dep.role})`)
            .join(
              ", ",
            )}. Those will become UNSATISFIED and fail at scoring time.`
        : "";
    if (
      !window.confirm(
        `Delete deployment ${deployment.name} v${deployment.version}? This removes the deployment record (the model artifact stays registered).${dependentWarning}`,
      )
    )
      return;
    setDeleting(true);
    setDeployError(null);
    try {
      await api.deployments.delete(deployment.id);
      setDeployment(null);
    } catch (err) {
      setDeployError(String(err));
    } finally {
      setDeleting(false);
    }
  }, [deployment]);

  if (loading)
    return <div className="text-slate-500 py-12 text-center">Loading...</div>;

  if (!artifact)
    return (
      <div className="text-slate-500 py-12 text-center">
        Model artifact not found.
      </div>
    );

  const hasMetrics =
    artifact.metrics != null && Object.keys(artifact.metrics).length > 0;
  const hasMetadata =
    artifact.metadata != null && Object.keys(artifact.metadata).length > 0;

  return (
    <div>
      <Link
        to="/models"
        className="text-sm text-slate-500 hover:text-violet-600 flex items-center gap-1 mb-4"
      >
        <ArrowLeft className="w-4 h-4" /> Back to models
      </Link>

      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">
            {artifact.name}{" "}
            <span className="text-slate-400 text-lg">v{artifact.version}</span>
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Registered {new Date(artifact.created_at).toLocaleString()}
          </p>
        </div>
        <span className="text-xs bg-slate-100 text-slate-600 px-2.5 py-1 rounded font-medium">
          {artifact.format}
        </span>
      </div>

      <div className="mb-4 flex items-center gap-3">
        <button
          type="button"
          onClick={handleDeploy}
          disabled={
            deploying ||
            (deployment != null &&
              !["stopped", "failed"].includes(deployment.status))
          }
          className="text-sm bg-violet-600 text-white px-4 py-2 rounded hover:bg-violet-700 disabled:opacity-50 flex items-center gap-2"
        >
          <Rocket className="w-4 h-4" />
          {deploying ? "Deploying..." : deployment ? "Redeploy" : "Deploy"}
        </button>
        {deployment && (
          <Link
            to="/deployments"
            className="text-sm text-violet-600 hover:text-violet-800"
          >
            View deployment ({deployment.status})
          </Link>
        )}
        {deployment && (
          <button
            type="button"
            onClick={handleDeleteDeployment}
            disabled={deleting}
            className="text-sm text-slate-500 hover:text-red-700 disabled:opacity-50 flex items-center gap-1.5"
          >
            <Trash2 className="w-4 h-4" />
            {deleting ? "Deleting..." : "Delete deployment"}
          </button>
        )}
        {deployError && (
          <span className="text-sm text-red-600">{deployError}</span>
        )}
      </div>

      <div className="space-y-4">
        {/* Identity */}
        <Section title="Identity">
          <div className="space-y-2 text-sm">
            <p className="font-mono text-xs text-slate-500 break-all">
              {artifact.uri}
            </p>
            <div className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 mt-3">
              <span className="text-slate-500">Experiment</span>
              <Link
                to={`/experiments/${artifact.experiment_id}`}
                className="text-violet-600 hover:text-violet-800"
              >
                {artifact.experiment_name ?? artifact.experiment_id}
              </Link>

              <span className="text-slate-500">Source run</span>
              <Link
                to={`/runs/${artifact.experiment_run_id}`}
                className="text-violet-600 hover:text-violet-800 font-mono text-xs"
              >
                {artifact.experiment_run_id}
              </Link>

              <span className="text-slate-500">Training env</span>
              <span className="text-slate-900">
                {artifact.training_env ?? "—"}
              </span>

              <span className="text-slate-500">Load env</span>
              <span className="text-slate-900">{artifact.load_env ?? "—"}</span>
            </div>

            {artifact.source_signal_slugs.length > 0 && (
              <div className="mt-3">
                <span className="text-slate-500 text-xs">Source signals</span>
                <div className="flex flex-wrap gap-1 mt-1">
                  {artifact.source_signal_slugs.map((slug) => (
                    <span
                      key={slug}
                      className="text-xs bg-violet-50 text-violet-700 border border-violet-200 px-2 py-0.5 rounded"
                    >
                      {slug}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        </Section>

        {/* Dependencies */}
        {deployment && (
          <DependenciesSection
            deployment={deployment}
            candidates={allDeployments}
            onChanged={setDeployment}
          />
        )}

        {/* Metrics */}
        <Section title="Metrics">
          {hasMetrics ? (
            <MetricsRenderer
              metrics={artifact.metrics as Record<string, unknown>}
            />
          ) : (
            <p className="text-sm text-slate-400">No metrics recorded.</p>
          )}
        </Section>

        {/* Metadata / Configuration */}
        <Section title="Model configuration">
          {hasMetadata ? (
            <MetadataRenderer
              metadata={artifact.metadata as Record<string, unknown>}
            />
          ) : (
            <p className="text-sm text-slate-400">No metadata recorded.</p>
          )}
        </Section>

        {/* Artifact files (collapsible) */}
        <ArtifactFileBrowser runId={artifact.experiment_run_id} />
      </div>
    </div>
  );
}
