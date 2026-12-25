"""A small OIDC provider for tests and local checks. Synthetic accounts only, never for real sign-in.

    python control/tests/oidc_provider.py     (port 3101; used by the compose service oidc-test)

It checks the PKCE verifier, and accepts a code or a refresh token once.
"""

import base64
import hashlib
import html
import json
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

ACCOUNTS = {"ada": "ada@example.test", "grace": "grace@example.test"}
KID = "test-key"


def new_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


SHARED_KEY = new_key()


class Provider:
    def __init__(self, port: int = 0, host: str = "127.0.0.1", issuer: str = "", public_url: str = ""):
        self.key = SHARED_KEY
        self.codes: dict[str, dict] = {}
        self.refresh_tokens: dict[str, str] = {}
        self.refuse_refresh = False
        # Tests change ID token claims here to make the provider misbehave.
        self.claims: dict = {}
        self.server = ThreadingHTTPServer((host, port), _handler(self))
        base = f"http://127.0.0.1:{self.server.server_port}"
        self.issuer = issuer or base
        self.public_url = public_url or base

    def start(self) -> "Provider":
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        return self

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def id_token(self, account: str, client_id: str, nonce: str) -> str:
        now = int(time.time())
        claims = {"iss": self.issuer, "sub": account, "aud": client_id, "nonce": nonce, "iat": now,
                  "exp": now + 300, "email": ACCOUNTS[account], **self.claims}
        return jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": KID})

    def authorize(self, query: dict, account: str) -> str:
        code = secrets.token_urlsafe(16)
        self.codes[code] = {**query, "account": account}
        return f"{query['redirect_uri']}?{urlencode({'code': code, 'state': query['state']})}"

    def token(self, form: dict) -> tuple[int, dict]:
        if form.get("grant_type") == "refresh_token":
            account = self.refresh_tokens.pop(form.get("refresh_token", ""), None)
            if account is None or self.refuse_refresh:
                return 400, {"error": "invalid_grant"}
            return 200, self._tokens(account)
        login = self.codes.pop(form.get("code", ""), None)
        digest = hashlib.sha256(form.get("code_verifier", "").encode()).digest()
        challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
        if not login or login["code_challenge"] != challenge or login["redirect_uri"] != form.get("redirect_uri"):
            return 400, {"error": "invalid_grant"}
        return 200, {**self._tokens(login["account"]),
                     "id_token": self.id_token(login["account"], form["client_id"], login["nonce"])}

    def _tokens(self, account: str) -> dict:
        refresh = secrets.token_urlsafe(16)
        self.refresh_tokens[refresh] = account
        return {"access_token": secrets.token_urlsafe(16), "token_type": "Bearer", "expires_in": 300,
                "refresh_token": refresh}

    def discovery(self) -> dict:
        return {"issuer": self.issuer, "authorization_endpoint": f"{self.public_url}/authorize",
                "token_endpoint": f"{self.issuer}/token", "jwks_uri": f"{self.issuer}/jwks"}

    def jwks(self) -> dict:
        public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(SHARED_KEY.public_key()))
        return {"keys": [{**public, "kid": KID, "use": "sig", "alg": "RS256"}]}


def _handler(provider: Provider):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            if url.path == "/.well-known/openid-configuration":
                self._json(200, provider.discovery())
            elif url.path == "/jwks":
                self._json(200, provider.jwks())
            elif url.path == "/authorize" and query.get("account") in ACCOUNTS:
                self.send_response(302)
                self.send_header("Location", provider.authorize(query, query["account"]))
                self.end_headers()
            elif url.path == "/authorize":
                links = "".join(
                    f'<p><a href="/authorize?{html.escape(urlencode({**query, "account": name}))}">{mail}</a></p>'
                    for name, mail in ACCOUNTS.items())
                self._send(200, "text/html", f"<title>Test provider</title><h1>Test provider</h1>{links}")
            else:
                self._json(404, {"error": "not_found"})

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
            self._json(*provider.token({k: v[0] for k, v in parse_qs(body).items()}))

        def _json(self, status, body):
            self._send(status, "application/json", json.dumps(body))

        def _send(self, status, kind, text):
            data = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_args):
            pass

    return Handler


if __name__ == "__main__":
    Provider(3101, "0.0.0.0", os.environ["TEST_OIDC_ISSUER"],
             os.environ["TEST_OIDC_PUBLIC_URL"]).server.serve_forever()
