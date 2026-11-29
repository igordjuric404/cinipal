"""Post as the stand-in bot (STANDIN_SLACK_BOT_TOKEN), a different app than Nucipal.

The domain guard (lib/slack.guard) runs before any other Slack call.
"""
import time

from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

from .config import env
from .slack import guard

MIN_POST_GAP_SECONDS = 1.0


class SlackPoster:
    def __init__(self, token: str, team_domain: str | None = None):
        self.auth = guard(token, team_domain or env("SLACK_TEAM_DOMAIN"))
        self.user_id = self.auth.get("user_id")
        self.client = WebClient(token=token, timeout=20)
        self._last = 0.0
        self.posted: list[dict] = []

    def post(self, channel: str, text: str, thread_ts: str | None = None) -> str:
        """Post a message (or a thread reply). Returns its ts."""
        for _ in range(4):
            wait = self._last + MIN_POST_GAP_SECONDS - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                kwargs = {"channel": channel, "text": text}
                if thread_ts:
                    kwargs["thread_ts"] = thread_ts
                resp = self.client.chat_postMessage(**kwargs)
            except SlackApiError as e:
                if e.response.get("error") == "ratelimited" or e.response.status_code == 429:
                    time.sleep(int((e.response.headers or {}).get("Retry-After", "3")))
                    continue
                raise
            ts = resp["ts"]
            self.posted.append({"channel": channel, "ts": ts, "thread_ts": thread_ts, "text": text, "t": time.time()})
            return ts
        raise RuntimeError("chat.postMessage: still ratelimited after 3 tries")
