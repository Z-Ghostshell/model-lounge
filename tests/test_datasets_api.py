from fastapi.testclient import TestClient

from model_lounge_app.app import create_app
from model_lounge_app.database.connection import get_db
from model_lounge_app.database.models.dataset_artifact import DatasetArtifact


def test_list_run_datasets_endpoint(db_session) -> None:
    from model_lounge_app.database.models.experiment import Experiment
    from model_lounge_app.database.models.experiment_run import ExperimentRun

    experiment = Experiment(
        id="exp-api-1",
        name="api_test_exp",
        description=None,
        definition={"nodes": [], "edges": []},
        context_schema=None,
        groups=[],
        enabled=True,
    )
    run = ExperimentRun(id="run-api-1", experiment_id="exp-api-1", status="success", context={})
    dataset = DatasetArtifact(
        id="dataset-api-1",
        experiment_id="exp-api-1",
        experiment_run_id="run-api-1",
        step_id="register_dataset",
        name="api_test_train",
        uri="/tmp/train.parquet",
        format="parquet",
        row_count=10,
        feature_columns=["a"],
        categorical_columns=[],
        target_column="y",
        column_statistics={"a": {"dtype": "float", "count": 10, "null_rate": 0.0, "present": 10}},
        label_statistics={"column": "y", "present": 10, "null_rate": 0.0},
        source_signal_slugs=["sample_entity"],
    )
    db_session.add(experiment)
    db_session.add(run)
    db_session.add(dataset)
    db_session.commit()

    app = create_app()

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    response = client.get("/api/v1/runs/run-api-1/datasets")
    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["name"] == "api_test_train"
    assert payload[0]["row_count"] == 10
    assert payload[0]["target_column"] == "y"

    detail = client.get("/api/v1/datasets/dataset-api-1")
    assert detail.status_code == 200
    assert detail.json()["column_statistics"]["a"]["dtype"] == "float"


def test_delete_dataset_endpoint(db_session, monkeypatch) -> None:
    from model_lounge_app.database.models.experiment import Experiment
    from model_lounge_app.database.models.experiment_run import ExperimentRun
    from model_lounge_app.settings import get_settings

    monkeypatch.setenv("MODEL_LOUNGE_ADMIN_API_KEY", "test-admin-key")
    get_settings.cache_clear()

    experiment = Experiment(
        id="exp-del-1",
        name="delete_test_exp",
        description=None,
        definition={"nodes": [], "edges": []},
        context_schema=None,
        groups=[],
        enabled=True,
    )
    run = ExperimentRun(id="run-del-1", experiment_id="exp-del-1", status="success", context={})
    dataset = DatasetArtifact(
        id="dataset-del-1",
        experiment_id="exp-del-1",
        experiment_run_id="run-del-1",
        step_id="register_dataset",
        name="delete_me",
        uri="/tmp/train.parquet",
        format="parquet",
        row_count=5,
        feature_columns=["a"],
        categorical_columns=[],
        target_column="y",
        column_statistics={},
        label_statistics=None,
        source_signal_slugs=[],
    )
    db_session.add(experiment)
    db_session.add(run)
    db_session.add(dataset)
    db_session.commit()

    app = create_app()

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    missing = client.delete(
        "/api/v1/datasets/missing-id",
        headers={"X-Model-Lounge-Admin-Key": "test-admin-key"},
    )
    assert missing.status_code == 404

    unauthorized = client.delete("/api/v1/datasets/dataset-del-1")
    assert unauthorized.status_code == 401

    response = client.delete(
        "/api/v1/datasets/dataset-del-1",
        headers={"X-Model-Lounge-Admin-Key": "test-admin-key"},
    )
    assert response.status_code == 204
    assert db_session.query(DatasetArtifact).filter(DatasetArtifact.id == "dataset-del-1").first() is None


def _seed_dataset(
    db_session,
    *,
    dataset_id: str,
    experiment_id: str,
    run_id: str,
    name: str,
    uri: str,
) -> None:
    from model_lounge_app.database.models.experiment import Experiment
    from model_lounge_app.database.models.experiment_run import ExperimentRun

    experiment = db_session.query(Experiment).filter(Experiment.id == experiment_id).first()
    if experiment is None:
        experiment = Experiment(
            id=experiment_id,
            name=f"exp_{experiment_id}",
            description=None,
            definition={"nodes": [], "edges": []},
            context_schema=None,
            groups=[],
            enabled=True,
        )
        db_session.add(experiment)

    run = db_session.query(ExperimentRun).filter(ExperimentRun.id == run_id).first()
    if run is None:
        run = ExperimentRun(id=run_id, experiment_id=experiment_id, status="success", context={})
        db_session.add(run)

    dataset = DatasetArtifact(
        id=dataset_id,
        experiment_id=experiment_id,
        experiment_run_id=run_id,
        step_id="register_dataset",
        name=name,
        uri=uri,
        format="parquet",
        row_count=5,
        feature_columns=["a"],
        categorical_columns=[],
        target_column="y",
        column_statistics={},
        label_statistics=None,
        source_signal_slugs=[],
    )
    db_session.add(dataset)
    db_session.commit()


def test_bulk_delete_datasets_endpoint(db_session, monkeypatch, tmp_path) -> None:
    from model_lounge_app.settings import get_settings

    monkeypatch.setenv("MODEL_LOUNGE_ADMIN_API_KEY", "test-admin-key")
    get_settings.cache_clear()

    file_one = tmp_path / "one.parquet"
    file_one.write_text("one")
    file_two = tmp_path / "two.parquet"
    file_two.write_text("two")
    missing_file = tmp_path / "missing.parquet"

    _seed_dataset(
        db_session,
        dataset_id="dataset-bulk-1",
        experiment_id="exp-bulk-1",
        run_id="run-bulk-1",
        name="bulk_one",
        uri=str(file_one),
    )
    _seed_dataset(
        db_session,
        dataset_id="dataset-bulk-2",
        experiment_id="exp-bulk-1",
        run_id="run-bulk-2",
        name="bulk_two",
        uri=str(file_two),
    )
    _seed_dataset(
        db_session,
        dataset_id="dataset-bulk-3",
        experiment_id="exp-bulk-2",
        run_id="run-bulk-3",
        name="bulk_three",
        uri=str(missing_file),
    )

    app = create_app()

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    headers = {"X-Model-Lounge-Admin-Key": "test-admin-key"}

    unauthorized = client.post(
        "/api/v1/datasets/bulk-delete",
        json={"ids": ["dataset-bulk-1"], "delete_files": False},
    )
    assert unauthorized.status_code == 401

    empty = client.post(
        "/api/v1/datasets/bulk-delete",
        json={"ids": [], "delete_files": False},
        headers=headers,
    )
    assert empty.status_code == 400

    response = client.post(
        "/api/v1/datasets/bulk-delete",
        json={
            "ids": ["dataset-bulk-1", "dataset-bulk-2", "missing-id", "dataset-bulk-3"],
            "delete_files": True,
        },
        headers=headers,
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["deleted_count"] == 3
    assert payload["not_found_ids"] == ["missing-id"]
    assert len(payload["file_delete_errors"]) == 1
    assert payload["file_delete_errors"][0]["id"] == "dataset-bulk-3"
    assert payload["file_delete_errors"][0]["uri"] == str(missing_file)

    assert not file_one.exists()
    assert not file_two.exists()
    assert db_session.query(DatasetArtifact).filter(DatasetArtifact.id.in_(["dataset-bulk-1", "dataset-bulk-2", "dataset-bulk-3"])).count() == 0
