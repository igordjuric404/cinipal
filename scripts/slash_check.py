"""Check a real Slack slash command in the configured test workspace."""

import argparse
import json
import os
import sys
import time
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen


def slack(method: str, token: str, **params) -> dict:
    request = Request(f"https://slack.com/api/{method}?{urlencode(params)}",
                      headers={"Authorization": f"Bearer {token}"})
    with urlopen(request, timeout=15) as response:
        result = json.load(response)
    if not result.get("ok"):
        raise RuntimeError(f"{method}: {result.get('error', 'unknown error')}")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("channel_id")
    parser.add_argument("skill_name")
    args = parser.parse_args()
    token = os.environ.get("SLACK_BOT_TOKEN")
    domain = os.environ.get("SLACK_TEAM_DOMAIN", "").strip().removesuffix(".slack.com")
    if not token or not domain:
        print("ENV NOT READY: set SLACK_BOT_TOKEN and SLACK_TEAM_DOMAIN", file=sys.stderr)
        return 2
    try:
        auth = slack("auth.test", token)
        if urlparse(auth.get("url", "")).hostname != f"{domain}.slack.com":
            print("ENV NOT READY: Slack token is not for the configured test workspace", file=sys.stderr)
            return 2
        started = time.time()
        print(f"Now run /{args.skill_name} in Slack channel {args.channel_id}.", flush=True)
        attribution = f"*Skill*: `{args.skill_name}`"
        while time.time() < started + 300:
            result = slack("conversations.history", token, channel=args.channel_id, oldest=started, limit=15)
            for message in result["messages"]:
                blocks = message.get("blocks", [])
                if (message.get("user") == auth["user_id"]
                        and any(block.get("block_id") == "cinipal_answer" for block in blocks)
                        and any(attribution in block.get("text", {}).get("text", "") for block in blocks)):
                    print(f"PASS: Slack answer {message['ts']} attributes /{args.skill_name}.")
                    return 0
            time.sleep(10)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Live Slack check could not run: {exc}", file=sys.stderr)
        return 2
    print("FAIL: no new Slack answer with skill attribution within 300 seconds.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
