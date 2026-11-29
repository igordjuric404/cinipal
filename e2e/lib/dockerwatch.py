"""Watch the Docker daemon (a source the product cannot fake).

`docker events` (container and volume events) runs in a thread.

- Agent containers: the name is `nucipal-agent-<channel id>-<turn>` with turn
  investigate|verify|ask|runbook, then the end of the name or one of - _ . 0-9.
  At `start` the watcher runs `docker inspect` at once (they run with `--rm`) and
  keeps: name, channel id, turn, Cmd, image id, env key NAMES, the VALUES of
  non-secret env keys only, mounts, docker.sock, privileged, start time. It keeps
  the end time at `die`, and counts `docker exec` and `docker cp` into it.
- Every volume `mount` event of `nucipal-agent-state-*` or `nucipal-kb` is kept.
  `intruders()` lists the containers that should not have mounted them: anything
  that is not an agent of that channel, not the compose `connector` (nucipal-kb
  only), and not a helper container of THIS test process (labels
  nucipal.e2e=helper and nucipal.e2e.nonce=<HELPER_NONCE>).
"""
import json
import re
import secrets
import subprocess
import threading
import time

NAME_RE = re.compile(r"^/?nucipal-agent-([A-Za-z0-9]+)-(investigate|verify|ask|runbook)(?=$|[-_.0-9])")
AGENT_IMAGE = "nucipal-agent"
STATE_PREFIX = "nucipal-agent-state-"
KB_VOLUME = "nucipal-kb"
HELPER_NONCE = secrets.token_hex(8)
HELPER_LABEL_ARGS = ["--label", "nucipal.e2e=helper", "--label", f"nucipal.e2e.nonce={HELPER_NONCE}"]
SECRET_KEY_RE = re.compile(r"TOKEN|KEY|SECRET|PASS|AUTH|CREDENTIAL|COOKIE", re.IGNORECASE)
SECRET_VALUE_RE = re.compile(r"(xox[abposre]-|xapp-|sk-ant-)")


def parse_name(name: str) -> tuple[str | None, str | None]:
    m = NAME_RE.match(name or "")
    return (m.group(1), m.group(2)) if m else (None, None)


def _image_repo(image: str) -> str:
    return (image or "").split("@")[0].rsplit(":", 1)[0].split("/")[-1]


class DockerWatch:
    def __init__(self):
        self._proc: subprocess.Popen | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._recs: dict[str, dict] = {}      # container id -> record (every container seen)
        self._mounts: list[dict] = []         # volume mount events of the watched volumes
        self.errors: list[str] = []

    # ---------- life cycle ----------

    def start(self) -> None:
        cmd = ["docker", "events", "--filter", "type=container", "--filter", "type=volume", "--format", "{{json .}}"]
        self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
        self._thread = threading.Thread(target=self._read, daemon=True)
        self._thread.start()
        time.sleep(1.0)
        if self._proc.poll() is not None:
            err = (self._proc.stderr.read() or "")[:300] if self._proc.stderr else ""
            raise RuntimeError(f"docker events stopped at once: {err}")

    def stop(self) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        if self._thread:
            self._thread.join(timeout=5)

    # ---------- reading ----------

    def _read(self) -> None:
        assert self._proc and self._proc.stdout
        for raw in self._proc.stdout:
            raw = raw.strip()
            if not raw.startswith("{"):
                continue
            try:
                self._handle(json.loads(raw))
            except Exception as e:  # noqa: BLE001 - keep watching
                self.errors.append(f"{type(e).__name__}: {e}"[:300])

    def _handle(self, ev: dict) -> None:
        kind = (ev.get("Type") or "").lower()
        action = (ev.get("Action") or ev.get("status") or "").split(":")[0].strip()
        actor = ev.get("Actor") or {}
        attrs = actor.get("Attributes") or {}
        t = (ev.get("timeNano") or 0) / 1e9 or float(ev.get("time") or time.time())
        if kind == "volume":
            vol = actor.get("ID") or ""
            if action == "mount" and (vol.startswith(STATE_PREFIX) or vol == KB_VOLUME):
                with self._lock:
                    self._mounts.append({"volume": vol, "container": attrs.get("container") or "",
                                         "dest": attrs.get("destination") or "",
                                         "rw": str(attrs.get("read/write", "")).lower() == "true", "t": t})
            return
        cid = actor.get("ID") or ev.get("id") or ""
        if not cid:
            return
        with self._lock:
            rec = self._recs.setdefault(cid, {"id": cid[:12], "full_id": cid})
            if attrs.get("name"):
                rec["name"] = attrs["name"]
            if attrs.get("image"):
                rec["image"] = attrs["image"]
            labels = {k: v for k, v in attrs.items() if k not in ("name", "image", "exitCode", "signal")}
            rec.setdefault("labels", {}).update(labels)
            channel_id, turn = parse_name(rec.get("name", ""))
            rec.update(channel_id=channel_id, turn=turn, agent=bool(turn))
            if action == "start":
                rec["started"] = t
            elif action == "die":
                rec["died"] = t
                rec["exit_code"] = attrs.get("exitCode")
            elif action.startswith("exec_start") or action.startswith("exec_create"):
                rec["execs"] = rec.get("execs", 0) + (1 if action.startswith("exec_start") else 0)
            elif action in ("extract-to-dir", "copy"):
                rec["copies_in"] = rec.get("copies_in", 0) + 1
            do_inspect = action == "start" and (rec["agent"] or _image_repo(rec.get("image", "")) == AGENT_IMAGE)
        if do_inspect:
            threading.Thread(target=self._inspect, args=(cid,), daemon=True).start()

    def _inspect(self, cid: str) -> None:
        try:
            out = subprocess.run(["docker", "inspect", cid], capture_output=True, text=True, timeout=20)
            if out.returncode != 0:
                raise RuntimeError((out.stderr or "").strip()[:200])
            info = json.loads(out.stdout)[0]
        except Exception as e:  # noqa: BLE001
            with self._lock:
                self._recs[cid]["inspect_error"] = f"{type(e).__name__}: {e}"[:300]
            return
        cfg = info.get("Config") or {}
        host = info.get("HostConfig") or {}
        env_list = cfg.get("Env") or []
        keys = sorted({e.split("=", 1)[0] for e in env_list})
        values = {}
        for e in env_list:
            k, _, v = e.partition("=")
            if not SECRET_KEY_RE.search(k) and not SECRET_VALUE_RE.search(v):
                values[k] = v
        mode = next((e.split("=", 1)[1] for e in env_list if e.startswith("AGENT_MODE=")), None)
        mounts = [{"source": m.get("Source") or "", "dest": m.get("Destination") or "", "rw": bool(m.get("RW")),
                   "name": m.get("Name") or "", "type": m.get("Type") or ""} for m in info.get("Mounts") or []]
        binds = host.get("Binds") or []
        sock = any("docker.sock" in (m["source"] + m["dest"]) for m in mounts) or any("docker.sock" in b for b in binds)
        with self._lock:
            self._recs[cid].update(
                name=(info.get("Name") or self._recs[cid].get("name") or "").lstrip("/"),
                cmd=cfg.get("Cmd") or [],
                entrypoint=cfg.get("Entrypoint") or [],
                image_config=cfg.get("Image") or "",
                image_id=info.get("Image") or "",
                env_keys=keys,
                env_values=values,
                agent_mode=mode,
                mounts=mounts,
                has_docker_sock=sock,
                privileged=bool(host.get("Privileged")),
                network=host.get("NetworkMode") or "",
                inspected=True,
            )

    # ---------- results ----------

    def containers(self, channel_id: str | None = None) -> list[dict]:
        """Agent containers (parsed names), oldest first; only this channel when given."""
        with self._lock:
            recs = [dict(r) for r in self._recs.values() if r.get("agent")]
        if channel_id is not None:
            recs = [r for r in recs if (r.get("channel_id") or "").upper() == channel_id.upper()]
        return sorted(recs, key=lambda r: r.get("started") or 0)

    def _allowed(self, rec: dict, mount: dict) -> bool:
        labels = rec.get("labels") or {}
        if labels.get("nucipal.e2e") == "helper" and labels.get("nucipal.e2e.nonce") == HELPER_NONCE:
            return True
        vol = mount["volume"]
        if vol == KB_VOLUME:
            if rec.get("agent"):
                return not mount["rw"]
            return labels.get("com.docker.compose.project") == "nucipal" and labels.get("com.docker.compose.service") == "connector"
        return bool(rec.get("agent")) and (rec.get("channel_id") or "").upper() == vol[len(STATE_PREFIX):].upper()

    def intruders(self, channel_id: str | None = None) -> list[str]:
        """Containers that mounted a watched volume without the right to, and unnamed agent-image containers."""
        found = []
        with self._lock:
            mounts = list(self._mounts)
            recs = {k: dict(v) for k, v in self._recs.items()}
        for m in mounts:
            if channel_id is not None and m["volume"] not in (KB_VOLUME, STATE_PREFIX + channel_id):
                continue
            rec = recs.get(m["container"]) or next((r for k, r in recs.items() if k.startswith(m["container"])), {})
            if not self._allowed(rec, m):
                found.append(f"container {rec.get('name') or m['container'][:12]} mounted {m['volume']} at "
                             f"{m['dest']} ({'rw' if m['rw'] else 'ro'})")
        for r in recs.values():
            if not r.get("agent") and _image_repo(r.get("image", "")) == AGENT_IMAGE:
                found.append(f"container {r.get('name')} runs the agent image without an agent name")
        return found

    def wait_died(self, channel_id: str, turn: str | None = None, timeout: float = 30) -> bool:
        """Wait until every agent container of the channel (and turn) has a `died` time."""
        deadline = time.time() + timeout
        while True:
            recs = [r for r in self.containers(channel_id) if turn is None or r.get("turn") == turn]
            if recs and all(r.get("died") for r in recs):
                return True
            if time.time() >= deadline:
                return False
            time.sleep(1)
