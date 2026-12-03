import { adminKeyHeaders, clearAdminKey, parseApiError } from "../lib/adminKey";

export {
  changeAdminKey,
  clearAdminKey,
  ensureAdminKey,
  getAdminKey,
  hasAdminKey,
  setAdminKey,
} from "../lib/adminKey";

const BASE = "/api/v1";

async function request<T>(path: string, opts?: RequestInit): Promise<T> {
  const { headers: extraHeaders, ...rest } = opts ?? {};
  const mergedHeaders: Record<string, string> = {
    "Content-Type": "application/json",
    ...(extraHeaders as Record<string, string> | undefined),
  };
  const resp = await fetch(`${BASE}${path}`, {
    ...rest,
    headers: mergedHeaders,
  });
  if (!resp.ok) {
    const body = await resp.text();
    if (resp.status === 401 && mergedHeaders["X-Model-Lounge-Admin-Key"]) {
      clearAdminKey();
    }
    throw new Error(parseApiError(`${resp.status}: ${body}`));
  }
  if (resp.status === 204) return undefined as T;
  return resp.json();
}

export const EXPERIMENT_GROUP_UNGROUPED = "__ungrouped__";

export interface Experiment {
  id: string;
  name: string;
  description: string | null;
  enabled: boolean;
  groups: string[];
  step_count: number;
  edge_count: number;
  created_at: string;
  updated_at: string;
}

export interface ExperimentDetail extends Experiment {
  definition: {
    name: string;
    default_training_env?: string | null;
    default_load_env?: string | null;
    nodes: { id: string; type: string; params: Record<string, unknown> }[];
    edges: { from: string; to: string }[];
  };
  context_schema: Record<string, unknown> | null;
}

export interface ExperimentYamlFile {
  path: string;
  content: string;
}

export type ExperimentLoadPreviewAction =
  "create" | "update" | "skip" | "error";

export interface ExperimentLoadPreviewFile {
  path: string;
  experiment_names: string[];
  action: ExperimentLoadPreviewAction;
  errors: string[];
}

export interface ExperimentLoadPreviewResponse {
  files: ExperimentLoadPreviewFile[];
}

export interface ExperimentLoadFileResult {
  path: string;
  result: "created" | "updated" | "skipped" | "failed";
  experiment_names: string[];
  errors: string[];
}

export interface ExperimentLoadResponse {
  created: number;
  updated: number;
  skipped: number;
  failed: number;
  files: ExperimentLoadFileResult[];
}

export interface StepExecution {
  id: string;
  step_id: string;
  step_type: string;
  status: string;
  error_message: string | null;
  artifact_path: string | null;
  duration_ms: number | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface Run {
  id: string;
  experiment_id: string;
  experiment_name: string | null;
  status: string;
  context: Record<string, unknown> | null;
  training_env?: string | null;
  load_env?: string | null;
  target_step_id: string | null;
  external_job_id: string | null;
  external_job_provider: string | null;
  started_at: string | null;
  finished_at: string | null;
  last_step_at: string | null;
  created_at: string;
}

export interface RunDetail extends Run {
  step_executions: StepExecution[];
}

export interface RunLogLine {
  seq: number;
  ts: string;
  level: string;
  logger: string;
  step_id: string | null;
  message: string;
}

export interface RunLogs {
  lines: RunLogLine[];
  next_after_seq: number;
  has_more: boolean;
}

export interface RunEnvironmentVariable {
  key: string;
  configured: boolean;
  is_secret: boolean;
  value: string | null;
  value_masked: string | null;
  source: string | null;
}

export interface RunStepEnvironment {
  step_id: string;
  step_type: string;
  execution_status: string;
  training_env_name: string | null;
  load_env_name: string | null;
  training_env_exists: boolean;
  load_env_exists: boolean;
  training_variables: RunEnvironmentVariable[];
  load_variables: RunEnvironmentVariable[];
  warnings: string[];
}

export interface ModelArtifact {
  id: string;
  experiment_id: string;
  experiment_run_id: string;
  name: string;
  version: string;
  uri: string;
  format: string;
  metrics: Record<string, unknown> | null;
  metadata: Record<string, unknown> | null;
  source_signal_slugs: string[];
  training_env: string | null;
  load_env: string | null;
  experiment_name: string | null;
  created_at: string;
}

export interface DeploymentDependency {
  role: string;
  target_deployment: string;
}

export interface DependencyStatus {
  role: string;
  target_deployment: string | null;
  required: boolean;
  satisfied: boolean;
  detail: string | null;
}

export interface DependentDeployment {
  id: string;
  name: string;
  version: string;
  role: string;
}

export interface InferenceDeployment {
  id: string;
  model_artifact_id: string;
  name: string;
  version: string;
  status: string;
  replicas: number;
  driver: string;
  k8s_deployment_name: string | null;
  k8s_service_name: string | null;
  endpoint_url: string | null;
  container_port: number;
  active: boolean;
  route_weights: Record<string, unknown> | null;
  error: string | null;
  created_at: string;
  updated_at: string;
  artifact_format: string | null;
  dependencies: DeploymentDependency[];
  required_roles: string[];
  dependency_status: DependencyStatus[];
  dependents: DependentDeployment[];
}

export interface ArtifactFileEntry {
  path: string;
  name: string;
  size_bytes: number;
  previewable: boolean;
  root: string;
}

export interface ArtifactListResponse {
  run_id: string;
  files: ArtifactFileEntry[];
}

export interface ArtifactContentResponse {
  path: string;
  content: string;
  media_type: string;
  truncated: boolean;
  size_bytes: number;
}

export interface DatasetArtifact {
  id: string;
  experiment_id: string;
  experiment_run_id: string;
  step_id: string | null;
  name: string;
  uri: string;
  format: string;
  row_count: number;
  feature_columns: string[];
  categorical_columns: string[];
  target_column: string | null;
  column_statistics: Record<string, unknown>;
  label_statistics: Record<string, unknown> | null;
  source_signal_slugs: string[];
  created_at: string;
}

export interface DatasetFileDeleteError {
  id: string;
  uri: string;
  error: string;
}

export interface DatasetBulkDeleteResponse {
  deleted_count: number;
  not_found_ids: string[];
  file_delete_errors: DatasetFileDeleteError[];
}

export interface EnvSummary {
  id: string;
  name: string;
  description: string | null;
  variable_count: number;
  created_at: string;
  updated_at: string;
}

export interface DcSignalEntity {
  slug: string;
  display_name?: string;
  entity_type?: string;
  row_count?: number;
}

export const api = {
  experiments: {
    list: (group?: string, enabled?: boolean) => {
      const params = new URLSearchParams();
      if (group) params.set("group", group);
      if (enabled !== undefined) params.set("enabled", String(enabled));
      const q = params.toString();
      return request<Experiment[]>(`/experiments${q ? `?${q}` : ""}`);
    },
    listGroups: () => request<string[]>("/experiments/groups"),
    get: (id: string) => request<ExperimentDetail>(`/experiments/${id}`),
    update: (id: string, body: { enabled?: boolean }) =>
      request<ExperimentDetail>(`/experiments/${id}`, {
        method: "PATCH",
        body: JSON.stringify(body),
        headers: adminKeyHeaders(),
      }),
    delete: (id: string) =>
      request<void>(`/experiments/${id}`, {
        method: "DELETE",
        headers: adminKeyHeaders(),
      }),
    loadPreview: (files: ExperimentYamlFile[], update: boolean) =>
      request<ExperimentLoadPreviewResponse>("/experiments/load/preview", {
        method: "POST",
        body: JSON.stringify({ files, update }),
      }),
    load: (
      files: ExperimentYamlFile[],
      selectedPaths: string[],
      update: boolean,
    ) =>
      request<ExperimentLoadResponse>("/experiments/load", {
        method: "POST",
        body: JSON.stringify({
          files,
          selected_paths: selectedPaths,
          update,
        }),
      }),
  },
  runs: {
    list: (limit = 50) => request<Run[]>(`/runs?limit=${limit}`),
    listForExperiment: (experimentId: string, limit = 50) =>
      request<Run[]>(`/experiments/${experimentId}/runs?limit=${limit}`),
    get: (id: string) => request<RunDetail>(`/runs/${id}`),
    trigger: (experimentId: string, body: Record<string, unknown>) =>
      request<Run>(`/experiments/${experimentId}/runs`, {
        method: "POST",
        body: JSON.stringify(body),
      }),
    poll: (id: string) => request<Run>(`/runs/${id}/poll`, { method: "POST" }),
    cancelStep: (runId: string, stepId: string) =>
      request<RunDetail>(
        `/runs/${runId}/steps/${encodeURIComponent(stepId)}/cancel`,
        {
          method: "POST",
        },
      ),
    restartStep: (runId: string, stepId: string) =>
      request<RunDetail>(
        `/runs/${runId}/steps/${encodeURIComponent(stepId)}/restart`,
        {
          method: "POST",
        },
      ),
    getStep: (runId: string, stepId: string) =>
      request<StepExecution>(
        `/runs/${runId}/steps/${encodeURIComponent(stepId)}`,
      ),
    getStepLogs: (runId: string, stepId: string, afterSeq = 0, limit = 500) =>
      request<RunLogs>(
        `/runs/${runId}/steps/${encodeURIComponent(stepId)}/logs?after_seq=${afterSeq}&limit=${limit}`,
      ),
    getStepEnvironment: (runId: string, stepId: string) =>
      request<RunStepEnvironment>(
        `/runs/${runId}/steps/${encodeURIComponent(stepId)}/environment`,
      ),
    listStepArtifacts: (runId: string, stepId: string) =>
      request<ArtifactListResponse>(
        `/runs/${runId}/steps/${encodeURIComponent(stepId)}/artifacts`,
      ),
    getStepArtifactContent: (runId: string, stepId: string, path: string) =>
      request<ArtifactContentResponse>(
        `/runs/${runId}/steps/${encodeURIComponent(stepId)}/artifacts/content?path=${encodeURIComponent(path)}`,
      ),
    datasets: (runId: string) =>
      request<DatasetArtifact[]>(`/runs/${runId}/datasets`),
  },
  datasets: {
    list: (params?: {
      experiment_id?: string;
      run_id?: string;
      limit?: number;
    }) => {
      const search = new URLSearchParams();
      if (params?.experiment_id)
        search.set("experiment_id", params.experiment_id);
      if (params?.run_id) search.set("run_id", params.run_id);
      if (params?.limit !== undefined)
        search.set("limit", String(params.limit));
      const q = search.toString();
      return request<DatasetArtifact[]>(`/datasets${q ? `?${q}` : ""}`);
    },
    get: (id: string) => request<DatasetArtifact>(`/datasets/${id}`),
    delete: (id: string) =>
      request<void>(`/datasets/${id}`, {
        method: "DELETE",
        headers: adminKeyHeaders(),
      }),
    bulkDelete: (body: { ids: string[]; delete_files: boolean }) =>
      request<DatasetBulkDeleteResponse>("/datasets/bulk-delete", {
        method: "POST",
        body: JSON.stringify(body),
        headers: adminKeyHeaders(),
      }),
  },
  artifacts: {
    list: (experimentId?: string) => {
      const q = experimentId ? `?experiment_id=${experimentId}` : "";
      return request<ModelArtifact[]>(`/artifacts${q}`);
    },
    get: (id: string) => request<ModelArtifact>(`/artifacts/${id}`),
  },
  deployments: {
    list: (name?: string) => {
      const q = name ? `?name=${encodeURIComponent(name)}` : "";
      return request<InferenceDeployment[]>(`/deployments${q}`);
    },
    get: (id: string) => request<InferenceDeployment>(`/deployments/${id}`),
    create: (body: {
      model_artifact_id: string;
      replicas?: number;
      set_active?: boolean;
      dependencies?: DeploymentDependency[];
    }) =>
      request<InferenceDeployment>("/deployments", {
        method: "POST",
        body: JSON.stringify(body),
        headers: adminKeyHeaders(),
      }),
    updateDependencies: (id: string, dependencies: DeploymentDependency[]) =>
      request<InferenceDeployment>(`/deployments/${id}/dependencies`, {
        method: "PUT",
        body: JSON.stringify({ dependencies }),
        headers: adminKeyHeaders(),
      }),
    scale: (id: string, replicas: number) =>
      request<InferenceDeployment>(`/deployments/${id}/scale`, {
        method: "POST",
        body: JSON.stringify({ replicas }),
        headers: adminKeyHeaders(),
      }),
    promote: (id: string) =>
      request<InferenceDeployment>(`/deployments/${id}/promote`, {
        method: "POST",
        headers: adminKeyHeaders(),
      }),
    stop: (id: string) =>
      request<InferenceDeployment>(`/deployments/${id}/stop`, {
        method: "POST",
        headers: adminKeyHeaders(),
      }),
    delete: (id: string) =>
      request<void>(`/deployments/${id}`, {
        method: "DELETE",
        headers: adminKeyHeaders(),
      }),
    sampleInstance: (id: string) =>
      request<{
        instance: Record<string, unknown>;
        dataset_id: string;
        dataset_name: string;
        row_count: number;
      }>(`/deployments/${id}/sample-instance`),
    predict: (name: string, instances: Record<string, unknown>[]) =>
      request<{ predictions: Record<string, unknown>[] }>(
        `/deployments/by-name/${encodeURIComponent(name)}/predict`,
        {
          method: "POST",
          body: JSON.stringify({ instances }),
        },
      ),
  },
  artifactFiles: {
    list: (runId: string) =>
      request<ArtifactListResponse>(`/runs/${runId}/artifacts`),
    getContent: (runId: string, path: string) =>
      request<ArtifactContentResponse>(
        `/runs/${runId}/artifacts/content?path=${encodeURIComponent(path)}`,
      ),
  },
  trainingEnvs: {
    list: () => request<EnvSummary[]>("/training-envs"),
    get: (id: string) =>
      request<EnvSummary & { variables: unknown[] }>(`/training-envs/${id}`),
  },
  loadEnvs: {
    list: () => request<EnvSummary[]>("/load-envs"),
    get: (id: string) =>
      request<EnvSummary & { variables: unknown[] }>(`/load-envs/${id}`),
  },
  features: {
    listEntities: () => request<DcSignalEntity[]>("/features/entities"),
    listRows: (slug: string, limit = 50, offset = 0) =>
      request<{ items?: unknown[]; rows?: unknown[]; total?: number }>(
        `/features/entities/${slug}/rows?limit=${limit}&offset=${offset}`,
      ),
  },
  steps: {
    list: () => request<{ type: string; doc: string }[]>("/steps"),
  },
};
