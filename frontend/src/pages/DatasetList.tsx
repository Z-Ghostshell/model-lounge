import { Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, DatasetArtifact } from "../api/client";
import DatasetCleanupPanel from "../components/DatasetCleanupPanel";
import { requireAdminKeyForMutation } from "../lib/adminKey";

function DeleteConfirmDialog({
  dataset,
  deleting,
  onCancel,
  onConfirm,
}: {
  dataset: DatasetArtifact;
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
        aria-labelledby="delete-dataset-title"
        className="relative bg-white rounded-lg shadow-lg border border-slate-200 p-6 max-w-md w-full"
      >
        <h2
          id="delete-dataset-title"
          className="text-lg font-semibold text-slate-900"
        >
          Delete dataset?
        </h2>
        <p className="text-sm text-slate-600 mt-2">
          This removes the registry entry for{" "}
          <span className="font-medium text-slate-900">{dataset.name}</span>.
          The underlying file at{" "}
          <span className="font-mono text-xs break-all">{dataset.uri}</span> is
          not deleted.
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

export default function DatasetList() {
  const [datasets, setDatasets] = useState<DatasetArtifact[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<DatasetArtifact | null>(
    null,
  );
  const [deleting, setDeleting] = useState(false);
  const [cleanupOpen, setCleanupOpen] = useState(false);

  useEffect(() => {
    api.datasets
      .list()
      .then(setDatasets)
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const confirmDelete = async () => {
    if (!pendingDelete) return;
    if (!requireAdminKeyForMutation()) return;

    setDeleting(true);
    setError(null);
    try {
      await api.datasets.delete(pendingDelete.id);
      setDatasets((prev) => prev.filter((d) => d.id !== pendingDelete.id));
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
      <div className="flex flex-wrap items-start justify-between gap-3 mb-2">
        <h1 className="text-2xl font-semibold text-slate-900">Datasets</h1>
        <button
          type="button"
          onClick={() => setCleanupOpen(true)}
          className="inline-flex items-center gap-2 text-sm px-3 py-2 rounded-md border border-slate-200 text-slate-700 hover:bg-slate-50"
        >
          <Trash2 className="w-4 h-4" />
          Cleanup
        </button>
      </div>
      <p className="text-sm text-slate-500 mb-6">
        Registered training datasets from experiment runs.
      </p>
      {error && <p className="text-red-600 text-sm mb-4">{error}</p>}
      <div className="space-y-3">
        {datasets.map((d) => (
          <div
            key={d.id}
            className="bg-white border border-slate-200 rounded-lg p-4 hover:border-violet-300 transition-colors flex items-start gap-3"
          >
            <Link
              to={`/runs/${d.experiment_run_id}`}
              className="flex-1 min-w-0"
            >
              <div className="flex justify-between items-start gap-3">
                <div className="min-w-0">
                  <p className="font-medium text-slate-900">{d.name}</p>
                  <p className="text-xs font-mono text-slate-500 mt-1 break-all">
                    {d.uri}
                  </p>
                </div>
                <span className="text-xs bg-slate-100 px-2 py-0.5 rounded shrink-0">
                  {d.format}
                </span>
              </div>
              <div className="flex flex-wrap gap-2 mt-2 text-xs text-slate-500">
                {d.row_count > 0 && (
                  <span className="bg-slate-50 border border-slate-200 px-2 py-0.5 rounded">
                    {d.row_count.toLocaleString()} rows
                  </span>
                )}
                {d.feature_columns.length > 0 && (
                  <span className="bg-slate-50 border border-slate-200 px-2 py-0.5 rounded">
                    {d.feature_columns.length} features
                  </span>
                )}
                {d.target_column && (
                  <span className="bg-violet-50 text-violet-700 border border-violet-200 px-2 py-0.5 rounded">
                    target: {d.target_column}
                  </span>
                )}
              </div>
              {d.source_signal_slugs.length > 0 && (
                <p className="text-xs text-slate-500 mt-2">
                  Signals: {d.source_signal_slugs.join(", ")}
                </p>
              )}
            </Link>
            <button
              type="button"
              onClick={() => setPendingDelete(d)}
              className="shrink-0 p-2 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded-md"
              title="Delete dataset"
            >
              <Trash2 className="w-4 h-4" />
            </button>
          </div>
        ))}
        {datasets.length === 0 && !error && (
          <p className="text-slate-500 text-center py-8">
            No datasets registered yet.
          </p>
        )}
      </div>
      {pendingDelete && (
        <DeleteConfirmDialog
          dataset={pendingDelete}
          deleting={deleting}
          onCancel={() => {
            if (!deleting) setPendingDelete(null);
          }}
          onConfirm={confirmDelete}
        />
      )}
      <DatasetCleanupPanel
        open={cleanupOpen}
        onClose={() => setCleanupOpen(false)}
        onDeleted={(deletedIds) => {
          setDatasets((prev) => prev.filter((d) => !deletedIds.includes(d.id)));
        }}
      />
    </div>
  );
}
