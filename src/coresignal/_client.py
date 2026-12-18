import contextlib
import os
import time
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Any, Final, Self

import httpx

from coresignal import _core
from coresignal._agentic_search import AgenticSearch
from coresignal._company_multi_source import CompanyMultiSource
from coresignal._company_post import CompanyPost
from coresignal._data_requests import DataRequests
from coresignal._employee_multi_source import EmployeeMultiSource
from coresignal._employee_post import EmployeePost
from coresignal._errors import TransportError
from coresignal._job_multi_source import JobMultiSource
from coresignal._response import ApiResponse

CLIENT_CLOSED: Final = "Cannot send a request, as the client has been closed."


class Coresignal:  # pylint: disable=too-many-instance-attributes
    """Client for the Coresignal API.

    Create one client and reuse it for all requests: it keeps a pool of open connections. Close it with
    ``close()`` when you are done, or use it as a context manager.

    Every request identifies the SDK to the API. A request is retried automatically only when it cannot have
    run: a 429 or 503 response, a refused connection or a connection timeout. Any other failure is raised at
    once, so your code decides whether to send the request again.

    Each attempt at a request writes one line to the ``coresignal`` logger at the ``DEBUG`` level, with its method,
    its path without the query string, the status or the failure, how long it took, the attempt number and the wait
    before the next attempt. The SDK adds no handler to that logger, and a line never holds the API key or a body.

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
        http_client: httpx.Client | None = None,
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
            http_client: An ``httpx.Client`` that sends the requests, for example one that goes through a proxy.
                The client still sends its own URL, API key, identifying headers and timeout with every request,
                and never follows a redirect, so the API key never goes to another host. The defaults set on the
                ``httpx.Client``, such as its headers, query parameters, cookies and auth, are sent too. Where both
                set the same header or query parameter, the client's own value is sent. ``close`` leaves this
                ``httpx.Client`` open: close it yourself.

        Raises:
            CoresignalError: When no API key is passed and ``CORESIGNAL_API_KEY`` is not set, or the key contains
                characters an HTTP header cannot carry. The message never includes the key.
            ValueError: When ``timeout`` is not positive or ``max_retries`` is negative.
        """
        key = _core.checked_api_key(api_key if api_key is not None else os.environ.get(_core.API_KEY_ENV_VAR))
        self._max_retries = _core.checked_max_retries(max_retries)
        self._headers = _core.request_headers(key)
        self._timeout = _core.timeout_config(timeout)
        self._http = httpx.Client(base_url=base_url, headers=self._headers, timeout=self._timeout)
        self._sender = self._http if http_client is None else http_client
        data_requests = DataRequests(self._request, self._download)
        self.company_multi_source = CompanyMultiSource(self._request, data_requests)
        """Multi-source company data: collect, enrich and search."""
        self.employee_multi_source = EmployeeMultiSource(self._request, data_requests)
        """Multi-source employee data: collect, enrich and search."""
        self.job_multi_source = JobMultiSource(self._request, data_requests)
        """Multi-source job data: collect and search."""
        self.company_post = CompanyPost(self._request)
        """Company posts: collect and search."""
        self.employee_post = EmployeePost(self._request)
        """Employee posts: collect and search."""
        self.data_requests = data_requests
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
        """Close the client's connections. The client cannot send requests afterwards.

        An ``http_client`` passed to the client stays open.
        """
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
        response, attempts, _ = self._send(request, options)
        return _core.build_response(response, attempts)

    def _download(
        self,
        path: str,
        destination: Path | _core.SupportsWriteBytes,
        *,
        options: _core.RequestOptions | None = None,
    ) -> None:
        request = self._build_request("GET", path, options)
        response, attempts, started = self._send(request, options, stream=True)
        try:
            if isinstance(destination, Path):
                _save_body(response, destination)
            else:
                _write_body(response, destination)
        except httpx.RequestError as error:
            message = str(error) or type(error).__name__
            _core.log_attempt(request, attempts, started, message, None)
            raise TransportError(message, attempts=attempts) from error
        except BaseException:
            _core.log_attempt(request, attempts, started, response, None)
            raise
        else:
            _core.log_attempt(request, attempts, started, response, None)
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
        if self._http.is_closed:
            raise RuntimeError(CLIENT_CLOSED)
        timeout = self._timeout if options is None or options.timeout is None else _core.timeout_config(options.timeout)
        request = self._http.build_request(method, path, params=params, json=json_body, timeout=timeout)
        if self._sender is self._http:
            return request
        return self._sender.build_request(
            method, request.url, params=request.url.params, json=json_body, headers=self._headers, timeout=timeout
        )

    def _send(
        self, request: httpx.Request, options: _core.RequestOptions | None, *, stream: bool = False
    ) -> tuple[httpx.Response, int, float]:
        max_retries = None if options is None else options.max_retries
        retries = self._max_retries if max_retries is None else _core.checked_max_retries(max_retries)
        attempts = 0
        while True:
            attempts += 1
            started = time.monotonic()
            try:
                response = self._sender.send(request, stream=stream, follow_redirects=False)
                if not response.is_success:
                    response.read()
            except httpx.RequestError as error:
                message = str(error) or type(error).__name__
                if _core.is_retryable_transport_error(error) and attempts <= retries:
                    delay = _core.backoff_delay(attempts)
                    _core.log_attempt(request, attempts, started, message, delay)
                    time.sleep(delay)
                    continue
                _core.log_attempt(request, attempts, started, message, None)
                raise TransportError(message, attempts=attempts) from error
            if response.is_success:
                if not stream:
                    _core.log_attempt(request, attempts, started, response, None)
                return response, attempts, started
            now = datetime.now(UTC)
            retry_in = _core.retry_delay(response, attempts, now) if attempts <= retries else None
            _core.log_attempt(request, attempts, started, response, retry_in)
            if retry_in is not None:
                time.sleep(retry_in)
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
            try:
                _write_body(response, file)
            except BaseException:
                with contextlib.suppress(OSError):
                    file.close()
                raise
        partial.replace(destination)
    except BaseException:
        if created:
            with contextlib.suppress(OSError):
                partial.unlink(missing_ok=True)
        raise
