import enum


class RunStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    AWAITING_EXTERNAL = "awaiting_external"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StepExecutionStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


class ExternalJobProvider(str, enum.Enum):
    SAGEMAKER = "sagemaker"
    VERTEX_AUTOML = "vertex_automl"
    MOCK = "mock"


class DeploymentStatus(str, enum.Enum):
    PENDING = "pending"
    DEPLOYING = "deploying"
    READY = "ready"
    UPDATING = "updating"
    STOPPED = "stopped"
    FAILED = "failed"


class ServingDriver(str, enum.Enum):
    KUBE = "kube"
    LOCAL = "local"
