"""Shared security, masking, TLS, and Windows DPAPI encryption helpers."""
from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes as wintypes
import json
import os
import re
import ssl
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

SENSITIVE_ENV_VARS = (
    "EXNESS_MT5_PASSWORD",
    "EXNESS_MT5_LOGIN",
    "NTFY_TOPIC",
    "HC_PING_URL",
    "METAAPI_TOKEN",
    "METAAPI_ACCOUNT_ID",
)

_DPAPI_ENTROPY = b"exness-bot-dpapi-v1"
_MAX_HTTP_BYTES = 2 * 1024 * 1024  # 2 MiB safety cap

_KEY_PATTERNS = (
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9_]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"sk-[A-Za-z0-9\-_]{20,}"),
    re.compile(r"gsk_[A-Za-z0-9]{20,}"),
    re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
)


def mask_id(val: str | int | None, keep: int = 4) -> str:
    s = str(val or "").strip()
    if not s:
        return "…"
    return "…" + s[-keep:] if len(s) > keep else "…"


def mask_text(
    text: str,
    *,
    mask_balance: bool = False,
    extra_secrets: tuple[str, ...] = (),
) -> str:
    """Redact credentials, secret URLs, account/ticket IDs, paths, and optionally balances."""
    env_login = os.environ.get("EXNESS_MT5_LOGIN", "").strip()
    secret_vals = [
        v
        for v in (
            os.environ.get("EXNESS_MT5_PASSWORD", ""),
            os.environ.get("NTFY_TOPIC", ""),
            os.environ.get("HC_PING_URL", ""),
            os.environ.get("METAAPI_TOKEN", ""),
            os.environ.get("METAAPI_ACCOUNT_ID", ""),
            *extra_secrets,
        )
        if v and len(v.strip()) >= 4
    ]

    out = []
    for line in str(text).splitlines():
        for sec in secret_vals:
            s = sec.strip()
            line = line.replace(s, "[REDACTED]")
            quoted = urllib.parse.quote(s, safe="-_")
            if quoted != s:
                line = line.replace(quoted, "[REDACTED]")

        if env_login and len(env_login) >= 5:
            line = line.replace(env_login, mask_id(env_login))

        if mask_balance and re.match(r"^\s*(Balance:|Reconcile:)", line):
            continue

        line = re.sub(r"ticket[= ]\d+", "ticket=…", line, flags=re.IGNORECASE)
        line = re.sub(
            r"\b(deal|pos|position(?:_id)?)\s*([=:])\s*(\d{4,})",
            lambda m: f"{m.group(1)}{m.group(2)}…{m.group(3)[-4:]}",
            line,
            flags=re.IGNORECASE,
        )
        line = re.sub(r"#(\d{5,})", lambda m: "#" + mask_id(m.group(1)), line)
        line = re.sub(
            r"\b(login|account|wrong_account)\s*([=:])\s*(\d{5,})",
            lambda m: f"{m.group(1)}{m.group(2)}{mask_id(m.group(3))}",
            line,
            flags=re.IGNORECASE,
        )
        line = re.sub(r"https?://(?:ntfy\.sh|hc-ping\.com)/[^\s>\"'\]]+", "[REDACTED_URL]", line, flags=re.IGNORECASE)
        line = re.sub(r"https?://[^/\s:@]+:[^/\s@]+@[^\s>\"'\]]+", "[REDACTED_URL]", line, flags=re.IGNORECASE)
        line = re.sub(r"[A-Za-z]:\\Users\\[^\\\s\"']+", r"<USER_HOME>", line)
        line = re.sub(r"/home/[^/\s\"']+", "<USER_HOME>", line)
        for pat in _KEY_PATTERNS:
            line = pat.sub("[REDACTED_KEY]", line)
        line = re.sub(
            r"(?i)\b(password|passwd|api[_-]?key|secret|token|authorization|bearer)\s*([:=])\s*\S+",
            r"\1\2[REDACTED]",
            line,
        )
        if mask_balance:
            line = re.sub(r"\b(bal|eq|margin_free)=\$[\d.,-]+", r"\1=hidden", line, flags=re.IGNORECASE)
            line = re.sub(r"\b(balance|equity|margin_free)=[\d.,-]+", r"\1=hidden", line, flags=re.IGNORECASE)
            line = re.sub(r"\b(Balance|Equity):\s*\$[\d.,-]+", r"\1: hidden", line)
        out.append(line)
    return "\n".join(out)


def sanitized_env(base: dict[str, str] | None = None) -> dict[str, str]:
    """Return a copy of process environment with live credentials stripped."""
    env = dict(os.environ if base is None else base)
    for key in SENSITIVE_ENV_VARS:
        env.pop(key, None)
    return env


def https_urlopen(req_or_url: urllib.request.Request | str, timeout: int = 15, max_bytes: int = _MAX_HTTP_BYTES) -> bytes:
    """Fetch an HTTPS-only URL with strict TLS verification and a bounded read cap."""
    url = req_or_url.full_url if isinstance(req_or_url, urllib.request.Request) else str(req_or_url)
    if urllib.parse.urlparse(url).scheme.lower() != "https":
        raise ValueError("Only https:// endpoints are permitted")
    ctx = ssl.create_default_context()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    with urllib.request.urlopen(req_or_url, timeout=timeout, context=ctx) as resp:  # nosec B310
        data = resp.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"HTTP response exceeded {max_bytes} byte limit")
    return data


def atomic_write_text(path: Path, text: str, encoding: str = "utf-8") -> None:
    """Write file atomically via same-directory temp file + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding=encoding) as fh:
            fh.write(text)
        if os.name != "nt":
            os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


# ---------------------------------------------------------------- Windows DPAPI
if os.name == "nt":
    class _DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

    _crypt32 = ctypes.windll.crypt32
    _kernel32 = ctypes.windll.kernel32
    _CRYPTPROTECT_UI_FORBIDDEN = 0x1

    def _make_blob(raw: bytes) -> tuple[_DATA_BLOB, ctypes.Array]:
        buf = (ctypes.c_byte * len(raw)).from_buffer_copy(raw) if raw else (ctypes.c_byte * 1)()
        blob = _DATA_BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
        return blob, buf

    def dpapi_encrypt_bytes(plaintext: bytes) -> bytes:
        in_blob, _in_buf = _make_blob(plaintext)
        ent_blob, _ent_buf = _make_blob(_DPAPI_ENTROPY)
        out_blob = _DATA_BLOB()
        ok = _crypt32.CryptProtectData(
            ctypes.byref(in_blob),
            "exness-bot",
            ctypes.byref(ent_blob),
            None,
            None,
            _CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(out_blob),
        )
        if not ok:
            raise ctypes.WinError()
        try:
            return ctypes.string_at(out_blob.pbData, out_blob.cbData)
        finally:
            _kernel32.LocalFree(out_blob.pbData)

    def dpapi_decrypt_bytes(ciphertext: bytes) -> bytes:
        in_blob, _in_buf = _make_blob(ciphertext)
        ent_blob, _ent_buf = _make_blob(_DPAPI_ENTROPY)
        out_blob = _DATA_BLOB()
        ok = _crypt32.CryptUnprotectData(
            ctypes.byref(in_blob),
            None,
            ctypes.byref(ent_blob),
            None,
            None,
            _CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(out_blob),
        )
        if not ok:
            raise ctypes.WinError()
        try:
            return ctypes.string_at(out_blob.pbData, out_blob.cbData)
        finally:
            _kernel32.LocalFree(out_blob.pbData)
else:
    def dpapi_encrypt_bytes(plaintext: bytes) -> bytes:
        raise RuntimeError("Windows DPAPI is only available on Windows hosts")

    def dpapi_decrypt_bytes(ciphertext: bytes) -> bytes:
        raise RuntimeError("Windows DPAPI is only available on Windows hosts")


def write_encrypted_json(path: Path, obj: dict) -> None:
    """Persist sensitive local JSON encrypted with Windows DPAPI (or 0600 JSON on non-Windows)."""
    payload = json.dumps(obj).encode("utf-8")
    if os.name == "nt":
        ct = dpapi_encrypt_bytes(payload)
        envelope = {"dpapi_v1": base64.b64encode(ct).decode("ascii")}
        atomic_write_text(path, json.dumps(envelope))
    else:
        atomic_write_text(path, payload.decode("utf-8"))


def read_encrypted_json(path: Path, default):
    """Read DPAPI-encrypted JSON (with automatic fallback for legacy plaintext files)."""
    if not path.exists():
        return default
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(doc, dict) and "dpapi_v1" in doc:
            raw = base64.b64decode(doc["dpapi_v1"])
            return json.loads(dpapi_decrypt_bytes(raw).decode("utf-8"))
        return doc
    except Exception:
        return default
