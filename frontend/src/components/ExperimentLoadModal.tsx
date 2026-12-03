import { FileUp, FolderUp, Upload } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  api,
  ExperimentLoadPreviewFile,
  ExperimentYamlFile,
} from "../api/client";

type Props = {
  open: boolean;
  onClose: () => void;
  onLoaded?: () => void;
};

function isYamlFile(name: string): boolean {
  const lower = name.toLowerCase();
  return lower.endsWith(".yaml") || lower.endsWith(".yml");
}

async function readYamlFiles(files: FileList): Promise<ExperimentYamlFile[]> {
  const yamlFiles = Array.from(files)
    .filter((f) => isYamlFile(f.name))
    .sort((a, b) =>
      (a.webkitRelativePath || a.name).localeCompare(
        b.webkitRelativePath || b.name,
      ),
    );
  if (yamlFiles.length === 0) {
    throw new Error("No .yaml or .yml files found");
  }

  const readOne = (file: File): Promise<ExperimentYamlFile> =>
    new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () =>
        resolve({
          path: file.webkitRelativePath || file.name,
          content: reader.result as string,
        });
      reader.onerror = () =>
        reject(reader.error ?? new Error("Failed to read file"));
      reader.readAsText(file);
    });

  return Promise.all(yamlFiles.map(readOne));
}

const ACTION_LABELS: Record<
  ExperimentLoadPreviewFile["action"],
  { label: string; className: string }
> = {
  create: { label: "New", className: "bg-green-100 text-green-700" },
  update: { label: "Update", className: "bg-amber-100 text-amber-800" },
  skip: { label: "Skip", className: "bg-slate-100 text-slate-600" },
  error: { label: "Error", className: "bg-red-100 text-red-700" },
};

export default function ExperimentLoadModal({
  open,
  onClose,
  onLoaded,
}: Props) {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const folderInputRef = useRef<HTMLInputElement>(null);

  const [yamlFiles, setYamlFiles] = useState<ExperimentYamlFile[]>([]);
  const [previews, setPreviews] = useState<ExperimentLoadPreviewFile[]>([]);
  const [selectedPaths, setSelectedPaths] = useState<Set<string>>(new Set());
  const [overrideExisting, setOverrideExisting] = useState(false);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resultSummary, setResultSummary] = useState<string | null>(null);

  const reset = useCallback(() => {
    setYamlFiles([]);
    setPreviews([]);
    setSelectedPaths(new Set());
    setOverrideExisting(false);
    setLoadingPreview(false);
    setLoading(false);
    setError(null);
    setResultSummary(null);
  }, []);

  useEffect(() => {
    if (!open) reset();
  }, [open, reset]);

  const refreshPreview = useCallback(
    async (files: ExperimentYamlFile[], update: boolean) => {
      setLoadingPreview(true);
      setError(null);
      setResultSummary(null);
      try {
        const resp = await api.experiments.loadPreview(files, update);
        setPreviews(resp.files);
        const selectable = resp.files
          .filter((f) => f.action !== "error")
          .map((f) => f.path);
        setSelectedPaths(new Set(selectable));
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
        setPreviews([]);
        setSelectedPaths(new Set());
      } finally {
        setLoadingPreview(false);
      }
    },
    [],
  );

  useEffect(() => {
    if (!open || yamlFiles.length === 0) return;
    void refreshPreview(yamlFiles, overrideExisting);
  }, [open, yamlFiles, overrideExisting, refreshPreview]);

  const handleFilesPicked = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setError(null);
    setResultSummary(null);
    try {
      const parsed = await readYamlFiles(files);
      setYamlFiles(parsed);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setYamlFiles([]);
      setPreviews([]);
    }
  };

  const togglePath = (path: string) => {
    setSelectedPaths((prev) => {
      const next = new Set(prev);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });
  };

  const toggleAll = () => {
    const selectable = previews
      .filter((f) => f.action !== "error")
      .map((f) => f.path);
    if (selectedPaths.size === selectable.length) {
      setSelectedPaths(new Set());
    } else {
      setSelectedPaths(new Set(selectable));
    }
  };

  const handleLoad = async () => {
    if (yamlFiles.length === 0 || selectedPaths.size === 0) return;
    setLoading(true);
    setError(null);
    setResultSummary(null);
    try {
      const resp = await api.experiments.load(
        yamlFiles,
        Array.from(selectedPaths),
        overrideExisting,
      );
      const parts: string[] = [];
      if (resp.created) parts.push(`${resp.created} created`);
      if (resp.updated) parts.push(`${resp.updated} updated`);
      if (resp.skipped) parts.push(`${resp.skipped} skipped`);
      if (resp.failed) parts.push(`${resp.failed} failed`);
      setResultSummary(parts.join(", ") || "No changes");
      if (resp.failed === 0) {
        onLoaded?.();
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  };

  const handleClose = () => {
    if (loading) return;
    onClose();
  };

  if (!open) return null;

  const selectableCount = previews.filter((f) => f.action !== "error").length;
  const showFileList = yamlFiles.length > 0;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div
        className="bg-white rounded-lg border border-slate-200 shadow-xl max-w-2xl w-full max-h-[90vh] flex flex-col"
        role="dialog"
        aria-labelledby="experiment-load-title"
      >
        <div className="border-b border-slate-200 px-5 py-4 shrink-0">
          <div className="flex items-center gap-2 text-violet-700 mb-1">
            <Upload className="w-5 h-5" />
            <h2
              id="experiment-load-title"
              className="text-lg font-semibold text-slate-900"
            >
              Load experiments
            </h2>
          </div>
          <p className="text-sm text-slate-600">
            Import experiment YAML from a file or folder. Folder import scans
            all nested{" "}
            <code className="text-xs bg-slate-100 px-1 rounded">.yaml</code> and{" "}
            <code className="text-xs bg-slate-100 px-1 rounded">.yml</code>{" "}
            files.
          </p>
        </div>

        <div className="px-5 py-4 space-y-4 overflow-y-auto flex-1">
          <div className="flex flex-wrap gap-2">
            <input
              ref={fileInputRef}
              type="file"
              accept=".yaml,.yml"
              className="hidden"
              onChange={(e) => {
                void handleFilesPicked(e.target.files);
                e.target.value = "";
              }}
            />
            <input
              ref={folderInputRef}
              type="file"
              // @ts-expect-error webkitdirectory is non-standard but widely supported
              webkitdirectory=""
              multiple
              className="hidden"
              onChange={(e) => {
                void handleFilesPicked(e.target.files);
                e.target.value = "";
              }}
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={loading || loadingPreview}
              className="text-sm px-3 py-2 rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-50 inline-flex items-center gap-1.5 disabled:opacity-50"
            >
              <FileUp className="w-4 h-4 text-violet-600" />
              Choose YAML file
            </button>
            <button
              type="button"
              onClick={() => folderInputRef.current?.click()}
              disabled={loading || loadingPreview}
              className="text-sm px-3 py-2 rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-50 inline-flex items-center gap-1.5 disabled:opacity-50"
            >
              <FolderUp className="w-4 h-4 text-violet-600" />
              Choose folder
            </button>
          </div>

          <label className="flex items-center gap-2 text-sm text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={overrideExisting}
              onChange={(e) => setOverrideExisting(e.target.checked)}
              disabled={loading || loadingPreview || !showFileList}
              className="rounded border-slate-300 text-violet-600 focus:ring-violet-500"
            />
            Override existing experiments with the same name
          </label>

          {loadingPreview && (
            <p className="text-sm text-slate-500">Scanning YAML files...</p>
          )}

          {showFileList && !loadingPreview && previews.length > 0 && (
            <div className="rounded-lg border border-slate-200 overflow-hidden">
              {previews.length > 1 && (
                <div className="flex items-center justify-between px-3 py-2 bg-slate-50 border-b border-slate-200">
                  <span className="text-xs font-medium text-slate-600">
                    {yamlFiles.length} file{yamlFiles.length !== 1 ? "s" : ""}
                  </span>
                  <button
                    type="button"
                    onClick={toggleAll}
                    className="text-xs text-violet-700 hover:underline"
                  >
                    {selectedPaths.size === selectableCount
                      ? "Deselect all"
                      : "Select all"}
                  </button>
                </div>
              )}
              <ul className="divide-y divide-slate-100 max-h-64 overflow-y-auto">
                {previews.map((item) => {
                  const action = ACTION_LABELS[item.action];
                  const selectable = item.action !== "error";
                  return (
                    <li
                      key={item.path}
                      className="px-3 py-2.5 text-sm flex items-start gap-3"
                    >
                      {previews.length > 1 ? (
                        <input
                          type="checkbox"
                          checked={selectedPaths.has(item.path)}
                          disabled={!selectable || loading}
                          onChange={() => togglePath(item.path)}
                          className="mt-0.5 rounded border-slate-300 text-violet-600 focus:ring-violet-500 disabled:opacity-40"
                        />
                      ) : null}
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-mono text-xs text-slate-800 truncate">
                            {item.path}
                          </span>
                          <span
                            className={`text-xs px-2 py-0.5 rounded-full ${action.className}`}
                          >
                            {action.label}
                          </span>
                        </div>
                        {item.experiment_names.length > 0 ? (
                          <p className="text-xs text-slate-500 mt-0.5">
                            {item.experiment_names.join(", ")}
                          </p>
                        ) : null}
                        {item.errors.length > 0 ? (
                          <p className="text-xs text-red-600 mt-0.5">
                            {item.errors.join("; ")}
                          </p>
                        ) : null}
                      </div>
                    </li>
                  );
                })}
              </ul>
            </div>
          )}

          {error && (
            <div className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2">
              {error}
            </div>
          )}

          {resultSummary && (
            <div className="text-sm text-green-700 bg-green-50 border border-green-200 rounded-lg px-3 py-2">
              Load complete: {resultSummary}
            </div>
          )}
        </div>

        <div className="border-t border-slate-200 px-5 py-4 flex justify-end gap-2 shrink-0">
          <button
            type="button"
            onClick={handleClose}
            disabled={loading}
            className="px-4 py-2 text-sm text-slate-600 hover:text-slate-900 disabled:opacity-50"
          >
            {resultSummary ? "Close" : "Cancel"}
          </button>
          <button
            type="button"
            onClick={handleLoad}
            disabled={
              loading ||
              loadingPreview ||
              selectedPaths.size === 0 ||
              yamlFiles.length === 0
            }
            className="px-4 py-2 rounded-lg bg-violet-600 text-white text-sm font-medium hover:bg-violet-700 disabled:opacity-50"
          >
            {loading
              ? "Loading..."
              : selectedPaths.size > 0
                ? `Load ${selectedPaths.size} experiment${selectedPaths.size !== 1 ? "s" : ""}`
                : "Load"}
          </button>
        </div>
      </div>
    </div>
  );
}
