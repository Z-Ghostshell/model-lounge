import pytest

from model_lounge_app.artifacts.browser import (
    list_run_artifacts,
    list_step_artifacts,
    read_run_artifact,
    read_step_artifact,
)


def test_list_and_read_materialized_artifacts(tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACT_LOCAL_ROOT", str(tmp_path))
    from model_lounge_app.settings import get_settings

    get_settings.cache_clear()

    exp_id, run_id = "exp-1", "run-1"
    run_base = tmp_path / exp_id / run_id
    run_base.mkdir(parents=True)
    (run_base / "feature_export.json").write_text('{"rows": 10}', encoding="utf-8")
    sub = run_base / "outputs"
    sub.mkdir()
    (sub / "metrics.json").write_text('{"rmse": 0.5}', encoding="utf-8")

    listing = list_run_artifacts(experiment_id=exp_id, run_id=run_id)
    paths = {f.path for f in listing.files}
    assert "materialized/feature_export.json" in paths
    assert "outputs/metrics.json" in paths

    body = read_run_artifact(
        experiment_id=exp_id,
        run_id=run_id,
        relative_path="outputs/metrics.json",
    )
    assert '"rmse"' in body.content


def test_path_traversal_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACT_LOCAL_ROOT", str(tmp_path))
    from model_lounge_app.settings import get_settings

    get_settings.cache_clear()

    exp_id, run_id = "exp-1", "run-1"
    run_base = tmp_path / exp_id / run_id
    run_base.mkdir(parents=True)
    (run_base / "ok.json").write_text("{}", encoding="utf-8")

    with pytest.raises((FileNotFoundError, ValueError)):
        read_run_artifact(
            experiment_id=exp_id,
            run_id=run_id,
            relative_path="materialized/../../etc/passwd",
        )


def test_list_step_artifacts(tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACT_LOCAL_ROOT", str(tmp_path))
    from model_lounge_app.settings import get_settings

    get_settings.cache_clear()

    exp_id, run_id, step_id = "exp-1", "run-1", "feature_export"
    run_base = tmp_path / exp_id / run_id
    run_base.mkdir(parents=True)
    (run_base / "feature_export.json").write_text('{"rows": 10}', encoding="utf-8")
    (run_base / "other_step.json").write_text('{"x": 1}', encoding="utf-8")

    step_dir = run_base / step_id
    step_dir.mkdir()
    (step_dir / "extra.csv").write_text("a,b\n1,2", encoding="utf-8")

    listing = list_step_artifacts(experiment_id=exp_id, run_id=run_id, step_id=step_id)
    paths = {f.path for f in listing.files}
    assert "materialized/feature_export.json" in paths
    assert f"{step_id}/extra.csv" in paths
    assert "materialized/other_step.json" not in paths

    body = read_step_artifact(
        experiment_id=exp_id,
        run_id=run_id,
        step_id=step_id,
        relative_path=f"{step_id}/extra.csv",
    )
    assert "a,b" in body.content


def test_step_artifact_path_traversal(tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACT_LOCAL_ROOT", str(tmp_path))
    from model_lounge_app.settings import get_settings

    get_settings.cache_clear()

    exp_id, run_id, step_id = "exp-1", "run-1", "train"
    run_base = tmp_path / exp_id / run_id
    (run_base / step_id).mkdir(parents=True)
    (run_base / step_id / "ok.txt").write_text("ok", encoding="utf-8")

    with pytest.raises((FileNotFoundError, ValueError)):
        read_step_artifact(
            experiment_id=exp_id,
            run_id=run_id,
            step_id=step_id,
            relative_path=f"{step_id}/../../etc/passwd",
        )
