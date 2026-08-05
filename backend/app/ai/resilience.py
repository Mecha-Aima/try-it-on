"""Resilience utilities: retry logic with exponential backoff for AI service calls."""

from __future__ import annotations

import logging
import time
from typing import Callable, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


def call_with_retry(
    func: Callable[..., T],
    *args,
    max_retries: int = 3,
    initial_delay: float = 0.5,
    backoff_factor: float = 2.0,
    **kwargs,
) -> T:
    """Execute a synchronous function with exponential backoff retries.

    Tolerates transient rate limits (HTTP 429), timeouts, or temporary errors
    from external AI model APIs.

    Args:
        func: The function to call.
        max_retries: Maximum number of retry attempts before raising.
        initial_delay: Initial delay in seconds before the first retry.
        backoff_factor: Multiplier applied to delay after each failure.

    Returns:
        The return value of func(*args, **kwargs).

    Raises:
        Exception: Re-raises the last caught exception if max_retries are exhausted.
    """
    delay = initial_delay
    last_exception: Exception | None = None

    for attempt in range(1, max_retries + 1):
        try:
            return func(*args, **kwargs)
        except Exception as exc:
            last_exception = exc
            logger.warning(
                "Attempt %d/%d for %s failed with error: %s. Retrying in %.2fs...",
                attempt,
                max_retries,
                getattr(func, "__name__", str(func)),
                exc,
                delay,
            )
            if attempt < max_retries:
                time.sleep(delay)
                delay *= backoff_factor

    if last_exception is not None:
        raise last_exception
    raise RuntimeError("call_with_retry failed with no exception captured")
