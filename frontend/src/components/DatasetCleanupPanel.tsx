import { Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  api,
  DatasetArtifact,
  DatasetBulkDeleteResponse,
  Experiment,
} from "../api/client";
import { requireAdminKeyForMutation } from "../lib/adminKey";

const AGE_PRESETS = [
  { label: "Older than 1 week", days: 7 },
  { label: "Older than 1 month", days: 30 },
  { label: "Older than 3 months", days: 90 },
  { label: "Older than 6 months", days: 180 },
] as const;

type Props = {
  open: boolean;
  onClose: () => void;
  onDeleted: (deletedIds: string[]) => void;
};

function formatCreatedAt(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function isOlderThan(createdAt: string, days: number): boolean {
  const cutoff = Date.now() - days * 24 * 60 * 60 * 1000;
  return new Date(createdAt).getTime() < cutoff;
}

function BulkDeleteConfirmDialog({
  count,
  deleteFiles,
  deleting,
  onCancel,
  onConfirm,
}: {
  count: number;
  deleteFiles: boolean;
  deleting: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center p-4">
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
        aria-labelledby="bulk-delete-confirm-title"
        className="relative bg-white rounded-lg shadow-lg border border-slate-200 p-6 max-w-md w-full"
      >
        <h2
          id="bulk-delete-confirm-title"
          className="text-lg font-semibold text-slate-900"
        >
          Delete {count} dataset{count === 1 ? "" : "s"}?
        </h2>
        <p className="text-sm text-slate-600 mt-2">
          This removes {count} registry entr{count === 1 ? "y" : "ies"}.
          {deleteFiles
            ? " Underlying files will be deleted on a best-effort basis; failures are reported after cleanup."
            : " Underlying files on disk are not deleted."}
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
            {deleting ? "Deleting..." : "Confirm delete"}
          </button>
        </div>
      </div>
    </div>
  );
}

export default function DatasetCleanupPanel({
  open,
  onClose,
  onDeleted,
}: Props) {
  const [datasets, setDatasets] = useState<DatasetArtifact[]>([]);
  const [experiments, setExperiments] = useState<Experiment[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [experimentFilter, setExperimentFilter] = useState<string>("");
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [deleteFiles, setDeleteFiles] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [result, setResult] = useState<DatasetBulkDeleteResponse | null>(null);

  const reset = useCallback(() => {
    setDatasets([]);
    setExperiments([]);
    setLoading(false);
    setError(null);
    setExperimentFilter("");
    setSelectedIds(new Set());
    setDeleteFiles(false);
    setConfirmOpen(false);
    setDeleting(false);
    setResult(null);
  }, []);

  useEffect(() => {
    if (!open) {
      reset();
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);

    Promise.all([api.datasets.list({ limit: 500 }), api.experiments.list()])
      .then(([datasetRows, experimentRows]) => {
        if (cancelled) return;
        setDatasets(datasetRows);
        setExperiments(experimentRows);
      })
      .catch((e: Error) => {
        if (cancelled) return;
        setError(e.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [open, reset]);

  const experimentNameById = useMemo(() => {
    const map = new Map<string, string>();
    for (const exp of experiments) {
      map.set(exp.id, exp.name);
    }
    return map;
  }, [experiments]);

  const experimentOptions = useMemo(() => {
    const ids = [...new Set(datasets.map((d) => d.experiment_id))].sort(
      (a, b) =>
        (experimentNameById.get(a) ?? a).localeCompare(
          experimentNameById.get(b) ?? b,
        ),
    );
    return ids.map((id) => ({
      id,
      label: experimentNameById.get(id) ?? id,
    }));
  }, [datasets, experimentNameById]);

  const filteredDatasets = useMemo(() => {
    if (!experimentFilter) return datasets;
    return datasets.filter((d) => d.experiment_id === experimentFilter);
  }, [datasets, experimentFilter]);

  const toggleId = (id: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const selectAllFiltered = () => {
    setSelectedIds(new Set(filteredDatasets.map((d) => d.id)));
  };

  const deselectAll = () => {
    setSelectedIds(new Set());
  };

  const selectOlderThan = (days: number) => {
    setSelectedIds(
      new Set(
        filteredDatasets
          .filter((d) => isOlderThan(d.created_at, days))
          .map((d) => d.id),
      ),
    );
  };

  const handleClose = () => {
    if (deleting) return;
    onClose();
  };

  const handleConfirmDelete = async () => {
    const ids = [...selectedIds];
    if (ids.length === 0) return;
    if (!requireAdminKeyForMutation()) return;

    setDeleting(true);
    setError(null);
    try {
      const response = await api.datasets.bulkDelete({
        ids,
        delete_files: deleteFiles,
      });
      setResult(response);
      setConfirmOpen(false);
      const deletedIds = ids.filter(
        (id) => !response.not_found_ids.includes(id),
      );
      onDeleted(deletedIds);
      setDatasets((prev) => prev.filter((d) => !deletedIds.includes(d.id)));
      setSelectedIds(new Set());
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setConfirmOpen(false);
    } finally {
      setDeleting(false);
    }
  };

  if (!open) return null;

  const truncated = datasets.length === 500;
  const allFilteredSelected =
    filteredDatasets.length > 0 &&
    filteredDatasets.every((d) => selectedIds.has(d.id));

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div
        className="bg-white rounded-lg border border-slate-200 shadow-xl max-w-3xl w-full max-h-[90vh] flex flex-col"
        role="dialog"
        aria-labelledby="dataset-cleanup-title"
      >
        <div className="border-b border-slate-200 px-5 py-4 shrink-0">
          <div className="flex items-center gap-2 text-violet-700 mb-1">
            <Trash2 className="w-5 h-5" />
            <h2
              id="dataset-cleanup-title"
              className="text-lg font-semibold text-slate-900"
            >
              Cleanup datasets
            </h2>
          </div>
          <p className="text-sm text-slate-500">
            Select registry entries to remove. Filters narrow the list;
            selection applies to visible rows.
          </p>
        </div>

        <div className="px-5 py-3 border-b border-slate-100 shrink-0 space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <label className="text-sm text-slate-600 shrink-0">
              Experiment
            </label>
            <select
              value={experimentFilter}
              onChange={(e) => setExperimentFilter(e.target.value)}
              className="text-sm border border-slate-200 rounded-md px-2 py-1.5 bg-white min-w-[12rem]"
            >
              <option value="">All experiments</option>
              {experimentOptions.map((opt) => (
                <option key={opt.id} value={opt.id}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div className="flex flex-wrap gap-2">
            {AGE_PRESETS.map((preset) => (
              <button
                key={preset.days}
                type="button"
                onClick={() => selectOlderThan(preset.days)}
                className="text-xs px-2.5 py-1 rounded-md border border-slate-200 text-slate-700 hover:bg-slate-50"
              >
                {preset.label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={allFilteredSelected ? deselectAll : selectAllFiltered}
              className="text-xs px-2.5 py-1 rounded-md border border-slate-200 text-slate-700 hover:bg-slate-50"
            >
              {allFilteredSelected ? "Deselect all" : "Select all"}
            </button>
            {selectedIds.size > 0 && (
              <button
                type="button"
                onClick={deselectAll}
                className="text-xs px-2.5 py-1 rounded-md text-slate-500 hover:text-slate-700"
              >
                Clear selection
              </button>
            )}
          </div>

          {truncated && (
            <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-md px-3 py-2">
              Showing the 500 most recent datasets. Older entries may not appear
              here.
            </p>
          )}
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-3 min-h-0">
          {loading && (
            <p className="text-sm text-slate-500 py-8 text-center">
              Loading datasets...
            </p>
          )}
          {!loading && error && (
            <p className="text-sm text-red-600 py-4">{error}</p>
          )}
          {!loading && !error && filteredDatasets.length === 0 && (
            <p className="text-sm text-slate-500 py-8 text-center">
              No datasets match the current filter.
            </p>
          )}
          {!loading && filteredDatasets.length > 0 && (
            <ul className="space-y-2">
              {filteredDatasets.map((d) => (
                <li
                  key={d.id}
                  className="flex items-start gap-3 border border-slate-200 rounded-md p-3 hover:border-violet-200"
                >
                  <input
                    type="checkbox"
                    checked={selectedIds.has(d.id)}
                    onChange={() => toggleId(d.id)}
                    className="mt-1 shrink-0"
                  />
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-slate-900">
                      {d.name}
                    </p>
                    <p className="text-xs font-mono text-slate-500 mt-0.5 truncate">
                      {d.uri}
                    </p>
                    <div className="flex flex-wrap gap-x-3 gap-y-1 mt-1 text-xs text-slate-500">
                      <span>
                        {experimentNameById.get(d.experiment_id) ??
                          d.experiment_id}
                      </span>
                      <span>{formatCreatedAt(d.created_at)}</span>
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        {result && (
          <div className="mx-5 mb-3 text-sm rounded-md border border-slate-200 bg-slate-50 px-3 py-2 shrink-0">
            <p className="text-slate-800">
              Deleted {result.deleted_count} registry entr
              {result.deleted_count === 1 ? "y" : "ies"}.
              {result.not_found_ids.length > 0 &&
                ` ${result.not_found_ids.length} not found.`}
              {result.file_delete_errors.length > 0 &&
                ` ${result.file_delete_errors.length} file deletion(s) failed.`}
            </p>
            {result.file_delete_errors.length > 0 && (
              <ul className="mt-2 text-xs text-red-700 space-y-1 max-h-24 overflow-y-auto">
                {result.file_delete_errors.map((err) => (
                  <li key={err.id}>
                    <span className="font-medium">{err.id}</span>: {err.error}{" "}
                    <span className="font-mono break-all">({err.uri})</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}

        <div className="border-t border-slate-200 px-5 py-4 shrink-0 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={deleteFiles}
              onChange={(e) => setDeleteFiles(e.target.checked)}
            />
            Also delete underlying files
          </label>
          <div className="flex items-center justify-end gap-2">
            <span className="text-sm text-slate-500 mr-2">
              {selectedIds.size} selected
            </span>
            <button
              type="button"
              onClick={handleClose}
              disabled={deleting}
              className="text-sm px-4 py-2 rounded-md border border-slate-200 text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              {result ? "Close" : "Cancel"}
            </button>
            {!result && (
              <button
                type="button"
                onClick={() => setConfirmOpen(true)}
                disabled={selectedIds.size === 0 || deleting}
                className="text-sm px-4 py-2 rounded-md bg-red-600 text-white hover:bg-red-700 disabled:opacity-50"
              >
                Delete {selectedIds.size} selected
              </button>
            )}
          </div>
        </div>
      </div>

      {confirmOpen && (
        <BulkDeleteConfirmDialog
          count={selectedIds.size}
          deleteFiles={deleteFiles}
          deleting={deleting}
          onCancel={() => {
            if (!deleting) setConfirmOpen(false);
          }}
          onConfirm={handleConfirmDelete}
        />
      )}
    </div>
  );
}
