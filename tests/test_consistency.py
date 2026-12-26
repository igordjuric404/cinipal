"""The same incident kinds and fixes are written down in several places. These tests fail
when one of them drifts, so adding a kind or a fix cannot silently miss a file.

  demo/app/faults.py            KINDS, FIXES, HEALS       (what the demo can break and heal)
  connector/app/messages.py     FIX_ACTIONS               (what an Approve click may call)
  agent/schema-investigate.json fix.action + components   (what the model may answer)
  agent/prompt-investigate.md   the action list           (what the model is told)
  e2e/lib/scenarios.py          the test oracle           (what the e2e tests expect)
"""
import ast
import json
import re

import faults
from app import kb
from app import messages as M
from app import metering
from app.store import CANDIDATE_COMPONENTS, HYPOTHESIS_STATUSES
from conftest import ROOT, load_oracle
from tools.registry import (
    AGENT_READ_TOOLS,
    DEFAULT_ORG_ID,
    InMemoryToolRegistry,
    ToolKind,
    ToolPermission,
    seed_builtin_tools,
    seed_demo_tools,
)

ORACLE = load_oracle()
SCHEMA = json.loads((ROOT / "agent" / "schema-investigate.json").read_text())
PROMPT = (ROOT / "agent" / "prompt-investigate.md").read_text()
# Actions the model may pick that on purpose never get Approve buttons (a person decides).
NO_BUTTON_ACTIONS = {"none", "restart_service"}


def schema_enum(*path):
    node = SCHEMA
    for key in path:
        node = node[key]
    return node["enum"]


def test_connector_fix_table_matches_demo_fix_endpoints():
    assert {spec["path"] for spec in M.FIX_ACTIONS.values()} == set(faults.FIXES)
    for action, spec in M.FIX_ACTIONS.items():
        assert spec["path"] == action.replace("_", "-")
        assert spec["param"] == faults.FIXES[spec["path"]], action


def test_registered_fix_action_names_equal_fix_actions_keys():
    registry = InMemoryToolRegistry()
    rows = seed_demo_tools(registry)
    assert {row.name for row in rows} == set(M.FIX_ACTIONS)
    for row in rows:
        assert row.kind is ToolKind.WRITE
        assert row.permission is ToolPermission.NEEDS_APPROVAL


def test_registry_write_set_equals_fix_actions_keys():
    registry = InMemoryToolRegistry()
    seed_builtin_tools(registry)
    writes = registry.list_tools(DEFAULT_ORG_ID, kind=ToolKind.WRITE)
    assert sorted(row.name for row in writes) == sorted(M.FIX_ACTIONS)


def test_every_fix_action_is_a_write_tool_that_needs_approval():
    registry = InMemoryToolRegistry()
    seed_builtin_tools(registry)
    tools = {row.name: row for row in registry.list_tools(DEFAULT_ORG_ID)}
    for action in M.FIX_ACTIONS:
        assert tools[action].kind is ToolKind.WRITE, action
        assert tools[action].permission is ToolPermission.NEEDS_APPROVAL, action


def test_registry_read_tools_equal_the_agent_allowlist():
    script = (ROOT / "agent" / "bin" / "cinipal-agent").read_text()
    lines = re.findall(r"--allowedTools (.+)", script)
    assert len(lines) == 1
    assert set(re.findall(r'"([^"]+)"', lines[0])) == {tool.allow_rule for tool in AGENT_READ_TOOLS}


def test_param_rule_is_the_same_in_connector_and_demo():
    assert M.PARAM_RE.pattern == faults.PARAM_RE.pattern


def test_schema_actions_match_fix_table():
    actions = set(schema_enum("properties", "fix", "properties", "action"))
    assert actions - NO_BUTTON_ACTIONS == set(M.FIX_ACTIONS)


def test_prompt_lists_every_schema_action():
    for action in schema_enum("properties", "fix", "properties", "action"):
        assert f"`{action}`" in PROMPT, action


def test_schema_component_lists_are_identical():
    a = schema_enum("properties", "root_cause", "properties", "component")
    b = schema_enum("properties", "root_cause", "properties", "trigger_component")
    c = schema_enum("properties", "ruled_out", "items", "properties", "component")
    d = schema_enum("properties", "hypotheses", "items", "properties", "component")
    e = schema_enum("properties", "symptoms", "items", "properties", "component")
    f = schema_enum("properties", "causal_chain", "items", "properties", "from_component")
    g = schema_enum("properties", "causal_chain", "items", "properties", "to_component")
    assert a == b == c == d == e == f == g
    assert tuple(a) == CANDIDATE_COMPONENTS
    assert tuple(schema_enum("properties", "hypotheses", "items", "properties", "status")) == HYPOTHESIS_STATUSES


def test_oracle_matches_demo_kinds_and_fixes():
    assert set(ORACLE.KINDS) == set(faults.KINDS)
    for kind, k in ORACLE.KINDS.items():
        assert k.param == faults.KINDS[kind], kind
    assert ORACLE.ACTIONS == {a: s["path"] for a, s in M.FIX_ACTIONS.items()}
    assert ORACLE.ACTION_PARAM == {a: s["param"] for a, s in M.FIX_ACTIONS.items()}
    assert set(faults.HEALS.values()) == {k.kind for k in ORACLE.KINDS.values() if k.fix_action}


def test_oracle_components_are_allowed_by_the_schema():
    allowed = set(schema_enum("properties", "root_cause", "properties", "component"))
    assert set(ORACLE.COMPONENTS) <= allowed


def test_no_kind_id_in_connector_or_agent_prompts():
    """The rule from e2e/lib/scenarios.py: the connector and the prompts must not know the
    incident kinds, or the agent could be steered to the expected answer."""
    kind_ids = set(ORACLE.KINDS) | set(faults.ALIASES)
    files = [p for p in (ROOT / "connector").rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    files += sorted((ROOT / "agent").glob("prompt-*.md"))
    hits = [f"{p.relative_to(ROOT)}: {kind}" for p in files
            for kind in kind_ids if kind in p.read_text(errors="replace")]
    assert hits == []


def test_metering_covers_every_agent_prompt_turn_and_all_billable_actions():
    prompt_turns = {
        p.stem.removeprefix("prompt-")
        for p in sorted((ROOT / "agent").glob("prompt-*.md"))
    }
    assert prompt_turns
    assert prompt_turns <= set(metering.TURN_TO_BILLABLE_ACTION)
    assert set(metering.TURN_TO_BILLABLE_ACTION.values()) == set(metering.BILLABLE_ACTIONS)
    assert set(metering.BILLABLE_ACTIONS) == {"chat", "task", "investigation", "incident", "triage"}


def test_knowledge_proposal_schemas_match_store_constants():
    from app.store import CHAT_PROPOSAL_KINDS

    ask_schema = json.loads((ROOT / "agent/schema-ask.json").read_text())
    proposal_kinds = ask_schema["properties"]["proposal"]["properties"]["kind"]["enum"]
    assert tuple(proposal_kinds) == CHAT_PROPOSAL_KINDS

    inv_schema = json.loads((ROOT / "agent/schema-investigate.json").read_text())
    mem_props = inv_schema["properties"]["memory_candidates"]["items"]["properties"]
    assert {"title", "body", "evidence_refs"} <= set(mem_props)


def test_postmortem_schema_enums_match_the_renderer():
    from app import postmortem

    props = json.loads((ROOT / "agent/schema-postmortem.json").read_text())["properties"]
    analysis = props["initial_analysis"]["properties"]
    assert tuple(analysis["verdict"]["enum"]) == postmortem.VERDICTS
    assert tuple(analysis["claims"]["items"]["properties"]["verdict"]["enum"]) == postmortem.VERDICTS
    kinds = props["suggested_alerts_tests"]["items"]["properties"]["kind"]["enum"]
    assert tuple(kinds) == postmortem.SUGGESTION_KINDS


def test_flow_runs_fixes_through_the_action_executor_only():
    tree = ast.parse((ROOT / "connector" / "app" / "flow.py").read_text())
    functions = {n.name: ast.unparse(n) for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    assert "executor.execute(" in functions["_send_fix_under_lease"]
    source = "\n".join(functions[name] for name in ("execute", "run_execute_fix_step", "_send_fix", "_send_fix_under_lease"))
    assert "urllib" not in source and "self.outbound" not in source and "/admin/fix" not in source
def test_kb_alert_front_matter_names_only_grafana_rules():
    titles = set()
    for path in sorted((ROOT / "demo" / "grafana" / "alerting").glob("*.yaml")):
        for line in path.read_text().splitlines():
            stripped = line.strip()
            if stripped.startswith("title: "):
                titles.add(stripped.removeprefix("title: ").strip())
    assert {"StalePrices", "OrdersSyncErrors", "OrderQueueBacklog", "PaymentWebhookFailures"} == titles
    used = set()
    for path in sorted((ROOT / "kb" / "runbooks").glob("*.md")):
        used.update(kb.front_matter_alerts(path.read_text()))
    assert used
    assert used <= titles
