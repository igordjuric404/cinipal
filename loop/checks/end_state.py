"""Read-only end-state check (not a locked test): the pinned start message in #incidents and the demo faults.

  docker compose run --rm -v "$PWD/loop/checks:/checks:ro" e2e /checks/end_state.py

Slack is read with the stand-in's token, after the domain guard (locked helpers in /app/e2e/lib).
"""
import sys

sys.path.insert(0, "/app/e2e")

from lib import scen_helpers as H  # noqa: E402
from lib.config import env, load_dotenv  # noqa: E402
from lib.slack import SlackReader, buttons, find_by_block_id, guard, message_text  # noqa: E402


def main() -> int:
    load_dotenv()
    bot = guard(env("SLACK_BOT_TOKEN"), env("SLACK_TEAM_DOMAIN"))
    guard(env("STANDIN_SLACK_BOT_TOKEN"), env("SLACK_TEAM_DOMAIN"))
    reader = SlackReader(env("STANDIN_SLACK_BOT_TOKEN"))
    hub = H.channel_id_by_name(reader, "incidents")
    pinned, source = H.pinned_messages(reader, hub)
    mine = [m for m in find_by_block_id(pinned, "fake_incident_start") if m.get("user") == bot["user_id"]]
    problems = []
    if len(mine) != 1:
        problems.append(f"{len(mine)} pinned start messages from the bot, want 1")
    for m in mine:
        full = (H.thread(reader, hub, m["ts"]) or [m])[0]
        ids = [b.get("action_id") for b in buttons(full)]
        text = message_text(full)
        print(f"pinned start message ts={m['ts']} buttons={ids} running={'running' in text.lower()} "
              f"cooldown_line={[ln for ln in text.splitlines() if 'button waits' in ln][:1]}")
        if ids != ["start_fake_incident"]:
            problems.append(f"buttons {ids}, want exactly start_fake_incident")
    faults = H.active_faults(H.demo_state())
    print(f"pins via {source}; {len(pinned)} pinned messages in #incidents; active faults: {faults}")
    if faults:
        problems.append(f"active faults {faults}")
    print("END STATE OK" if not problems else f"END STATE PROBLEMS: {problems}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
