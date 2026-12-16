"""Shared retry and provider fallback helpers.

The AI features rely on ordered providers (primary then fallback). This module
keeps the retry/backoff and error-classification logic in one place so the
transcription and analysis services do not duplicate it.
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Callable, Generic, TypeVar

T = TypeVar("T")

_STATUS_RE = re.compile(r"\b([45]\d\d)\b")
_RETRYABLE_STATUS = {408, 409, 425, 429}
_RETRYABLE_MARKERS = (
    "timeout",
    "timed out",
    "deadline exceeded",
    "connection",
    "connection reset",
    "temporarily",
    "try again",
    "rate limit",
    "too many requests",
    "overloaded",
    "unavailable",
    "resource_exhausted",
    "service unavailable",
    "internal server error",
    "bad gateway",
    "gateway timeout",
)


def _short(value: object, limit: int = 400) -> str:
    text = " ".join(str(value).replace("\r", " ").replace("\n", " ").split())
    return text[:limit] + ("…" if len(text) > limit else "")


def response_detail(response: Any) -> str:
    """Extract a short, safe error message from an HTTP response."""
    try:
        payload = response.json()
    except Exception:
        return _short(getattr(response, "text", ""))

    if isinstance(payload, dict):
        detail = payload.get("error") or payload.get("errors") or payload
        if isinstance(detail, (dict, list)):
            return _short(json.dumps(detail, ensure_ascii=False))
        return _short(detail)
    return _short(payload)


def status_from_error(error: BaseException) -> int | None:
    for attribute in ("status_code", "status", "code"):
        value = getattr(error, attribute, None)
        if isinstance(value, int) and 100 <= value <= 599:
            return value

    response = getattr(error, "response", None)
    status = getattr(response, "status_code", None)
    if isinstance(status, int) and 100 <= status <= 599:
        return status

    match = _STATUS_RE.search(str(error))
    if match:
        return int(match.group(1))
    return None


def is_retryable(error: BaseException) -> bool:
    """Return True for transient failures only (timeouts, quotas, 5xx)."""
    if isinstance(error, ProviderError):
        return error.retryable

    status = status_from_error(error)
    if status is not None:
        return status in _RETRYABLE_STATUS or status >= 500

    name = type(error).__name__.lower()
    if any(marker in name for marker in ("timeout", "connection", "ratelimit")):
        return True

    message = str(error).lower()
    return any(marker in message for marker in _RETRYABLE_MARKERS)


class ProviderError(RuntimeError):
    """A provider call failed, with enough context to decide on a retry."""

    def __init__(
        self,
        provider: str,
        message: str,
        *,
        retryable: bool | None = None,
        status: int | None = None,
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.status = status
        self.cause = cause
        if retryable is None:
            retryable = bool(
                status is not None
                and (status in _RETRYABLE_STATUS or status >= 500)
            )
        self.retryable = retryable


class ProviderChainError(RuntimeError):
    """All providers of one operation failed."""

    def __init__(
        self, operation: str, failures: list[tuple[str, BaseException]]
    ) -> None:
        self.operation = operation
        self.failures = failures
        details = " | ".join(
            f"{name}: {_short(error)}" for name, error in failures
        )
        super().__init__(
            f"{operation} : aucun fournisseur disponible ({details})"
        )


def retry_call(
    provider: str,
    operation: Callable[[], T],
    *,
    attempts: int,
    base_delay: float,
    logger: logging.Logger,
) -> T:
    """Run one provider call, retrying transient failures with backoff."""
    attempts = max(1, attempts)
    last_error: BaseException | None = None

    for attempt in range(1, attempts + 1):
        try:
            return operation()
        except Exception as error:
            last_error = error
            retryable = is_retryable(error)
            logger.warning(
                "%s: tentative %d/%d échouée (%s)",
                provider,
                attempt,
                attempts,
                _short(error),
            )
            if not retryable or attempt >= attempts:
                if isinstance(error, ProviderError):
                    raise
                raise ProviderError(
                    provider,
                    _short(error),
                    retryable=retryable,
                    status=status_from_error(error),
                    cause=error,
                ) from error

            delay = max(0.0, base_delay) * (2 ** (attempt - 1))
            logger.info(
                "%s: nouvelle tentative dans %.1f s", provider, delay
            )
            time.sleep(delay)

    if isinstance(last_error, ProviderError):
        raise last_error
    raise ProviderError(
        provider,
        _short(last_error),
        retryable=is_retryable(last_error) if last_error else False,
        status=status_from_error(last_error) if last_error else None,
        cause=last_error,
    )


class ProviderChain(Generic[T]):
    """Ordered providers with sticky failover.

    Once a provider fails for good, the chain keeps using the next one for the
    remaining calls. That avoids retrying an unavailable primary for every
    audio chunk or every analysis request.
    """

    def __init__(
        self,
        providers: list[tuple[str, Callable[..., T]]],
        *,
        operation: str,
        logger: logging.Logger,
        attempts: int = 3,
        base_delay: float = 2.0,
    ) -> None:
        if not providers:
            raise ValueError("ProviderChain requires at least one provider.")
        self._providers = list(providers)
        self._operation = operation
        self._logger = logger
        self._attempts = attempts
        self._base_delay = base_delay
        self._index = 0
        self._fallback_announced = False

    @property
    def active_provider(self) -> str:
        return self._providers[self._index][0]

    def call(self, *args: Any, **kwargs: Any) -> T:
        failures: list[tuple[str, BaseException]] = []

        while self._index < len(self._providers):
            name, operation = self._providers[self._index]
            try:
                result = retry_call(
                    name,
                    lambda: operation(*args, **kwargs),
                    attempts=self._attempts,
                    base_delay=self._base_delay,
                    logger=self._logger,
                )
            except Exception as error:
                failures.append((name, error))
                self._logger.error(
                    "%s: fournisseur '%s' indisponible (%s)",
                    self._operation,
                    name,
                    _short(error),
                )
                self._index += 1
                if self._index < len(self._providers):
                    self._logger.warning(
                        "%s: bascule automatique vers '%s'.",
                        self._operation,
                        self._providers[self._index][0],
                    )
                continue

            if self._index > 0 and not self._fallback_announced:
                self._logger.warning(
                    "%s: poursuite via le fournisseur de secours '%s'.",
                    self._operation,
                    name,
                )
                self._fallback_announced = True
            return result

        raise ProviderChainError(self._operation, failures)
