from __future__ import annotations

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from model_lounge_app.app import create_app
from model_lounge_app.database.connection import get_db


def _client(db: MagicMock | None = None) -> TestClient:
    app = create_app()
    session = db or MagicMock()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    return TestClient(app)


def _sample_yaml(name: str = "demo_experiment") -> str:
    return f"""name: {name}
description: Demo experiment
nodes:
  - id: n1
    type: source.dc_feature_export
edges: []
"""


def test_load_preview_new_experiment() -> None:
    client = _client()
    with patch(
        "model_lounge_app.routers.experiments.preview_yaml_content",
        return_value={
            "path": "demo.yaml",
            "experiment_names": ["demo_experiment"],
            "action": "create",
            "errors": [],
        },
    ):
        resp = client.post(
            "/api/v1/experiments/load/preview",
            json={
                "files": [{"path": "demo.yaml", "content": _sample_yaml()}],
                "update": False,
            },
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["files"][0]["action"] == "create"
    assert body["files"][0]["experiment_names"] == ["demo_experiment"]


def test_load_preview_requires_files() -> None:
    client = _client()
    resp = client.post(
        "/api/v1/experiments/load/preview",
        json={"files": [], "update": False},
    )
    assert resp.status_code == 422


def test_load_creates_experiment() -> None:
    db = MagicMock()
    client = _client(db)
    with (
        patch(
            "model_lounge_app.routers.experiments.preview_yaml_content",
            return_value={
                "path": "created.yaml",
                "experiment_names": ["created_via_api"],
                "action": "create",
                "errors": [],
            },
        ),
        patch(
            "model_lounge_app.routers.experiments.load_yaml_content",
            return_value="created",
        ),
    ):
        resp = client.post(
            "/api/v1/experiments/load",
            json={
                "files": [{"path": "created.yaml", "content": _sample_yaml("created_via_api")}],
                "selected_paths": ["created.yaml"],
                "update": False,
            },
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["created"] == 1
    assert body["failed"] == 0
    db.commit.assert_called_once()


def test_load_skips_without_override() -> None:
    client = _client()
    with patch(
        "model_lounge_app.routers.experiments.preview_yaml_content",
        return_value={
            "path": "demo.yaml",
            "experiment_names": ["demo_experiment"],
            "action": "skip",
            "errors": [],
        },
    ):
        resp = client.post(
            "/api/v1/experiments/load",
            json={
                "files": [{"path": "demo.yaml", "content": _sample_yaml()}],
                "selected_paths": ["demo.yaml"],
                "update": False,
            },
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["skipped"] == 1
    assert body["created"] == 0
