# Training and load environments

Named credential profiles stored in Postgres, applied at step execution via `universe-env-context`.

## Training env keys

- `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION`
- `SAGEMAKER_ROLE_ARN`, `SAGEMAKER_BUCKET`
- `GCP_PROJECT_ID`, `GCP_REGION`, `VERTEX_AI_STAGING_BUCKET`
- `GOOGLE_APPLICATION_CREDENTIALS`

## Load env keys

- `ARTIFACT_URI_PREFIX`, `S3_BUCKET`, `S3_PREFIX`
- `GCS_BUCKET`, `GCS_PREFIX`, `LOCAL_ARTIFACT_ROOT`

## Resolution order

Per step: `step.training_env` → run `training_env` → experiment `default_training_env`.

Same pattern for `load_env`.

## API

- `GET/POST /api/v1/training-envs`
- `GET/POST /api/v1/load-envs`

Admin mutations require `X-Model-Lounge-Admin-Key`.
