"""Python client for the NoCall API."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from http.client import HTTPException
from typing import Any, Optional

__version__ = "0.1.0"
__all__ = ["NoCall", "NoCallError", "Response"]

_MAX_WAIT_SECONDS = 30


class NoCallError(Exception):
    """An error answer of the API."""

    def __init__(self, status: int, body: Any, retry_after: Optional[int]) -> None:
        error = body.get("error") if isinstance(body, dict) else None
        error = error if isinstance(error, dict) else {}
        super().__init__(error.get("message") or f"HTTP {status}")
        self.status = status
        self.code: str = error.get("code") or "http_error"
        self.request_id: Optional[str] = error.get("requestId")
        self.details: list = error.get("details") or []
        self.retry_after = retry_after


@dataclass(frozen=True)
class Response:
    result: Any
    meta: dict


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib would send the API key to the new address."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


_opener = urllib.request.build_opener(_NoRedirect)


class NoCall:
    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: str = "https://api.nocall.io",
        timeout: float = 30,
        max_retries: int = 2,
    ) -> None:
        key = api_key or os.environ.get("NOCALL_API_KEY")
        if not key:
            raise ValueError("Pass api_key or set NOCALL_API_KEY")
        self._api_key = key
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._max_retries = max_retries

    def call(self, tool: str, input: Optional[dict] = None, *, idempotency_key: Optional[str] = None) -> Response:
        """Run any tool, for example ``call("sms-check", {"message": text, "country": "GB"})``."""
        if not re.fullmatch(r"[a-z0-9-]+", tool):
            raise ValueError(f"Invalid tool: {tool}")
        answer = self._request("POST", f"/v2/{tool}", input or {}, idempotency_key)
        return Response(answer["data"]["result"], answer.get("meta", {}))

    def who_calls(self, phone: str, country: Optional[str] = None, *, idempotency_key: Optional[str] = None) -> Response:
        """Who is calling: risk, reports and verified business of a number."""
        body = {"phone": phone, "country": country} if country else {"phone": phone}
        return self.call("who-calls", body, idempotency_key=idempotency_key)

    def bulk(self, product: str, inputs: list, *, idempotency_key: Optional[str] = None) -> Response:
        """Up to 50 numbers in one request. Each item has its own data or error."""
        answer = self._request("POST", "/v1/data/bulk-lookups", {"product": product, "inputs": inputs}, idempotency_key)
        return Response(answer["data"], answer.get("meta", {}))

    def account(self) -> Response:
        """Credits and key status. Free."""
        answer = self._request("GET", "/v1/data/account")
        return Response(answer["data"], answer.get("meta", {}))

    def _request(self, method: str, path: str, body: Any = None, idempotency_key: Optional[str] = None) -> dict:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Accept": "application/json",
            "User-Agent": f"nocall-python/{__version__}",
        }
        data = None
        if method == "POST":
            # The key stays the same in every retry, so a lookup is never charged twice.
            headers["Idempotency-Key"] = idempotency_key or str(uuid.uuid4())
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        attempt = 0
        while True:
            backoff = 0.5 * 2**attempt
            request = urllib.request.Request(self._base_url + path, data=data, headers=headers, method=method)
            try:
                try:
                    with _opener.open(request, timeout=self._timeout) as response:
                        status, payload, retry_header = response.status, response.read(), None
                except urllib.error.HTTPError as error:
                    with error:
                        status, payload, retry_header = error.code, error.read(), error.headers.get("Retry-After")
            except (OSError, HTTPException):
                if attempt >= self._max_retries:
                    raise
                time.sleep(backoff)
                attempt += 1
                continue
            try:
                answer = json.loads(payload)
            except ValueError:
                answer = None
            if 200 <= status < 300 and isinstance(answer, dict):
                return answer
            retry_after = int(retry_header) if retry_header and retry_header.isdigit() else None
            retryable = status >= 500 or (status in (409, 429) and retry_after is not None)
            wait = backoff if retry_after is None else retry_after
            if not retryable or attempt >= self._max_retries or wait > _MAX_WAIT_SECONDS:
                raise NoCallError(status, answer, retry_after)
            time.sleep(wait)
            attempt += 1
