import { FlaskConical, Play, Trash2, Upload } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ensureAdminKey, Experiment } from "../api/client";
import ExperimentLoadModal from "../components/ExperimentLoadModal";

function DeleteConfirmDialog({
  experiment,
  deleting,
  onCancel,
  onConfirm,
}: {
  experiment: Experiment;
  deleting: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <button
        type="button"
        className="absolute inset-0 bg-black/40"
        aria-label="Close dialog"
        onClick={onCancel}
        disabled={deleting}
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="delete-experiment-title"
        className="relative bg-white rounded-lg shadow-lg border border-slate-200 p-6 max-w-md w-full"
      >
        <h2
          id="delete-experiment-title"
          className="text-lg font-semibold text-slate-900"
        >
          Delete experiment?
        </h2>
        <p className="text-sm text-slate-600 mt-2">
          This permanently removes{" "}
          <span className="font-medium text-slate-900">{experiment.name}</span>{" "}
          and all associated runs, artifacts, and datasets.
        </p>
        <div className="flex justify-end gap-2 mt-6">
          <button
            type="button"
            onClick={onCancel}
            disabled={deleting}
            className="text-sm px-4 py-2 rounded-md border border-slate-200 text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={deleting}
            className="text-sm px-4 py-2 rounded-md bg-red-600 text-white hover:bg-red-700 disabled:opacity-50"
          >
            {deleting ? "Deleting..." : "Delete"}
          </button>
        </div>
      </div>
    </div>
  );
}

export default function ExperimentList() {
  const [experiments, setExperiments] = useState<Experiment[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadOpen, setLoadOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<Experiment | null>(null);
  const [deleting, setDeleting] = useState(false);
  const navigate = useNavigate();

  const reloadExperiments = () => {
    setLoading(true);
    setError(null);
    api.experiments
      .list(undefined, true)
      .then(setExperiments)
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    reloadExperiments();
  }, []);

  const confirmDelete = async () => {
    if (!pendingDelete) return;
    if (!ensureAdminKey()) return;

    setDeleting(true);
    setError(null);
    try {
      await api.experiments.delete(pendingDelete.id);
      setExperiments((prev) =>
        prev.filter((exp) => exp.id !== pendingDelete.id),
      );
      setPendingDelete(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setDeleting(false);
    }
  };

  if (loading) {
    return <div className="text-slate-500 py-12 text-center">Loading...</div>;
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-6 gap-4 flex-wrap">
        <h1 className="text-2xl font-semibold text-slate-900">Experiments</h1>
        <div className="flex items-center gap-3">
          <span className="text-sm text-slate-500">
            {experiments.length} experiment{experiments.length !== 1 ? "s" : ""}
          </span>
          <button
            type="button"
            onClick={() => setLoadOpen(true)}
            className="text-sm px-3 py-1.5 rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-50 inline-flex items-center gap-1.5"
          >
            <Upload className="w-4 h-4 text-violet-600" />
            Load
          </button>
        </div>
      </div>

      {error && (
        <div className="mb-4 text-sm text-red-700 bg-red-50 border border-red-200 rounded px-3 py-2">
          {error}
        </div>
      )}

      {experiments.length === 0 ? (
        <div className="bg-white rounded-lg border border-slate-200 p-12 text-center text-slate-500">
          No experiments yet. Use{" "}
          <button
            type="button"
            onClick={() => setLoadOpen(true)}
            className="text-violet-700 hover:underline font-medium"
          >
            Load
          </button>{" "}
          to import a YAML file or folder, or run{" "}
          <code className="text-xs bg-slate-100 px-1 rounded">
            model-lounge experiment load
          </code>{" "}
          from the CLI.
        </div>
      ) : (
        <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 border-b border-slate-200">
              <tr>
                <th className="text-left px-4 py-2 font-medium text-slate-600">
                  Name
                </th>
                <th className="text-left px-4 py-2 font-medium text-slate-600">
                  Steps
                </th>
                <th className="text-left px-4 py-2 font-medium text-slate-600">
                  Groups
                </th>
                <th className="text-left px-4 py-2 font-medium text-slate-600">
                  Updated
                </th>
                <th className="text-right px-4 py-2 font-medium text-slate-600">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {experiments.map((exp) => (
                <tr key={exp.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <FlaskConical className="w-4 h-4 text-violet-600 shrink-0" />
                      <div className="min-w-0">
                        <Link
                          to={`/experiments/${exp.id}`}
                          className="font-medium text-violet-600 hover:text-violet-800"
                        >
                          {exp.name}
                        </Link>
                        {exp.description && (
                          <p className="text-xs text-slate-500 mt-0.5 truncate max-w-md">
                            {exp.description}
                          </p>
                        )}
                      </div>
                    </div>
                  </td>
                  <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                    {exp.step_count} steps · {exp.edge_count} edges
                  </td>
                  <td className="px-4 py-3 text-slate-600">
                    {exp.groups.length > 0 ? exp.groups.join(", ") : "—"}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-500 whitespace-nowrap">
                    {new Date(exp.updated_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center justify-end gap-2">
                      <button
                        type="button"
                        onClick={() => navigate(`/experiments/${exp.id}`)}
                        className="text-xs text-violet-600 hover:text-violet-800 flex items-center gap-1"
                      >
                        <Play className="w-3.5 h-3.5" />
                        Open
                      </button>
                      <button
                        type="button"
                        onClick={() => setPendingDelete(exp)}
                        className="text-xs text-slate-500 hover:text-red-700 flex items-center gap-1"
                        title="Delete experiment"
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

      {pendingDelete && (
        <DeleteConfirmDialog
          experiment={pendingDelete}
          deleting={deleting}
          onCancel={() => {
            if (!deleting) setPendingDelete(null);
          }}
          onConfirm={confirmDelete}
        />
      )}

      <ExperimentLoadModal
        open={loadOpen}
        onClose={() => setLoadOpen(false)}
        onLoaded={reloadExperiments}
      />
    </div>
  );
}
