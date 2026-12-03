import { Navigate, Route, Routes } from "react-router-dom";
import AppLayout from "./components/AppLayout";
import DeploymentList from "./pages/DeploymentList";
import DatasetList from "./pages/DatasetList";
import EnvironmentList from "./pages/EnvironmentList";
import ExperimentDetail from "./pages/ExperimentDetail";
import ExperimentList from "./pages/ExperimentList";
import FeatureList from "./pages/FeatureList";
import MetricsExplorer from "./pages/MetricsExplorer";
import ModelDetail from "./pages/ModelDetail";
import ModelRegistry from "./pages/ModelRegistry";
import RunDetail from "./pages/RunDetail";
import RunList from "./pages/RunList";
import StepDetail from "./pages/StepDetail";

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/" element={<Navigate to="/experiments" replace />} />
        <Route path="/experiments" element={<ExperimentList />} />
        <Route path="/experiments/:id" element={<ExperimentDetail />} />
        <Route path="/runs" element={<RunList />} />
        <Route path="/runs/:id/steps/:stepId" element={<StepDetail />} />
        <Route path="/runs/:id" element={<RunDetail />} />
        <Route path="/models" element={<ModelRegistry />} />
        <Route path="/models/:id" element={<ModelDetail />} />
        <Route path="/metrics" element={<MetricsExplorer />} />
        <Route path="/deployments" element={<DeploymentList />} />
        <Route path="/datasets" element={<DatasetList />} />
        <Route path="/environments" element={<EnvironmentList />} />
        <Route path="/features" element={<FeatureList />} />
      </Route>
    </Routes>
  );
}
