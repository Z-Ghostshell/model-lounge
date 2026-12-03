"""Submit a SageMaker training job."""

from __future__ import annotations

import os
import uuid
from typing import TYPE_CHECKING, Any

from model_lounge_app.database.enums import ExternalJobProvider
from model_lounge_app.engine.context import RunContext
from model_lounge_app.steps.base import BaseStep

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from model_lounge_app.database.models.experiment_run import ExperimentRun


class SageMakerSubmitStep(BaseStep):
    step_type = "train.sagemaker_submit"

    async def execute(
        self,
        ctx: RunContext,
        inputs: dict[str, Any],
        db: Session,
        run: ExperimentRun,
    ) -> dict[str, Any]:
        job_name = self.params.get("job_name") or f"ml-{ctx.experiment_name[:20]}-{ctx.run_id[:8]}"
        job_name = "".join(c if c.isalnum() or c == "-" else "-" for c in job_name)[:63]

        role_arn = os.environ.get("SAGEMAKER_ROLE_ARN", "").strip()
        bucket = os.environ.get("SAGEMAKER_BUCKET", "").strip()
        entry_script = self.params.get("entry_script", "")
        instance_type = self.params.get("instance_type", "ml.m5.xlarge")

        if role_arn and bucket:
            try:
                import boto3

                client = boto3.client("sagemaker", region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"))
                output_path = f"s3://{bucket}/model-lounge/{ctx.experiment_id}/{ctx.run_id}/"
                client.create_training_job(
                    TrainingJobName=job_name,
                    RoleArn=role_arn,
                    AlgorithmSpecification={
                        "TrainingImage": self.params.get("training_image", "246618743249.dkr.ecr.us-west-2.amazonaws.com/sagemaker-xgboost:1.7-1"),
                        "TrainingInputMode": "File",
                    },
                    InputDataConfig=[
                        {
                            "ChannelName": "train",
                            "DataSource": {
                                "S3DataSource": {
                                    "S3DataType": "S3Prefix",
                                    "S3Uri": self.params.get("train_data_uri", output_path),
                                    "S3DataDistributionType": "FullyReplicated",
                                }
                            },
                            "ContentType": "text/csv",
                        }
                    ],
                    OutputDataConfig={"S3OutputPath": output_path},
                    ResourceConfig={
                        "InstanceType": instance_type,
                        "InstanceCount": 1,
                        "VolumeSizeInGB": 30,
                    },
                    StoppingCondition={"MaxRuntimeInSeconds": int(self.params.get("max_runtime_seconds", 3600))},
                    HyperParameters={k: str(v) for k, v in (self.params.get("hyperparameters") or {}).items()},
                )
                provider = ExternalJobProvider.SAGEMAKER.value
            except Exception:
                job_name = f"mock-sm-{uuid.uuid4().hex[:12]}"
                provider = ExternalJobProvider.MOCK.value
        else:
            job_name = f"mock-sm-{uuid.uuid4().hex[:12]}"
            provider = ExternalJobProvider.MOCK.value

        return {
            "external_job_id": job_name,
            "external_job_provider": provider,
            "awaiting_external": True,
            "entry_script": entry_script,
            "source_signal_slugs": inputs.get("source_signal_slugs") or [],
        }
