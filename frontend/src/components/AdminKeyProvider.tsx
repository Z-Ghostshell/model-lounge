import { KeyRound } from "lucide-react";
import { ReactNode, useCallback, useEffect, useState } from "react";
import { hasAdminKey, setAdminKey } from "../lib/adminKey";

type Props = {
  children: ReactNode;
};

export default function AdminKeyProvider({ children }: Props) {
  const [ready, setReady] = useState(hasAdminKey());
  const [draft, setDraft] = useState("");
  const [showModal, setShowModal] = useState(false);

  const sync = useCallback(() => {
    setReady(hasAdminKey());
  }, []);

  useEffect(() => {
    if (!hasAdminKey()) {
      setShowModal(true);
    }
    sync();
    const onChange = () => sync();
    window.addEventListener("model-lounge-admin-key-changed", onChange);
    return () =>
      window.removeEventListener("model-lounge-admin-key-changed", onChange);
  }, [sync]);

  const save = () => {
    if (!draft.trim()) return;
    setAdminKey(draft);
    setDraft("");
    setShowModal(false);
    setReady(true);
  };

  return (
    <>
      {children}
      {showModal && !ready && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div
            className="bg-white rounded-lg border border-slate-200 shadow-xl max-w-md w-full p-6"
            role="dialog"
            aria-labelledby="admin-key-title"
          >
            <div className="flex items-center gap-2 text-violet-700 mb-2">
              <KeyRound className="w-5 h-5" />
              <h2
                id="admin-key-title"
                className="text-lg font-semibold text-slate-900"
              >
                Admin API key
              </h2>
            </div>
            <p className="text-sm text-slate-600 mb-4">
              Enter the same value as{" "}
              <code className="bg-slate-100 px-1 rounded text-xs">
                MODEL_LOUNGE_ADMIN_API_KEY
              </code>{" "}
              on the API server (see{" "}
              <code className="bg-slate-100 px-1 rounded text-xs">
                docker/local.env
              </code>
              ). It is saved in this browser until you clear it or change key.
            </p>
            <input
              type="password"
              autoFocus
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && save()}
              placeholder="Admin API key"
              className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm font-mono mb-4"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowModal(false)}
                className="px-4 py-2 text-sm text-slate-600 hover:text-slate-900"
              >
                Skip for now
              </button>
              <button
                type="button"
                onClick={save}
                disabled={!draft.trim()}
                className="px-4 py-2 rounded-lg bg-violet-600 text-white text-sm font-medium hover:bg-violet-700 disabled:opacity-50"
              >
                Save key
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
