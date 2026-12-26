"""connector/app/judge.py rules (pure functions) and connector/app/agent.py's docker command."""
from app import agent, judge

SETTINGS = {"cooldown_s": 180, "hang_s": 600, "daily_cap": 2}
NOW = 1_800_000_000.0


def test_decide_busy_when_an_incident_runs():
    assert judge.decide({"running": {"id": "r1"}}, NOW, SETTINGS) == ("busy", 0)


def test_decide_daily_cap():
    state = {"day": judge.utc_day(NOW), "started_today": 2}
    assert judge.decide(state, NOW, SETTINGS)[0] == "daily"


def test_decide_cap_resets_next_day():
    state = {"day": "2000-01-01", "started_today": 99}
    assert judge.decide(state, NOW, SETTINGS) == ("ok", 0)


def test_decide_cooldown_counts_down():
    verdict, left = judge.decide({"last_ended_at": NOW - 60}, NOW, SETTINGS)
    assert verdict == "cooldown" and left == 120
    assert judge.decide({"last_ended_at": NOW - 181}, NOW, SETTINGS) == ("ok", 0)


def test_settings_from_env_defaults_and_bad_values():
    assert judge.settings_from_env({}) == judge.DEFAULTS
    out = judge.settings_from_env({"JUDGE_COOLDOWN_S": "abc", "JUDGE_DAILY_CAP": "-5", "JUDGE_HANG_S": "30"})
    assert out == {"cooldown_s": judge.DEFAULTS["cooldown_s"], "daily_cap": 0, "hang_s": 30}


def test_state_problem():
    assert judge.state_problem(judge.empty_state()) is None
    assert judge.state_problem([]) == "not a JSON object"
    assert judge.state_problem({"started_today": -1}) is not None
    assert judge.state_problem({"running": {"id": "r", "started_at": "soon"}}) is not None


def test_container_name():
    assert agent.container_name("C123", "verify", 2) == "cinipal-agent-C123-verify-2"


def test_docker_command_passes_only_allowed_env_and_kb_read_only():
    cmd = agent.docker_command("C123", "investigate", "n")
    env_names = [cmd[i + 1] for i, part in enumerate(cmd) if part == "-e"]
    assert set(env_names) == {
        "CLAUDE_CODE_OAUTH_TOKEN", "CURSOR_API_KEY", "AGENT_BACKEND", "AGENT_MODEL", "AGENT_MODE",
        "CINIPAL_TOOLS_URL", "CINIPAL_TOOLS_TOKEN",
        "CALL_TIMEOUT_TOOL_S", "CALL_RETRIES_TOOL",
    }
    assert not any("SLACK" in name for name in env_names)
    assert "--read-only" in cmd
    assert f"{agent.KB_VOLUME}:/kb:ro" in cmd
    assert "cinipal-agent-state-C123:/state" in cmd
    assert cmd[-1] == "investigate"
