import {
  Activity,
  Box,
  Database,
  ExternalLink,
  FlaskConical,
  KeyRound,
  Layers,
  LineChart,
  Radio,
  Rocket,
  Table2,
} from "lucide-react";
import { Link, NavLink, Outlet } from "react-router-dom";
import { useAdminKeyReady } from "../hooks/useAdminKeyReady";
import AdminKeyProvider from "./AdminKeyProvider";
import { changeAdminKey, ensureAdminKey } from "../lib/adminKey";
import { getDataConciergeUrl } from "../lib/siblingAppUrls";

function NavAdminKey() {
  const ready = useAdminKeyReady();
  if (!ready) {
    return (
      <button
        type="button"
        onClick={() => ensureAdminKey()}
        className="text-xs text-amber-700 bg-amber-50 border border-amber-200 px-2 py-1 rounded hover:bg-amber-100"
      >
        Set admin key
      </button>
    );
  }
  return (
    <button
      type="button"
      onClick={() => changeAdminKey()}
      className="text-xs text-slate-500 hover:text-violet-600 flex items-center gap-1"
      title="Change admin API key"
    >
      <KeyRound className="w-3.5 h-3.5" />
      Change key
    </button>
  );
}

function AppLayoutInner() {
  const linkClass = ({ isActive }: { isActive: boolean }) =>
    `flex items-center gap-1 hover:text-violet-600 ${isActive ? "text-violet-700 font-medium" : ""}`;

  return (
    <div className="min-h-screen bg-slate-50">
      <nav className="bg-white border-b border-slate-200 px-6 py-3">
        <div className="max-w-7xl mx-auto flex items-center gap-6">
          <div className="flex items-center gap-2">
            <Link
              to="/experiments"
              className="flex items-center gap-2 text-violet-700 font-semibold text-lg"
            >
              <FlaskConical className="w-5 h-5" />
              Model Lounge
            </Link>
            {getDataConciergeUrl() ? (
            <a
              href={getDataConciergeUrl() ?? undefined}
              target="_blank"
              rel="noopener noreferrer"
              title="Open Data Concierge"
              className="flex items-center gap-1 text-xs text-slate-500 hover:text-concierge-700 border border-slate-200 rounded-md px-2 py-1"
            >
              <Database className="w-3.5 h-3.5" />
              Data Concierge
              <ExternalLink className="w-3 h-3 opacity-60" />
            </a>
            ) : null}
          </div>
          <div className="flex items-center gap-4 text-sm text-slate-600">
            <NavLink to="/experiments" className={linkClass}>
              <Layers className="w-4 h-4" />
              Experiments
            </NavLink>
            <NavLink to="/runs" className={linkClass}>
              <Activity className="w-4 h-4" />
              Runs
            </NavLink>
            <NavLink to="/models" className={linkClass}>
              <Box className="w-4 h-4" />
              Models
            </NavLink>
            <NavLink to="/metrics" className={linkClass}>
              <LineChart className="w-4 h-4" />
              Metrics
            </NavLink>
            <NavLink to="/deployments" className={linkClass}>
              <Rocket className="w-4 h-4" />
              Deployments
            </NavLink>
            <NavLink to="/datasets" className={linkClass}>
              <Table2 className="w-4 h-4" />
              Datasets
            </NavLink>
            <NavLink to="/features" className={linkClass}>
              <Radio className="w-4 h-4" />
              Features
            </NavLink>
            <NavLink to="/environments" className={linkClass}>
              Environments
            </NavLink>
          </div>
          <div className="ml-auto">
            <NavAdminKey />
          </div>
        </div>
      </nav>
      <main className="max-w-7xl mx-auto px-6 py-6">
        <Outlet />
      </main>
    </div>
  );
}

export default function AppLayout() {
  return (
    <AdminKeyProvider>
      <AppLayoutInner />
    </AdminKeyProvider>
  );
}
