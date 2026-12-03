"""Parse and validate experiment YAML definitions."""

from __future__ import annotations

from typing import Any

from model_lounge_app.experiment_groups import normalize_groups
from model_lounge_app.schemas.experiment import EdgeDefinition, ExperimentDefinition, StepDefinition


def validate_experiment_definition(raw: dict[str, Any]) -> list[str]:
    errors: list[str] = []

    if not raw.get("name"):
        errors.append("Missing required field: name")

    nodes = raw.get("nodes", [])
    if not nodes:
        errors.append("Experiment must have at least one node")

    node_ids = set()
    for i, node in enumerate(nodes):
        nid = node.get("id")
        if not nid:
            errors.append(f"Node at index {i} missing 'id'")
        elif nid in node_ids:
            errors.append(f"Duplicate node id: {nid}")
        else:
            node_ids.add(nid)

        if not node.get("type"):
            errors.append(f"Node '{nid or i}' missing 'type'")

    edges = raw.get("edges", [])
    for i, edge in enumerate(edges):
        src = edge.get("from")
        tgt = edge.get("to")
        if not src:
            errors.append(f"Edge at index {i} missing 'from'")
        elif src not in node_ids:
            errors.append(f"Edge {i}: source '{src}' not found in nodes")
        if not tgt:
            errors.append(f"Edge at index {i} missing 'to'")
        elif tgt not in node_ids:
            errors.append(f"Edge {i}: target '{tgt}' not found in nodes")

    if not errors and edges:
        if _has_cycle(node_ids, edges):
            errors.append("Experiment has a cycle -- edges must form a DAG")

    if "groups" in raw:
        groups = raw["groups"]
        if not isinstance(groups, list):
            errors.append("Field 'groups' must be a list of strings")
        else:
            for i, group in enumerate(groups):
                if not isinstance(group, str):
                    errors.append(f"groups[{i}] must be a string")

    return errors


def _has_cycle(node_ids: set[str], edges: list[dict]) -> bool:
    adj: dict[str, list[str]] = {nid: [] for nid in node_ids}
    in_degree: dict[str, int] = dict.fromkeys(node_ids, 0)

    for edge in edges:
        src, tgt = edge["from"], edge["to"]
        adj[src].append(tgt)
        in_degree[tgt] += 1

    queue = [nid for nid, deg in in_degree.items() if deg == 0]
    visited = 0

    while queue:
        node = queue.pop(0)
        visited += 1
        for neighbor in adj[node]:
            in_degree[neighbor] -= 1
            if in_degree[neighbor] == 0:
                queue.append(neighbor)

    return visited != len(node_ids)


def parse_experiment_yaml(raw: dict[str, Any]) -> ExperimentDefinition:
    nodes = [
        StepDefinition(
            id=n["id"],
            type=n["type"],
            params=n.get("params", {}),
            materialize=n.get("materialize", False),
            max_retries=n.get("max_retries", 0),
            retry_delay_seconds=n.get("retry_delay_seconds", 5.0),
            training_env=n.get("training_env"),
            load_env=n.get("load_env"),
        )
        for n in raw.get("nodes", [])
    ]

    edges = [
        EdgeDefinition(
            **{
                "from": e["from"],
                "to": e["to"],
                "output_key": e.get("output_key"),
                "input_key": e.get("input_key"),
            }
        )
        for e in raw.get("edges", [])
    ]

    context_schema_raw = raw.get("context_schema", {})

    return ExperimentDefinition(
        name=raw["name"],
        description=raw.get("description"),
        default_training_env=raw.get("default_training_env"),
        default_load_env=raw.get("default_load_env"),
        groups=normalize_groups(raw["groups"]) if "groups" in raw else None,
        context_schema=context_schema_raw,
        nodes=nodes,
        edges=edges,
    )
