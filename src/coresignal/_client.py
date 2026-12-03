import os
import time
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Any, Self

import httpx

from coresignal import _core
from coresignal._agentic_search import AgenticSearch
from coresignal._company_multi_source import CompanyMultiSource
from coresignal._data_requests import DataRequests
from coresignal._employee_multi_source import EmployeeMultiSource
from coresignal._errors import TransportError
from coresignal._job_multi_source import JobMultiSource
from coresignal._response import ApiResponse


class Coresignal:
    """Client for the Coresignal API.

    Create one client and reuse it for all requests: it keeps a pool of open connections. Close it with
    ``close()`` when you are done, or use it as a context manager.

    Every request identifies the SDK to the API. A request is retried automatically only when it cannot have
    run: a 429 or 503 response, a refused connection or a connection timeout. Any other failure is raised at
    once, so your code decides whether to send the request again.

    Example:
        >>> from coresignal import Coresignal
        >>> with Coresignal(api_key="your-api-key") as client:
        ...     pass
    """

    def __init__(
        self,
        api_key: str | None = None,
        *,
        base_url: str = _core.DEFAULT_BASE_URL,
        timeout: float = _core.DEFAULT_TIMEOUT,
        max_retries: int = _core.DEFAULT_MAX_RETRIES,
    ) -> None:
        """Create a client.

        Args:
            api_key: Your Coresignal API key. When omitted, the client reads the ``CORESIGNAL_API_KEY``
                environment variable. Spaces and line breaks around the key are removed.
            base_url: The address of the API without ``/cdapi``, such as ``https://api.coresignal.com``. Change it
                only for testing.
            timeout: Seconds to wait at each step of a request before giving up: while sending it, and each time
                the client waits for data from the API. It is not a limit on the whole request. Defaults to 60.
                Connecting to the API is limited to 10 seconds, so an unreachable API fails fast and the request
                is retried.
            max_retries: How many times to retry a request that cannot have run. Defaults to 2, so a request
                is sent at most 3 times. Use 0 to turn retries off.

        Raises:
            CoresignalError: When no API key is passed and ``CORESIGNAL_API_KEY`` is not set, or the key contains
                characters an HTTP header cannot carry. The message never includes the key.
            ValueError: When ``timeout`` is not positive or ``max_retries`` is negative.
        """
        key = _core.checked_api_key(api_key if api_key is not None else os.environ.get(_core.API_KEY_ENV_VAR))
        self._max_retries = _core.checked_max_retries(max_retries)
        self._http = httpx.Client(
            base_url=base_url,
            headers=_core.request_headers(key),
            timeout=_core.timeout_config(timeout),
        )
        self.company_multi_source = CompanyMultiSource(self._request)
        """Multi-source company data: collect, enrich and search."""
        self.employee_multi_source = EmployeeMultiSource(self._request)
        """Multi-source employee data: collect, enrich and search."""
        self.job_multi_source = JobMultiSource(self._request)
        """Multi-source job data: collect and search."""
        self.data_requests = DataRequests(self._request, self._download)
        """Bulk Collect requests: wait for their files and download them."""
        self.agentic_search = AgenticSearch(
            self._request,
            {
                "company": self.company_multi_source,
                "employee": self.employee_multi_source,
                "job": self.job_multi_source,
            },
        )
        """Agentic Search: a query from a prompt, and how many records it matches."""

    def __enter__(self) -> Self:
        """Return the client, so it can be used in a ``with`` block."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the client at the end of a ``with`` block."""
        self.close()

    def close(self) -> None:
        """Close the client's connections. The client cannot send requests afterwards."""
        self._http.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json_body: object = None,
        options: _core.RequestOptions | None = None,
    ) -> ApiResponse[Any]:
        request = self._build_request(method, path, options, params=params, json_body=json_body)
        response, attempts = self._send(request, options)
        return _core.build_response(response, attempts)

    def _download(
        self,
        path: str,
        destination: Path | _core.SupportsWriteBytes,
        *,
        options: _core.RequestOptions | None = None,
    ) -> None:
        response, attempts = self._send(self._build_request("GET", path, options), options, stream=True)
        try:
            if isinstance(destination, Path):
                _save_body(response, destination)
            else:
                _write_body(response, destination)
        except httpx.RequestError as error:
            raise TransportError(str(error) or type(error).__name__, attempts=attempts) from error
        finally:
            response.close()

    def _build_request(
        self,
        method: str,
        path: str,
        options: _core.RequestOptions | None,
        *,
        params: Mapping[str, Any] | None = None,
        json_body: object = None,
    ) -> httpx.Request:
        timeout = (
            httpx.USE_CLIENT_DEFAULT
            if options is None or options.timeout is None
            else _core.timeout_config(options.timeout)
        )
        return self._http.build_request(method, path, params=params, json=json_body, timeout=timeout)

    def _send(
        self, request: httpx.Request, options: _core.RequestOptions | None, *, stream: bool = False
    ) -> tuple[httpx.Response, int]:
        max_retries = None if options is None else options.max_retries
        retries = self._max_retries if max_retries is None else _core.checked_max_retries(max_retries)
        attempts = 0
        while True:
            attempts += 1
            try:
                response = self._http.send(request, stream=stream)
                if not response.is_success:
                    response.read()
            except httpx.RequestError as error:
                if _core.is_retryable_transport_error(error) and attempts <= retries:
                    time.sleep(_core.backoff_delay(attempts))
                    continue
                raise TransportError(str(error) or type(error).__name__, attempts=attempts) from error
            if response.is_success:
                return response, attempts
            now = datetime.now(UTC)
            if attempts <= retries:
                delay = _core.retry_delay(response, attempts, now)
                if delay is not None:
                    time.sleep(delay)
                    continue
            raise _core.build_error(response, attempts, now)


def _write_body(response: httpx.Response, file: _core.SupportsWriteBytes) -> None:
    for chunk in response.iter_bytes():
        file.write(chunk)


def _save_body(response: httpx.Response, destination: Path) -> None:
    partial = destination.with_name(f"{destination.name}.{uuid.uuid4().hex}.part")
    created = False
    try:
        with partial.open("xb") as file:
            created = True
            _write_body(response, file)
        partial.replace(destination)
    except BaseException:
        if created:
            partial.unlink(missing_ok=True)
        raise
