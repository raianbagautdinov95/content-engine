from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable, TypeVar

import httpx


log = logging.getLogger(__name__)

T = TypeVar("T")


async def with_retries(
    fn: Callable[[], Awaitable[T]],
    *,
    attempts: int = 3,
    initial_delay: float = 1.0,
    backoff: float = 2.0,
    retry_status: tuple[int, ...] = (500, 502, 503, 504),
    label: str = "request",
) -> T:
    delay = initial_delay
    last_exc: Exception | None = None
    for i in range(attempts):
        try:
            return await fn()
        except (httpx.TimeoutException, httpx.NetworkError) as e:
            last_exc = e
            log.warning(
                "[retry] %s: %s (attempt %d/%d, sleep %.1fs)",
                label, e, i + 1, attempts, delay,
            )
        except httpx.HTTPStatusError as e:
            if e.response is None or e.response.status_code not in retry_status:
                raise
            last_exc = e
            log.warning(
                "[retry] %s: HTTP %d (attempt %d/%d, sleep %.1fs)",
                label, e.response.status_code, i + 1, attempts, delay,
            )
        except Exception as e:
            msg = str(e).lower()
            if any(k in msg for k in ("timeout", "connection", "503", "502")):
                last_exc = e
                log.warning(
                    "[retry] %s: %s (attempt %d/%d, sleep %.1fs)",
                    label, e, i + 1, attempts, delay,
                )
            else:
                raise

        if i < attempts - 1:
            await asyncio.sleep(delay)
            delay *= backoff
    raise last_exc if last_exc else RuntimeError(f"{label} failed")
