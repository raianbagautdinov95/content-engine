from __future__ import annotations

import logging
from pathlib import Path

import httpx


log = logging.getLogger(__name__)


class FileHostError(RuntimeError):
    pass


_CATBOX_URL = "https://catbox.moe/user/api.php"
_NULL_URL = "https://0x0.st"

_UA = "content-engine/1.0 (+https://github.com/anthropic/cowork)"


async def _try_catbox(path: Path, cli: httpx.AsyncClient) -> str | None:
    try:
        with path.open("rb") as f:
            res = await cli.post(
                _CATBOX_URL,
                data={"reqtype": "fileupload"},
                files={"fileToUpload": (path.name, f)},
                headers={"User-Agent": _UA},
                timeout=120.0,
            )
        if res.status_code != 200:
            log.warning("catbox.moe HTTP %s: %s", res.status_code, res.text[:200])
            return None
        url = (res.text or "").strip()
        if url.startswith("https://") and url.endswith(path.suffix.lower()):
            return url
        if url.startswith("https://"):
            return url
        log.warning("catbox.moe unexpected body: %s", url[:200])
        return None
    except Exception as e:
        log.warning("catbox.moe failed: %s", e)
        return None


async def _try_0x0(path: Path, cli: httpx.AsyncClient) -> str | None:
    try:
        with path.open("rb") as f:
            res = await cli.post(
                _NULL_URL,
                files={"file": (path.name, f)},
                headers={"User-Agent": _UA},
                timeout=120.0,
            )
        if res.status_code != 200:
            log.warning("0x0.st HTTP %s: %s", res.status_code, res.text[:200])
            return None
        url = (res.text or "").strip()
        if url.startswith("https://"):
            return url
        log.warning("0x0.st unexpected body: %s", url[:200])
        return None
    except Exception as e:
        log.warning("0x0.st failed: %s", e)
        return None


async def upload_to_public_host(
    path: Path,
    *,
    http_client: httpx.AsyncClient | None = None,
) -> str:
    if not path.exists():
        raise FileHostError(f"file not found: {path}")

    async def _do(cli: httpx.AsyncClient) -> str:
        url = await _try_catbox(path, cli)
        if url:
            return url
        url = await _try_0x0(path, cli)
        if url:
            return url
        raise FileHostError("All public-host providers failed for " + str(path))

    if http_client is not None:
        return await _do(http_client)
    async with httpx.AsyncClient(timeout=120.0) as cli:
        return await _do(cli)


def looks_like_local_path(value: str | None) -> bool:
    if not value:
        return False
    s = value.strip()
    if s.startswith(("http://", "https://", "ftp://", "data:")):
        return False
    if len(s) >= 2 and s[1] == ":":
        return True
    if s.startswith("/"):
        return True
    if s.startswith("\\\\"):
        return True
    return False
