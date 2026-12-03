from model_lounge_app.engine.parser import parse_experiment_yaml, validate_experiment_definition


def test_validate_minimal_experiment() -> None:
    raw = {
        "name": "test_exp",
        "nodes": [{"id": "a", "type": "source.dc_signal_list"}],
        "edges": [],
    }
    assert validate_experiment_definition(raw) == []
    definition = parse_experiment_yaml(raw)
    assert definition.name == "test_exp"
    assert definition.nodes[0].type == "source.dc_signal_list"


def test_validate_cycle_detected() -> None:
    raw = {
        "name": "cycle",
        "nodes": [
            {"id": "a", "type": "source.dc_signal_list"},
            {"id": "b", "type": "transform.tabular_dataset"},
        ],
        "edges": [
            {"from": "a", "to": "b"},
            {"from": "b", "to": "a"},
        ],
    }
    errors = validate_experiment_definition(raw)
    assert any("cycle" in e.lower() for e in errors)
