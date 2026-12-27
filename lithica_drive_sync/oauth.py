# Copyright (c) 2026 Jordan Zavaleta
# This file is part of lithica-cloud-sync.
# lithica-cloud-sync is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

import base64
import hashlib
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from socketserver import TCPServer
from threading import Event
from time import monotonic
from http.server import BaseHTTPRequestHandler
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .config import DRIVE_FILE_SCOPE, OAuthConfig

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
EXCHANGE_ENDPOINT = "https://oauth2.googleapis.com/token"


class OAuthError(RuntimeError):
    pass


@dataclass
class TokenSet:
    access_token: str
    expires_at: datetime
    refresh_token: str | None = None

    def needs_refresh(self) -> bool:
        return self.expires_at <= datetime.now(timezone.utc) + timedelta(seconds=60)


def create_pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    verifier = verifier[:128]
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def parse_callback(path: str, expected_state: str) -> str:
    params = urllib.parse.parse_qs(urllib.parse.urlparse(path).query)
    if params.get("state", [""])[0] != expected_state:
        raise OAuthError("OAuth state validation failed")
    if "error" in params:
        raise OAuthError(params["error"][0])
    code = params.get("code", [""])[0]
    if not code:
        raise OAuthError("Authorization code is missing")
    return code


def build_authorization_url(
    config: OAuthConfig, redirect_uri: str, state: str, challenge: str
) -> str:
    query = urllib.parse.urlencode(
        {
            "client_id": config.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": DRIVE_FILE_SCOPE,
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "access_type": "offline",
            "prompt": "select_account consent",
        }
    )
    return f"{AUTH_URL}?{query}"


def exchange_code(
    config: OAuthConfig, code: str, verifier: str, redirect_uri: str, opener=None
) -> TokenSet:
    values = {
        "client_id": config.client_id,
        "code": code,
        "code_verifier": verifier,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }
    if config.client_secret:
        values["client_secret"] = config.client_secret
    return _token_request(
        values,
        opener,
    )


def refresh_access_token(
    config: OAuthConfig, refresh_token: str, opener=None
) -> TokenSet:
    values = {
        "client_id": config.client_id,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }
    if config.client_secret:
        values["client_secret"] = config.client_secret
    token = _token_request(
        values,
        opener,
    )
    token.refresh_token = refresh_token
    return token


class LoginSession:
    """One browser authorization, with a loopback listener ready before navigation."""

    def __init__(
        self, config: OAuthConfig, timeout: int = 180,
        done_text: str = "Authorization completed. You may return to QGIS.",
        failed_text: str = "Authorization failed. You may return to QGIS.",
    ):
        self.done_text = done_text
        self.failed_text = failed_text
        self.verifier, challenge = create_pkce_pair()
        self.state = secrets.token_urlsafe(32)
        self.cancelled = Event()
        self.received = Event()
        self.deadline = monotonic() + timeout
        self.code = None
        self.error = None
        self.server = TCPServer(("127.0.0.1", 0), self._handle_request)
        self.server.timeout = 0.25
        self.redirect_uri = f"http://127.0.0.1:{self.server.server_address[1]}/callback"
        self.url = build_authorization_url(config, self.redirect_uri, self.state, challenge)

    def _handle_request(self, request, address, server):
        session = self

        class CallbackHandler(BaseHTTPRequestHandler):
            timeout = 2

            def do_GET(self):
                parsed = urllib.parse.urlsplit(self.path)
                params = urllib.parse.parse_qs(parsed.query)
                if parsed.path != "/callback" or params.get("state") != [session.state]:
                    self.send_error(400)
                    return
                try:
                    session.code = parse_callback(self.path, session.state)
                    body = session.done_text.encode("utf-8")
                    self.send_response(200)
                except OAuthError as error:
                    session.error = error
                    body = session.failed_text.encode("utf-8")
                    self.send_response(400)
                session.received.set()
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format, *args):
                return

        CallbackHandler(request, address, server)

    def authorize(self, config: OAuthConfig) -> TokenSet:
        with self.server:
            while not self.received.is_set():
                if self.cancelled.is_set():
                    raise OAuthError("Authorization cancelled")
                if monotonic() >= self.deadline:
                    raise OAuthError("Authorization timed out")
                self.server.handle_request()
        if self.error:
            raise self.error
        if self.cancelled.is_set():
            raise OAuthError("Authorization cancelled")
        return exchange_code(config, self.code, self.verifier, self.redirect_uri)


def authorize_interactive(
    config: OAuthConfig, timeout: int = 180, browser_open=webbrowser.open
) -> TokenSet:
    login = LoginSession(config, timeout)
    with login.server:
        if not browser_open(login.url):
            raise OAuthError("The system browser could not be opened")
        return login.authorize(config)


def _token_request(values: dict[str, str], opener=None) -> TokenSet:
    request = urllib.request.Request(
        EXCHANGE_ENDPOINT,
        data=urllib.parse.urlencode(values).encode("ascii"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    open_url = opener or urllib.request.urlopen
    try:
        with open_url(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError, urllib.error.HTTPError) as error:
        raise OAuthError(f"Token request failed: {error}") from error
    access_token = str(payload.get("access_token", ""))
    if not access_token:
        raise OAuthError("Token response has no access token")
    expires_in = int(payload.get("expires_in", 3600))
    return TokenSet(
        access_token=access_token,
        refresh_token=payload.get("refresh_token"),
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=expires_in),
    )
