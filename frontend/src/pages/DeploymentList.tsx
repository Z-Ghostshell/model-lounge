import { Play, Square, Trash2, TrendingUp } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  api,
  DependencyStatus,
  ensureAdminKey,
  InferenceDeployment,
} from "../api/client";

const STATUS_COLORS: Record<string, string> = {
  ready: "bg-emerald-50 text-emerald-700 border-emerald-200",
  deploying: "bg-amber-50 text-amber-700 border-amber-200",
  updating: "bg-amber-50 text-amber-700 border-amber-200",
  pending: "bg-slate-50 text-slate-600 border-slate-200",
  stopped: "bg-slate-100 text-slate-500 border-slate-200",
  failed: "bg-red-50 text-red-700 border-red-200",
};

function StatusBadge({ status }: { status: string }) {
  const cls = STATUS_COLORS[status] ?? STATUS_COLORS.pending;
  return (
    <span className={`text-xs px-2 py-0.5 rounded border font-medium ${cls}`}>
      {status}
    </span>
  );
}

export function DependencyChips({ items }: { items: DependencyStatus[] }) {
  if (items.length === 0) return null;
  return (
    <div className="flex flex-wrap gap-1 mt-1">
      {items.map((dep) => {
        const cls = dep.satisfied
          ? "bg-emerald-50 text-emerald-700 border-emerald-200"
          : "bg-red-50 text-red-700 border-red-200";
        const label = dep.satisfied
          ? `${dep.role} → ${dep.target_deployment}`
          : dep.target_deployment
            ? `${dep.role} → ${dep.target_deployment}: UNSATISFIED`
            : `${dep.role}: UNSATISFIED`;
        return (
          <span
            key={dep.role}
            title={dep.detail ?? undefined}
            className={`text-xs px-2 py-0.5 rounded border font-medium ${cls}`}
          >
            {label}
          </span>
        );
      })}
    </div>
  );
}

export default function DeploymentList() {
  const [deployments, setDeployments] = useState<InferenceDeployment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionId, setActionId] = useState<string | null>(null);
  const [selectedDeploymentId, setSelectedDeploymentId] = useState("");
  const [sampleLoading, setSampleLoading] = useState(false);
  const [predictName, setPredictName] = useState("");
  const [predictJson, setPredictJson] = useState(
    JSON.stringify(
      [
        {
          temp_min_c: 8.2,
          precip_mm: 1.4,
        },
      ],
      null,
      2,
    ),
  );
  const [predictResult, setPredictResult] = useState<string | null>(null);

  const refresh = useCallback(() => {
    setLoading(true);
    api.deployments
      .list()
      .then(setDeployments)
      .catch((err) => setError(String(err)))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const runAction = async (
    id: string,
    fn: () => Promise<InferenceDeployment>,
  ) => {
    if (!(await ensureAdminKey())) return;
    setActionId(id);
    setError(null);
    try {
      await fn();
      refresh();
    } catch (err) {
      setError(String(err));
    } finally {
      setActionId(null);
    }
  };

  const handleDelete = async (d: InferenceDeployment) => {
    const dependentWarning =
      d.dependents.length > 0
        ? `\n\nWARNING: used as a dependency by ${d.dependents
            .map((dep) => `${dep.name} (${dep.role})`)
            .join(
              ", ",
            )}. Those will become UNSATISFIED and fail at scoring time.`
        : "";
    if (
      !window.confirm(
        `Delete deployment ${d.name} v${d.version}? This removes the deployment record (the model artifact stays registered).${dependentWarning}`,
      )
    )
      return;
    if (!(await ensureAdminKey())) return;
    setActionId(d.id);
    setError(null);
    try {
      await api.deployments.delete(d.id);
      refresh();
    } catch (err) {
      setError(String(err));
    } finally {
      setActionId(null);
    }
  };

  const handleDeploymentSelect = async (deploymentId: string) => {
    setSelectedDeploymentId(deploymentId);
    setPredictResult(null);
    if (!deploymentId) {
      setPredictName("");
      return;
    }

    const deployment = deployments.find((d) => d.id === deploymentId);
    if (!deployment) return;

    setPredictName(deployment.name);
    setError(null);
    setSampleLoading(true);
    try {
      const sample = await api.deployments.sampleInstance(deploymentId);
      setPredictJson(JSON.stringify([sample.instance], null, 2));
    } catch (err) {
      setError(String(err));
    } finally {
      setSampleLoading(false);
    }
  };

  const handlePredict = async () => {
    if (!predictName.trim()) {
      setError("Enter a model name to predict");
      return;
    }
    setError(null);
    setPredictResult(null);
    try {
      const instances = JSON.parse(predictJson);
      const result = await api.deployments.predict(
        predictName.trim(),
        instances,
      );
      setPredictResult(JSON.stringify(result, null, 2));
    } catch (err) {
      setError(String(err));
    }
  };

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Deployments</h1>
          <p className="text-sm text-slate-500 mt-1">
            Live model serving endpoints managed by Model Lounge
          </p>
        </div>
        <button
          type="button"
          onClick={refresh}
          className="text-sm text-violet-600 hover:text-violet-800"
        >
          Refresh
        </button>
      </div>

      {error && (
        <div className="mb-4 text-sm text-red-700 bg-red-50 border border-red-200 rounded px-3 py-2">
          {error}
        </div>
      )}

      {loading ? (
        <div className="text-slate-500 py-12 text-center">Loading...</div>
      ) : deployments.length === 0 ? (
        <div className="bg-white border border-slate-200 rounded-lg p-8 text-center text-slate-500">
          No deployments yet. Deploy a model from the{" "}
          <Link to="/models" className="text-violet-600 hover:text-violet-800">
            model registry
          </Link>
          .
        </div>
      ) : (
        <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 border-b border-slate-200">
              <tr>
                <th className="text-left px-4 py-2 font-medium text-slate-600">
                  Model
                </th>
                <th className="text-left px-4 py-2 font-medium text-slate-600">
                  Status
                </th>
                <th className="text-left px-4 py-2 font-medium text-slate-600">
                  Replicas
                </th>
                <th className="text-left px-4 py-2 font-medium text-slate-600">
                  Driver
                </th>
                <th className="text-left px-4 py-2 font-medium text-slate-600">
                  Created
                </th>
                <th className="text-left px-4 py-2 font-medium text-slate-600">
                  Active
                </th>
                <th className="text-right px-4 py-2 font-medium text-slate-600">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {deployments.map((d) => (
                <tr key={d.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-900">
                      <Link
                        to={`/models/${d.model_artifact_id}`}
                        className="text-violet-600 hover:text-violet-800"
                      >
                        {d.name}
                      </Link>{" "}
                      <span className="text-slate-400 font-normal">
                        v{d.version}
                      </span>
                    </div>
                    <div className="text-xs text-slate-400 font-mono truncate max-w-xs">
                      {d.endpoint_url ?? "—"}
                    </div>
                    <DependencyChips items={d.dependency_status} />
                    {d.error && (
                      <div className="text-xs text-red-600 mt-1">{d.error}</div>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={d.status} />
                  </td>
                  <td className="px-4 py-3 tabular-nums">{d.replicas}</td>
                  <td className="px-4 py-3 font-mono text-xs">{d.driver}</td>
                  <td className="px-4 py-3 text-xs text-slate-500 whitespace-nowrap">
                    <div title={new Date(d.created_at).toLocaleString()}>
                      {new Date(d.created_at).toLocaleString()}
                    </div>
                    {d.updated_at !== d.created_at && (
                      <div
                        className="text-slate-400"
                        title={new Date(d.updated_at).toLocaleString()}
                      >
                        updated {new Date(d.updated_at).toLocaleString()}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    {d.active ? (
                      <span className="text-xs text-emerald-700">active</span>
                    ) : (
                      <span className="text-xs text-slate-400">—</span>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center justify-end gap-2">
                      {d.status === "ready" && !d.active && (
                        <button
                          type="button"
                          disabled={actionId === d.id}
                          onClick={() =>
                            runAction(d.id, () => api.deployments.promote(d.id))
                          }
                          className="text-xs text-violet-600 hover:text-violet-800 flex items-center gap-1"
                        >
                          <TrendingUp className="w-3.5 h-3.5" />
                          Promote
                        </button>
                      )}
                      {d.status !== "stopped" && (
                        <button
                          type="button"
                          disabled={actionId === d.id}
                          onClick={() =>
                            runAction(d.id, () => api.deployments.stop(d.id))
                          }
                          className="text-xs text-red-600 hover:text-red-800 flex items-center gap-1"
                        >
                          <Square className="w-3.5 h-3.5" />
                          Stop
                        </button>
                      )}
                      {d.status === "stopped" && (
                        <button
                          type="button"
                          disabled={actionId === d.id}
                          onClick={() =>
                            runAction(d.id, () =>
                              api.deployments.create({
                                model_artifact_id: d.model_artifact_id,
                                replicas: d.replicas > 0 ? d.replicas : 1,
                                set_active: true,
                              }),
                            )
                          }
                          className="text-xs text-violet-600 hover:text-violet-800 flex items-center gap-1"
                        >
                          <Play className="w-3.5 h-3.5" />
                          Start
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={actionId === d.id}
                        onClick={() => handleDelete(d)}
                        className="text-xs text-slate-500 hover:text-red-700 flex items-center gap-1"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                        Delete
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="mt-8 bg-white border border-slate-200 rounded-lg p-4">
        <h2 className="text-sm font-medium text-slate-700 mb-3 flex items-center gap-2">
          <Play className="w-4 h-4" />
          Test predict (active version)
        </h2>
        <div className="grid gap-3">
          <div className="grid gap-1">
            <select
              value={selectedDeploymentId}
              onChange={(e) => void handleDeploymentSelect(e.target.value)}
              disabled={deployments.length === 0 || sampleLoading}
              className="border border-slate-200 rounded px-3 py-2 text-sm"
            >
              <option value="">Select a deployment...</option>
              {deployments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} v{d.version}
                  {d.active ? " (active)" : ""}
                </option>
              ))}
            </select>
            {sampleLoading && (
              <p className="text-xs text-slate-500">Loading sample record...</p>
            )}
          </div>
          <textarea
            value={predictJson}
            onChange={(e) => setPredictJson(e.target.value)}
            rows={8}
            className="border border-slate-200 rounded px-3 py-2 text-xs font-mono"
          />
          <button
            type="button"
            onClick={handlePredict}
            className="self-start text-sm bg-violet-600 text-white px-4 py-2 rounded hover:bg-violet-700"
          >
            Run predict
          </button>
          {predictResult && (
            <pre className="text-xs font-mono bg-slate-50 rounded p-3 overflow-auto max-h-64">
              {predictResult}
            </pre>
          )}
        </div>
      </div>
    </div>
  );
}
