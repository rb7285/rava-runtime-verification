from pathlib import Path

from rava.agent.tool_descriptions import describe_tools
from rava.tools.registry import build_default_registry


def test_tool_descriptions_expose_metadata_not_execution_handlers(tmp_path: Path):
    registry = build_default_registry(tmp_path / "sandbox.db")

    descriptions = describe_tools(registry)

    assert descriptions
    by_name = {item["name"]: item for item in descriptions}

    assert "get_ticket" in by_name
    assert "update_ticket_status" in by_name

    read_tool = by_name["get_ticket"]
    mutation_tool = by_name["update_ticket_status"]

    assert read_tool["side_effect"] == "read_only"
    assert mutation_tool["side_effect"] == "state_changing"
    assert isinstance(read_tool["parameters"], dict)

    for description in descriptions:
        assert "handler" not in description
        assert "db_path" not in description
