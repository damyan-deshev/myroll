"""Myroll's own Codex OAuth grant. Never reads Hermes or Codex CLI credentials."""
from __future__ import annotations

import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import secrets
import stat
import tempfile
import threading
import time
from typing import Any

import httpx

from backend.app.settings import Settings
from .llm_transport import CODEX_BASE_URL, DEFAULT_MODEL_ID, TransportError, send_responses, upstream_error

ISSUER = "https://auth.openai.com"
CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann"
TOKEN_URL = f"{ISSUER}/oauth/token"
DEVICE_TTL = 15 * 60
_lock = threading.RLock()
_managed_roots: set[Path] = set()


def register_settings(settings: Settings) -> None:
    """Protect actual app paths, including explicit non-environment settings.

    Several app instances can run in one process; the conservative union also
    protects background workers which do not carry an HTTP request context.
    """
    with _lock:
        _managed_roots.update(path.resolve() for path in (settings.data_dir, settings.asset_dir, settings.backup_dir, settings.export_dir))


def auth_dir(settings: Settings | None = None) -> Path:
    configured = os.environ.get("MYROLL_AUTH_DIR")
    config = Path(os.environ.get("APPDATA", str(Path.home() / ".config")))
    root = Path(configured).expanduser() if configured else config / "myroll" / "auth"
    root = root.resolve()
    settings = settings or Settings.from_env()
    with _lock:
        registered = tuple(_managed_roots)
    for managed in (*registered, settings.data_dir, settings.asset_dir, settings.backup_dir, settings.export_dir):
        if root.is_relative_to(managed.resolve()):
            raise TransportError(400, "codex_auth_storage_unsafe", "Myroll authentication must be stored outside data, assets, backups and exports.")
    return root


def _prepare_dir() -> Path:
    root = auth_dir()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.is_symlink() or not root.is_dir():
        raise TransportError(500, "codex_auth_storage_error", "Myroll authentication storage is unavailable.")
    root.chmod(0o700)
    return root


@contextmanager
def _locked():
    with _lock:
        root = _prepare_dir()
        fd = os.open(root / "codex.lock", os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
        try:
            os.fchmod(fd, 0o600)
            if os.name == "nt":
                import msvcrt
                if os.fstat(fd).st_size == 0:
                    os.write(fd, b"0")
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX)
            yield root
        finally:
            os.close(fd)


def _read(root: Path, name: str) -> dict[str, Any]:
    try:
        fd = os.open(root / name, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, encoding="utf-8") as source:
            file_mode = os.fstat(source.fileno()).st_mode
            if not stat.S_ISREG(file_mode) or stat.S_IMODE(file_mode) & 0o077:
                raise ValueError("invalid auth file")
            data = json.load(source)
        if not isinstance(data, dict):
            raise ValueError("invalid auth data")
        return data
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise TransportError(500, "codex_auth_storage_error", "Myroll authentication storage could not be read.") from exc


def _write(root: Path, name: str, data: dict[str, Any]) -> None:
    fd, temporary = tempfile.mkstemp(prefix=".codex-", dir=root)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as target:
            json.dump(data, target)
            target.flush()
            os.fsync(target.fileno())
        os.replace(temporary, root / name)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _claims(token: str) -> dict[str, Any]:
    try:
        segment = token.split(".")[1]
        data = json.loads(base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4)))
        return data if isinstance(data, dict) else {}
    except (ValueError, IndexError, TypeError):
        return {}


def _account_headers(token: str) -> dict[str, str]:
    auth = _claims(token).get("https://api.openai.com/auth", {})
    headers = {}
    if isinstance(auth, dict):
        account = auth.get("chatgpt_account_id")
        if isinstance(account, str) and account:
            headers["ChatGPT-Account-ID"] = account
        residency = auth.get("chatgpt_data_residency") or auth.get("chatgpt_compute_residency")
        if isinstance(residency, str) and residency.strip():
            headers["x-openai-internal-codex-residency"] = residency.strip()
    return headers


def _post(url: str, *, payload: dict[str, Any], form: bool = False) -> httpx.Response:
    if url not in {TOKEN_URL, f"{ISSUER}/api/accounts/deviceauth/usercode", f"{ISSUER}/api/accounts/deviceauth/token"}:
        raise TransportError(400, "invalid_provider_endpoint", "OAuth requires its official endpoint.")
    try:
        with httpx.Client(timeout=20.0, follow_redirects=False) as client:
            return client.post(url, **({"data": payload} if form else {"json": payload}))
    except httpx.TimeoutException as exc:
        raise TransportError(504, "codex_auth_timeout", "Codex sign-in timed out. Try again.") from exc
    except httpx.HTTPError as exc:
        raise TransportError(502, "codex_auth_unavailable", "Codex sign-in is temporarily unavailable.") from exc


def _json(response: httpx.Response) -> dict[str, Any]:
    if response.status_code >= 300:
        raise upstream_error(response.status_code)
    try:
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError("invalid shape")
        return data
    except ValueError as exc:
        raise TransportError(502, "codex_auth_invalid_response", "Codex sign-in returned an invalid response.") from exc


def _token_record(data: dict[str, Any], *, previous_refresh: str = "") -> dict[str, Any]:
    access, refresh = data.get("access_token"), data.get("refresh_token") or previous_refresh
    if not isinstance(access, str) or not access or not isinstance(refresh, str) or not refresh or not _account_headers(access).get("ChatGPT-Account-ID"):
        raise TransportError(502, "codex_auth_invalid_response", "Codex sign-in did not return a usable ChatGPT grant.")
    expires_at = _claims(access).get("exp")
    if not isinstance(expires_at, (int, float)):
        expires_in = data.get("expires_in")
        if not isinstance(expires_in, (int, float)):
            raise TransportError(502, "codex_auth_invalid_response", "Codex sign-in did not return token expiry information.")
        expires_at = time.time() + expires_in
    return {"access_token": access, "refresh_token": refresh, "expires_at": expires_at, "updated_at": time.time()}


def auth_status() -> dict[str, Any]:
    # Status never creates files, refreshes, or performs a network call.
    root = auth_dir()
    if not root.exists():
        return {"available": False, "status": "sign_in_required", "message": "Sign in to Codex in Myroll to use your ChatGPT quota. No paid API fallback."}
    tokens = _read(root, "codex.json")
    if not isinstance(tokens.get("access_token"), str) or not isinstance(tokens.get("refresh_token"), str) or not tokens.get("refresh_token") or not _account_headers(tokens["access_token"]).get("ChatGPT-Account-ID"):
        return {"available": False, "status": "sign_in_required", "message": "Sign in to Codex in Myroll to use your ChatGPT quota. No paid API fallback."}
    return {"available": True, "status": "ready", "message": "Myroll uses its own ChatGPT Codex sign-in and subscription quota. No paid API fallback."}


def begin_device_auth() -> dict[str, Any]:
    with _locked() as root:
        data = _json(_post(f"{ISSUER}/api/accounts/deviceauth/usercode", payload={"client_id": CLIENT_ID}))
        if not isinstance(data.get("user_code"), str) or not data["user_code"] or not isinstance(data.get("device_auth_id"), str) or not data["device_auth_id"]:
            raise TransportError(502, "codex_auth_invalid_response", "Codex sign-in returned an incomplete device code.")
        try:
            interval = max(3, int(data.get("interval", 5)))
        except (TypeError, ValueError) as exc:
            raise TransportError(502, "codex_auth_invalid_response", "Codex sign-in returned an invalid polling interval.") from exc
        pending = {"attempt_id": secrets.token_urlsafe(32), "device_auth_id": data["device_auth_id"], "user_code": data["user_code"], "interval": interval, "expires_at": time.time() + DEVICE_TTL, "next_poll": time.time() + interval}
        _write(root, "codex-pending.json", pending)
        return {key: pending[key] for key in ("attempt_id", "user_code", "interval", "expires_at")} | {"verification_uri": f"{ISSUER}/codex/device"}


def poll_device_auth(attempt_id: str) -> dict[str, Any]:
    with _locked() as root:
        pending = _read(root, "codex-pending.json")
        if not secrets.compare_digest(str(pending.get("attempt_id", "")), attempt_id):
            raise TransportError(404, "codex_auth_attempt_not_found", "This sign-in attempt is no longer current. Start a new sign-in.")
        if pending.get("connected"):
            return {"status": "connected", "interval": pending["interval"], "message": "Codex is connected to Myroll."}
        if time.time() >= pending["expires_at"]:
            return {"status": "expired", "interval": pending["interval"], "message": "The sign-in code expired. Start a new sign-in."}
        if time.time() < pending["next_poll"]:
            return {"status": "pending", "interval": pending["interval"], "message": "Complete sign-in in your browser."}
        pending["next_poll"] = time.time() + pending["interval"]
        _write(root, "codex-pending.json", pending)
        response = _post(f"{ISSUER}/api/accounts/deviceauth/token", payload={"device_auth_id": pending["device_auth_id"], "user_code": pending["user_code"]})
        if response.status_code in (403, 404):
            return {"status": "pending", "interval": pending["interval"], "message": "Complete sign-in in your browser."}
        codes = _json(response)
        if not codes.get("authorization_code") or not codes.get("code_verifier"):
            raise TransportError(502, "codex_auth_invalid_response", "Codex sign-in returned an incomplete authorization response.")
        tokens = _token_record(_json(_post(TOKEN_URL, form=True, payload={"grant_type": "authorization_code", "code": codes["authorization_code"], "code_verifier": codes["code_verifier"], "redirect_uri": f"{ISSUER}/deviceauth/callback", "client_id": CLIENT_ID})))
        _write(root, "codex.json", tokens)
        _write(root, "codex-pending.json", {"attempt_id": attempt_id, "connected": True, "interval": pending["interval"]})
        return {"status": "connected", "interval": pending["interval"], "message": "Codex is connected to Myroll."}


def _credentials() -> dict[str, Any]:
    with _locked() as root:
        tokens = _read(root, "codex.json")
        if not isinstance(tokens.get("access_token"), str) or not isinstance(tokens.get("refresh_token"), str) or not tokens.get("refresh_token") or not _account_headers(tokens["access_token"]).get("ChatGPT-Account-ID"):
            raise TransportError(401, "codex_auth_required", "Sign in to Codex in Myroll first. No paid API fallback is used.")
        if float(tokens.get("expires_at", 0)) <= time.time() + 60:
            response = _post(TOKEN_URL, form=True, payload={"grant_type": "refresh_token", "refresh_token": tokens["refresh_token"], "client_id": CLIENT_ID})
            if response.status_code in (400, 401, 403):
                raise TransportError(401, "codex_auth_required", "Myroll's Codex sign-in expired or was revoked. Sign in again; no other provider was used.")
            refreshed = _token_record(_json(response), previous_refresh=tokens["refresh_token"])
            if _account_headers(refreshed["access_token"]).get("ChatGPT-Account-ID") != _account_headers(tokens["access_token"]).get("ChatGPT-Account-ID"):
                raise TransportError(401, "codex_auth_account_changed", "Codex refresh returned a different account. Sign in to Myroll again explicitly.")
            _write(root, "codex.json", refreshed)
            tokens = refreshed
        return tokens


def call_codex(payload: dict[str, Any], *, timeout: float) -> tuple[str, dict[str, Any]]:
    tokens = _credentials()
    return send_responses(payload, base_url=CODEX_BASE_URL, timeout=timeout, codex=True,
        headers={"Content-Type": "application/json", "Accept": "text/event-stream", "Authorization": f"Bearer {tokens['access_token']}", "User-Agent": "Myroll/1.0", "originator": "myroll", **_account_headers(tokens["access_token"])})


def codex_model_ids() -> list[str]:
    # Verified configurable starting model, not an entitlement claim or dependency
    # on another application's private catalog/configuration.
    return [DEFAULT_MODEL_ID]


def model_catalog() -> tuple[dict[str, Any], str]:
    """Explicit metadata discovery, never generation or another application's cache."""
    tokens = _credentials()
    url = f"{CODEX_BASE_URL}/models?client_version=99.0.0"
    try:
        with httpx.Client(timeout=10.0, follow_redirects=False) as client:
            response = client.get(url, headers={"Authorization": f"Bearer {tokens['access_token']}", "User-Agent": "Myroll/1.0", "originator": "myroll", **_account_headers(tokens["access_token"])})
        if response.status_code >= 300:
            raise upstream_error(response.status_code)
        data = response.json()
        if not isinstance(data, dict) or not isinstance(data.get("models"), list):
            raise ValueError("invalid catalog")
        return data, url
    except httpx.TimeoutException as exc:
        raise TransportError(504, "provider_timeout", "Provider model metadata request timed out.") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise TransportError(502, "provider_metadata_unavailable", "Provider model parameter metadata is unavailable.") from exc
