# Model Lounge: Design

## Overview

Model Lounge is the model lifecycle gateway: experiment definitions, external training job submission, model artifact registry, and navigation metadata. Training compute runs outside Model Lounge (SageMaker, Vertex AutoML, etc.); this service owns config, orchestration state, and the artifact catalog.

## Core abstractions

| Concept | Description |
|---------|-------------|
| **Experiment** | Named DAG (YAML or API) defining feature export → transform → train/submit steps |
| **Experiment run** | One execution with context, training/load env profiles, optional external job |
| **Step** | Pluggable Python class (`BaseStep`) registered by `step_type` |
| **Training env** | Credential profile for cloud trainers (AWS, GCP) |
| **Load env** | Artifact destination profile (S3, GCS, local PVC) |
| **Model artifact** | Registry row + blob URI produced by a run |

## Data Concierge integration

All signal/feature reads go through the Data Concierge HTTP API (`DATA_CONCIERGE_BASE_URL`). Model Lounge does not connect to the signal Postgres directly.

## Run status machine

`pending` → `running` → `awaiting_external` (optional) → `success` | `failed`

External jobs are polled by `model-lounge poller start` or `POST /api/v1/runs/{id}/poll`.

## Phase 2 (in progress)

- **InferenceDeployment** linked to `ModelArtifact` — implemented (`inference_deployments` table, `/api/v1/deployments`)
- **Model server** — `model-lounge model-server start` in the same image; format-keyed loaders (LightGBM first)
- **Deployments control plane** — create/promote/scale/stop; backend proxies `/api/v1/deployments/by-name/{name}/predict`
- **Drivers** — `SERVING_MODE=local` (subprocess) or `kube` (Deployment + ClusterIP Service)
- UI `/deployments` tab

Deferred: step type `serve.launch`, weighted canary, HPA.

## Storage

- **App Postgres**: experiments, runs, step executions, artifacts, env profiles
- **Artifact files**: local path or GCS under `ARTIFACT_LOCAL_ROOT` / `ARTIFACT_GCS_BUCKET`

See also: [experiment_dsl.md](experiment_dsl.md), [dc_integration.md](dc_integration.md), [training_envs.md](training_envs.md).
