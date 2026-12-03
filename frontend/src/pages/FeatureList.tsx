import { useEffect, useState } from "react";
import { api, DcSignalEntity } from "../api/client";

export default function FeatureList() {
  const [entities, setEntities] = useState<DcSignalEntity[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [rows, setRows] = useState<unknown[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.features
      .listEntities()
      .then(setEntities)
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const loadRows = async (slug: string) => {
    setSelected(slug);
    setRows([]);
    try {
      const data = await api.features.listRows(slug, 20);
      setRows(data.items ?? data.rows ?? []);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  if (loading)
    return <div className="text-slate-500 py-12 text-center">Loading...</div>;

  return (
    <div>
      <h1 className="text-2xl font-semibold text-slate-900 mb-2">
        Features (Data Concierge)
      </h1>
      <p className="text-sm text-slate-500 mb-6">
        Read-only signal catalog proxied from Data Concierge.
      </p>
      {error && <p className="text-red-600 text-sm mb-4">{error}</p>}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="space-y-2">
          {entities.map((e) => (
            <button
              key={e.slug}
              type="button"
              onClick={() => loadRows(e.slug)}
              className={`w-full text-left border rounded p-3 text-sm ${
                selected === e.slug
                  ? "border-violet-400 bg-violet-50"
                  : "border-slate-200 bg-white"
              }`}
            >
              <span className="font-medium">{e.slug}</span>
              {e.row_count != null && (
                <span className="text-slate-400 ml-2">({e.row_count})</span>
              )}
            </button>
          ))}
        </div>
        <div className="md:col-span-2 bg-white border border-slate-200 rounded p-4">
          {selected ? (
            <pre className="text-xs overflow-auto max-h-96">
              {JSON.stringify(rows, null, 2)}
            </pre>
          ) : (
            <p className="text-slate-500 text-sm">
              Select a signal entity to preview rows.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
