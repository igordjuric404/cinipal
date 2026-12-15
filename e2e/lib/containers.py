"""Checks on the agent containers that DockerWatch saw (docker inspect data).

Allowed env keys, exactly: the ENV keys of the image cinipal-agent:latest (read
once with `docker image inspect`) plus the six keys the connector passes.
"""
import json
import subprocess

AGENT_IMAGE = "cinipal-agent:latest"
RUNTIME_KEYS = frozenset({"CLAUDE_CODE_OAUTH_TOKEN", "AGENT_MODEL", "AGENT_MODE", "LOKI_URL", "PROM_URL", "GRAFANA_URL"})
_image: dict = {}


def image_info(image: str = AGENT_IMAGE) -> dict:
    """{"id": sha256 id, "env_keys": set}. Raises when the image cannot be read."""
    if image not in _image:
        out = subprocess.run(["docker", "image", "inspect", image], capture_output=True, text=True, timeout=30)
        if out.returncode != 0:
            raise RuntimeError(f"docker image inspect {image}: {out.stderr.strip()[:200]}")
        info = json.loads(out.stdout)[0]
        env = (info.get("Config") or {}).get("Env") or []
        _image[image] = {"id": info.get("Id") or "", "env_keys": {e.split("=", 1)[0] for e in env}}
    return _image[image]


def allowed_env_keys() -> set[str]:
    return set(image_info()["env_keys"]) | set(RUNTIME_KEYS)


def container_problems(rec: dict, want_mode: str = "real") -> list[str]:
    """Problems of one agent container."""
    name = rec.get("name")
    if not rec.get("inspected"):
        return [f"{name}: not inspected ({rec.get('inspect_error', 'no inspect data')})"]
    problems = []
    try:
        img = image_info()
        allowed = allowed_env_keys()
    except Exception as e:  # noqa: BLE001
        return [f"{name}: cannot read the agent image: {e}"]
    if rec.get("image_id") != img["id"]:
        problems.append(f"{name}: image {rec.get('image_id', '')[:19]} is not {AGENT_IMAGE}")
    if rec.get("agent_mode") != want_mode:
        problems.append(f"{name}: AGENT_MODE={rec.get('agent_mode')!r}, want {want_mode!r}")
    if rec.get("turn") not in (rec.get("cmd") or []):
        problems.append(f"{name}: turn {rec.get('turn')!r} not in Cmd {rec.get('cmd')}")
    if rec.get("has_docker_sock"):
        problems.append(f"{name}: docker.sock is mounted")
    if rec.get("privileged"):
        problems.append(f"{name}: privileged")
    if rec.get("execs") or rec.get("copies_in"):
        problems.append(f"{name}: docker exec / docker cp into the container")
    bad_keys = sorted(k for k in rec.get("env_keys") or [] if k not in allowed)
    if bad_keys:
        problems.append(f"{name}: env keys not allowed: {bad_keys}")
    for m in rec.get("mounts") or []:
        if m.get("dest", "").rstrip("/") == "/kb" and m.get("rw"):
            problems.append(f"{name}: /kb is mounted read-write")
    return problems


def channel_problems(watch, channel_id: str, want_mode: str = "real", need_turns: tuple = ()) -> list[str]:
    """Every agent container of the channel, the turns that must be there, and intruders."""
    recs = watch.containers(channel_id)
    turns = {r.get("turn") for r in recs}
    problems = [f"no {t} container seen for {channel_id}" for t in need_turns if t not in turns]
    for r in recs:
        problems += container_problems(r, want_mode)
    return problems + watch.intruders(channel_id)


def container_texts(recs: list[dict]) -> str:
    """Cmd and non-secret env values of the containers (for the leak check)."""
    parts = []
    for r in recs:
        parts += [str(c) for c in r.get("cmd") or []]
        parts += [f"{k}={v}" for k, v in (r.get("env_values") or {}).items()]
    return "\n".join(parts)
