import { useEffect, useState } from "react";
import { api, EnvSummary } from "../api/client";

type EnvTab = "training" | "load";

function EnvCard({ env }: { env: EnvSummary }) {
  return (
    <div className="bg-white border border-slate-200 rounded-lg p-4">
      <p className="font-medium">{env.name}</p>
      {env.description && (
        <p className="text-sm text-slate-500">{env.description}</p>
      )}
      <p className="text-xs text-slate-400 mt-1">
        {env.variable_count} variables configured
      </p>
    </div>
  );
}

export default function EnvironmentList() {
  const [tab, setTab] = useState<EnvTab>("training");
  const [trainingEnvs, setTrainingEnvs] = useState<EnvSummary[]>([]);
  const [loadEnvs, setLoadEnvs] = useState<EnvSummary[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([api.trainingEnvs.list(), api.loadEnvs.list()])
      .then(([t, l]) => {
        setTrainingEnvs(t);
        setLoadEnvs(l);
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading)
    return <div className="text-slate-500 py-12 text-center">Loading...</div>;

  const envs = tab === "training" ? trainingEnvs : loadEnvs;
  const emptyLabel =
    tab === "training"
      ? "No training env profiles yet."
      : "No load env profiles yet.";

  const tabClass = (t: EnvTab) =>
    `px-3 py-1.5 text-sm rounded-md cursor-pointer transition-colors ${
      tab === t
        ? "bg-violet-100 text-violet-700 font-medium"
        : "text-slate-600 hover:text-violet-600 hover:bg-slate-100"
    }`;

  return (
    <div>
      <h1 className="text-2xl font-semibold text-slate-900 mb-4">
        Environments
      </h1>

      <div className="flex items-center gap-1 mb-6 bg-slate-100 rounded-lg p-1 w-fit">
        <button
          type="button"
          className={tabClass("training")}
          onClick={() => setTab("training")}
        >
          Training
        </button>
        <button
          type="button"
          className={tabClass("load")}
          onClick={() => setTab("load")}
        >
          Load
        </button>
      </div>

      <div className="space-y-2">
        {envs.map((env) => (
          <EnvCard key={env.id} env={env} />
        ))}
        {envs.length === 0 && <p className="text-slate-500">{emptyLabel}</p>}
      </div>
    </div>
  );
}
