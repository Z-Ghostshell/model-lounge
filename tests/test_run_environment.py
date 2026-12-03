from __future__ import annotations

from unittest.mock import MagicMock

from model_lounge_app.crud import training_env as training_env_crud
from model_lounge_app.run_environment import build_run_environment, build_step_environment


def test_build_run_environment_shows_missing_profiles(db_session, monkeypatch) -> None:
    for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "SAGEMAKER_ROLE_ARN"):
        monkeypatch.delenv(key, raising=False)

    experiment = MagicMock()
    experiment.name = "model_base"
    experiment.description = None
    experiment.definition = {
        "name": "model_base",
        "default_training_env": "default",
        "default_load_env": "default",
        "nodes": [
            {
                "id": "train_model",
                "type": "train.lightgbm_local",
                "params": {},
            }
        ],
        "edges": [],
    }

    se = MagicMock()
    se.step_id = "train_model"
    se.step_type = "train.lightgbm_local"
    se.status = "failed"

    run = MagicMock()
    run.experiment = experiment
    run.experiment_id = "exp-1"
    run.training_env = None
    run.load_env = None
    run.step_executions = [se]

    result = build_run_environment(run, db_session)
    assert result.default_training_env == "default"
    step = result.steps[0]
    assert step.training_env_name == "default"
    assert step.training_env_exists is False
    assert any("does not exist" in w for w in step.warnings)

    training_env_crud.create(db_session, name="default")
    db_session.commit()
    result2 = build_run_environment(run, db_session)
    assert result2.steps[0].training_env_exists is True
    assert any("no configured variables" in w.lower() for w in result2.steps[0].warnings)

    training_env_crud.update_variables(
        db_session,
        training_env_crud.get_by_name(db_session, "default").id,
        {"AWS_ACCESS_KEY_ID": "AKIA123", "AWS_SECRET_ACCESS_KEY": "secret"},
    )
    db_session.commit()
    result3 = build_run_environment(run, db_session)
    secret_var = next(v for v in result3.steps[0].training_variables if v.key == "AWS_SECRET_ACCESS_KEY")
    assert secret_var.is_secret is True
    assert secret_var.value is None
    assert secret_var.value_masked is not None


def test_build_step_environment_single_step(db_session, monkeypatch) -> None:
    for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.delenv(key, raising=False)

    experiment = MagicMock()
    experiment.name = "model_base"
    experiment.description = None
    experiment.definition = {
        "name": "model_base",
        "default_training_env": "default",
        "default_load_env": "default",
        "nodes": [
            {"id": "step_a", "type": "train.lightgbm_local", "params": {}},
            {"id": "step_b", "type": "transform.tabular_dataset", "params": {}},
        ],
        "edges": [],
    }

    se_a = MagicMock()
    se_a.step_id = "step_a"
    se_a.step_type = "train.lightgbm_local"
    se_a.status = "success"

    se_b = MagicMock()
    se_b.step_id = "step_b"
    se_b.step_type = "transform.tabular_dataset"
    se_b.status = "running"

    run = MagicMock()
    run.experiment = experiment
    run.experiment_id = "exp-1"
    run.training_env = None
    run.load_env = None
    run.step_executions = [se_a, se_b]

    result = build_step_environment(run, "step_a", db_session)
    assert result is not None
    assert result.step_id == "step_a"
    assert result.step_type == "train.lightgbm_local"
    assert result.execution_status == "success"

    result_b = build_step_environment(run, "step_b", db_session)
    assert result_b is not None
    assert result_b.step_id == "step_b"

    result_missing = build_step_environment(run, "nonexistent", db_session)
    assert result_missing is None
