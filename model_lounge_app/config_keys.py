"""Allowlisted env profile keys for training and load environments."""

TRAINING_ENV_KEYS: list[str] = [
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_DEFAULT_REGION",
    "AWS_REGION",
    "SAGEMAKER_ROLE_ARN",
    "SAGEMAKER_BUCKET",
    "GOOGLE_APPLICATION_CREDENTIALS",
    "GCP_PROJECT_ID",
    "GCP_REGION",
    "VERTEX_AI_STAGING_BUCKET",
]

LOAD_ENV_KEYS: list[str] = [
    "ARTIFACT_URI_PREFIX",
    "S3_BUCKET",
    "S3_PREFIX",
    "GCS_BUCKET",
    "GCS_PREFIX",
    "LOCAL_ARTIFACT_ROOT",
]

SECRET_KEYS: frozenset[str] = frozenset(
    {
        "AWS_SECRET_ACCESS_KEY",
        "GOOGLE_APPLICATION_CREDENTIALS",
    }
)
