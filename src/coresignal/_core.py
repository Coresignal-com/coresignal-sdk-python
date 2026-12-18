import contextlib
import json
import logging
import math
import operator
import random
import re
import sys
import time
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from email.utils import parsedate_to_datetime
from http import HTTPStatus
from pathlib import Path
from types import MappingProxyType
from typing import Any, Final, Protocol, SupportsIndex
from urllib.parse import quote

import httpx

from coresignal._errors import (
    APIStatusError,
    AuthenticationError,
    CoresignalError,
    NotFoundError,
    PaymentRequiredError,
    RateLimitError,
    RequestValidationError,
    ServerError,
)
from coresignal._response import ApiResponse
from coresignal._version import __version__

DEFAULT_BASE_URL: Final = "https://api.coresignal.com"
DEFAULT_TIMEOUT: Final = 60.0
CONNECT_TIMEOUT: Final = 10.0
DEFAULT_MAX_RETRIES: Final = 2
API_KEY_ENV_VAR: Final = "CORESIGNAL_API_KEY"
REQUEST_SOURCE: Final = "sdk_python"
FIRST_RETRY_DELAY: Final = 0.5
MAX_RETRY_DELAY: Final = 60.0
MAX_BACKOFF_DOUBLINGS: Final = 10
JITTER: Final = random.SystemRandom()
LOGGER: Final = logging.getLogger("coresignal")
COLLECTED_PROFILE: Final = re.compile(r"(/collect/)(?![0-9]+$).+$")
ATTEMPT_LINE: Final = "%s %s: %s in %.3f s, attempt %d%s%s"
RETRYABLE_STATUSES: Final = frozenset({HTTPStatus.TOO_MANY_REQUESTS, HTTPStatus.SERVICE_UNAVAILABLE})
MESSAGE_KEYS: Final = ("detail", "message", "Error", "error")
ERRORS_BY_STATUS: Final[Mapping[int, type[APIStatusError]]] = MappingProxyType(
    {
        HTTPStatus.BAD_REQUEST: RequestValidationError,
        HTTPStatus.UNAUTHORIZED: AuthenticationError,
        HTTPStatus.PAYMENT_REQUIRED: PaymentRequiredError,
        HTTPStatus.FORBIDDEN: AuthenticationError,
        HTTPStatus.NOT_FOUND: NotFoundError,
        HTTPStatus.UNPROCESSABLE_ENTITY: RequestValidationError,
        HTTPStatus.TOO_MANY_REQUESTS: RateLimitError,
    },
)
HINTS_BY_STATUS: Final[Mapping[int, str]] = MappingProxyType(
    {
        HTTPStatus.UNAUTHORIZED: f"Check that the API key passed to the client, or in {API_KEY_ENV_VAR}, is valid.",
        HTTPStatus.PAYMENT_REQUIRED: (
            "Discuss your credit needs with your account manager or explore available plans in the self-service "
            "platform."
        ),
        HTTPStatus.FORBIDDEN: "This API key cannot use this service. Check that you use the right team's API key.",
    },
)
BULK_COLLECT_PATH: Final = "/v2/data_requests/"
BULK_COLLECT_CREDITS_HINT: Final = (
    "Collect fewer records, with limit or fewer IDs, or discuss your credit needs with your account manager or "
    "explore available plans in the self-service platform."
)
AGENTIC_SEARCH_PATH: Final = "/asapi/v1/"
AGENTIC_SEARCH_CREDITS_HINT: Final = "Add more credits to continue."
RATE_LIMIT_HINT: Final = "The API limits requests per second per API key. {wait}"
INVALID_TIMEOUT: Final = "timeout must be greater than 0 seconds."
MISSING_API_KEY: Final = f"No API key: pass api_key or set the {API_KEY_ENV_VAR} environment variable."
INVALID_API_KEY: Final = (
    "The API key contains characters an HTTP header cannot carry, such as a space or a line break. "
    "Check where the key was read from."
)
API_KEY_PATTERN: Final = re.compile(r"[\x21-\x7e]+")
NO_CURSOR_VALUES: Final = frozenset({"", "None"})
INVALID_MAX_RETRIES: Final = "max_retries must be 0 or greater."
DOT_SEGMENT: Final = "A profile URL or shorthand name must not have a . or .. path segment."
EMPTY_PATH_SEGMENT: Final = "A profile URL or shorthand name must not be empty once its # fragment is removed."
WRAPPED_QUERY: Final = (
    'The query has a top-level "query" key: pass the query inside it, such as query["query"], not the whole request '
    'body. A "sort" in that body goes in the sort argument of the search functions.'
)
MAX_QUERY_BYTES: Final = 15_000
MIN_PLAIN_FLOAT: Final = 1e-5
MAX_PLAIN_FLOAT: Final = 1e16
QUERY_TOO_LONG: Final = (
    "The query is too long: {size:,} bytes as compact UTF-8 JSON, over {limit:,}. The API limits a query to {limit:,} "
    "characters, and a character outside ASCII counts as two to four."
)
QUERY_BY_IDS: Final = " To get records by their IDs, use collect_many, or bulk_collect_ids for a long list."
POST_QUERY_BY_IDS: Final = " To get posts by their IDs, use collect_many."
NULL_POST_FILTER: Final = "{key} is None, but a Posts filter does not take None: leave it out to search without it."
INVALID_REQUEST_ID: Final = "request_id must be the request ID a bulk collect function returned."
INVALID_FILE_NAME: Final = "file_name must be a name from data_request_files, without empty, . or .. path segments."


@dataclass(frozen=True, slots=True)
class RequestOptions:
    timeout: float | None = None
    max_retries: int | None = None


class SendRequest(Protocol):
    def __call__(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json_body: object = None,
        options: RequestOptions | None = None,
    ) -> ApiResponse[Any]: ...


class SupportsWriteBytes(Protocol):
    def write(self, data: bytes, /) -> object: ...


class DownloadFile(Protocol):
    def __call__(
        self, path: str, destination: Path | SupportsWriteBytes, *, options: RequestOptions | None = None
    ) -> None: ...


def query_params(**values: object) -> dict[str, object]:
    params: dict[str, object] = {}
    for name, value in values.items():
        if value is None:
            continue
        if isinstance(value, str):
            params[name] = [value]
        elif isinstance(value, Sequence):
            params[name] = list(value)
        else:
            params[name] = value
    return params


def json_object(values: Mapping[str, object]) -> dict[str, object]:
    return {name: value for name, value in values.items() if value is not None}


def text_or_none(value: str | None) -> str | None:
    return (value.strip() or None) if value is not None else None


def path_segment(value: int | str) -> str:
    text = str(value).partition("#")[0].strip()
    if not text:
        raise ValueError(EMPTY_PATH_SEGMENT)
    if any(part in {".", ".."} for part in text.split("/")):
        raise ValueError(DOT_SEGMENT)
    return quote(text, safe="/")


def positive_whole_number(value: SupportsIndex | str) -> int | None:
    number: int | None = None
    if isinstance(value, str):
        digits = value.strip()
        if digits.isascii() and digits.isdecimal():
            number = int(digits)
    elif not isinstance(value, bool):
        with contextlib.suppress(TypeError):
            number = operator.index(value)
    return number if number is not None and number >= 1 else None


def request_id_segment(request_id: str) -> str:
    try:
        return str(uuid.UUID(str(request_id).strip()))
    except ValueError:
        raise ValueError(INVALID_REQUEST_ID) from None


def file_name_segment(file_name: str) -> str:
    text = file_name.strip()
    if any(part in {"", ".", ".."} for part in text.split("/")):
        raise ValueError(INVALID_FILE_NAME)
    return quote(text, safe="/")


def checked_query(query: Mapping[str, Any]) -> dict[str, Any]:
    sent = dict(query)
    if "query" in sent:
        raise ValueError(WRAPPED_QUERY)
    return sent


def compact_size(value: object) -> int:
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return len(text.encode(errors="surrogatepass"))


def api_float(value: float) -> str:
    text = repr(value)
    if value == 0 or MIN_PLAIN_FLOAT <= abs(value) < MAX_PLAIN_FLOAT:
        plain = format(Decimal(text), "f")
        return plain if "." in plain else f"{plain}.0"
    mantissa, _, exponent = text.partition("e")
    return f"{mantissa}e{exponent[0]}{int(exponent[1:])}"


def float_size_difference(value: object) -> int:
    if isinstance(value, float):
        return len(api_float(value)) - len(repr(value)) if math.isfinite(value) else 0
    if isinstance(value, dict):
        return sum(float_size_difference(item) for item in value.values())
    if isinstance(value, list):
        return sum(float_size_difference(item) for item in value)
    return 0


def id_list_size(value: object) -> int:
    if isinstance(value, dict):
        terms = value.get("terms")
        own = compact_size(terms["id"]) if isinstance(terms, dict) and "id" in terms else 0
        return own + sum(id_list_size(item) for item in value.values())
    if isinstance(value, list):
        return sum(id_list_size(item) for item in value)
    return 0


def searched_query(query: Mapping[str, Any], by_ids: str = QUERY_BY_IDS) -> dict[str, Any]:
    sent = checked_query(query)
    parsed = json.loads(json.dumps(sent, ensure_ascii=False))
    size = compact_size(parsed) + float_size_difference(parsed)
    if size > MAX_QUERY_BYTES:
        message = QUERY_TOO_LONG.format(size=size, limit=MAX_QUERY_BYTES)
        if id_list_size(parsed) * 2 > size:
            message += by_ids
        raise ValueError(message)
    return sent


def es_dsl_body(query: Mapping[str, Any], sort: Sequence[str] | None) -> dict[str, object]:
    body: dict[str, object] = {"query": checked_query(query)}
    if sort is not None:
        body["sort"] = [sort] if isinstance(sort, str) else list(sort)
    return body


def search_body(query: Mapping[str, Any], sort: Sequence[str] | None, by_ids: str = QUERY_BY_IDS) -> dict[str, object]:
    return es_dsl_body(searched_query(query, by_ids), sort)


def post_filters(filters: Mapping[str, object]) -> dict[str, object]:
    for key, value in filters.items():
        if value is None:
            raise ValueError(NULL_POST_FILTER.format(key=key))
    return dict(filters)


def timeout_config(seconds: float) -> httpx.Timeout:
    if seconds <= 0:
        raise ValueError(INVALID_TIMEOUT)
    return httpx.Timeout(seconds, connect=min(seconds, CONNECT_TIMEOUT))


def checked_api_key(api_key: str | None) -> str:
    key = (api_key or "").strip()
    if not key:
        raise CoresignalError(MISSING_API_KEY)
    if not API_KEY_PATTERN.fullmatch(key):
        raise CoresignalError(INVALID_API_KEY)
    return key


def checked_max_retries(max_retries: int) -> int:
    if max_retries < 0:
        raise ValueError(INVALID_MAX_RETRIES)
    return max_retries


def user_agent() -> str:
    return f"coresignal-sdk-python/{__version__} python/{sys.version_info.major}.{sys.version_info.minor}"


def request_headers(api_key: str) -> dict[str, str]:
    return {
        "apikey": api_key,
        "x-request-source": REQUEST_SOURCE,
        "User-Agent": user_agent(),
        "Accept": "application/json",
    }


def lowercase_headers(headers: Mapping[str, str]) -> dict[str, str]:
    return {name.lower(): value for name, value in headers.items()}


def parse_body(content: bytes) -> object:
    if not content:
        return None
    text = content.decode("utf-8", errors="replace")
    try:
        return json.loads(text)
    except ValueError:
        return text


def int_header(headers: Mapping[str, str], name: str) -> int | None:
    value = headers.get(name)
    if value is None:
        return None
    try:
        return int(value.strip())
    except ValueError:
        return None


def cursor_header(headers: Mapping[str, str], name: str) -> str | None:
    value = headers.get(name)
    if value is None:
        return None
    value = value.strip()
    return None if value in NO_CURSOR_VALUES else value


def build_response(response: httpx.Response, attempts: int) -> ApiResponse[object]:
    lowered = lowercase_headers(response.headers)
    return ApiResponse(
        data=parse_body(response.content),
        status_code=response.status_code,
        headers=lowered,
        attempts=attempts,
        credits_remaining=int_header(lowered, "x-credits-remaining"),
        credits_charged=int_header(lowered, "x-credits-charged"),
        total_results=int_header(lowered, "x-total-results"),
        total_pages=int_header(lowered, "x-total-pages"),
        next_page_after=cursor_header(lowered, "x-next-page-after"),
        snapshot_token=lowered.get("x-snapshot-token"),
        correlation_id=lowered.get("x-correlation-id"),
    )


def server_message(body: object, reason: str, status_code: int) -> str:
    if isinstance(body, dict):
        for key in MESSAGE_KEYS:
            value = body.get(key)
            if isinstance(value, str) and value:
                return value
            if value:
                return json.dumps(value, ensure_ascii=False)
    if isinstance(body, str) and body.strip():
        return body.strip()
    return reason or f"HTTP {status_code}"


def retry_after_seconds(headers: Mapping[str, str], now: datetime) -> float | None:
    value = lowercase_headers(headers).get("retry-after")
    if value is None:
        return None
    try:
        seconds = float(value.strip())
    except ValueError:
        try:
            moment = parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        seconds = (moment - now).total_seconds()
    if not math.isfinite(seconds):
        return None
    return max(seconds, 0.0)


def backoff_delay(attempts: int) -> float:
    doublings = min(attempts - 1, MAX_BACKOFF_DOUBLINGS)
    delay = min(FIRST_RETRY_DELAY * 2.0**doublings, MAX_RETRY_DELAY)
    return JITTER.uniform(delay / 2, delay)


def retry_delay(response: httpx.Response, attempts: int, now: datetime) -> float | None:
    if response.status_code not in RETRYABLE_STATUSES:
        return None
    retry_after = retry_after_seconds(response.headers, now)
    if retry_after is None:
        return backoff_delay(attempts)
    return retry_after if retry_after <= MAX_RETRY_DELAY else None


def log_attempt(
    request: httpx.Request, attempt: int, started: float, outcome: httpx.Response | str, retry_in: float | None
) -> None:
    if not LOGGER.isEnabledFor(logging.DEBUG):
        return
    duration = time.monotonic() - started
    path = COLLECTED_PROFILE.sub(r"\1<profile>", request.url.raw_path.partition(b"?")[0].decode("ascii"))
    response = outcome if isinstance(outcome, httpx.Response) else None
    status_code = None if response is None else response.status_code
    error = outcome if isinstance(outcome, str) else None
    correlation_id = None if response is None else response.headers.get("x-correlation-id")
    named = "" if correlation_id is None else f", correlation ID {correlation_id}"
    wait = "" if retry_in is None else f", retrying in {retry_in:g} s"
    args = (request.method, path, error if status_code is None else status_code, duration, attempt, named, wait)
    fields = {
        "method": request.method,
        "path": path,
        "attempt": attempt,
        "status_code": status_code,
        "duration": duration,
        "retry_in": retry_in,
        "error": error,
        "correlation_id": correlation_id,
    }
    with contextlib.suppress(Exception):
        try:
            LOGGER.debug(ATTEMPT_LINE, *args, extra=fields)
        except KeyError:
            LOGGER.debug(ATTEMPT_LINE, *args)


def is_retryable_transport_error(error: httpx.RequestError) -> bool:
    return isinstance(error, (httpx.ConnectError, httpx.ConnectTimeout))


def build_error(response: httpx.Response, attempts: int, now: datetime) -> APIStatusError:
    status_code = response.status_code
    lowered = lowercase_headers(response.headers)
    body = parse_body(response.content)
    fallback = ServerError if status_code >= HTTPStatus.INTERNAL_SERVER_ERROR else APIStatusError
    error_class = ERRORS_BY_STATUS.get(status_code, fallback)
    error = error_class(
        server_message(body, response.reason_phrase, status_code),
        status_code=status_code,
        body=body,
        headers=lowered,
        attempts=attempts,
    )
    error.retry_after = retry_after_seconds(lowered, now)
    error.hint = error_hint(status_code, error.retry_after, request_path(response))
    return error


def request_path(response: httpx.Response) -> str:
    try:
        return response.request.url.path
    except RuntimeError:
        return ""


def error_hint(status_code: int, retry_after: float | None, path: str) -> str | None:
    if status_code == HTTPStatus.TOO_MANY_REQUESTS:
        return RATE_LIMIT_HINT.format(wait=wait_advice(retry_after))
    if status_code == HTTPStatus.PAYMENT_REQUIRED and BULK_COLLECT_PATH in path:
        return BULK_COLLECT_CREDITS_HINT
    if status_code == HTTPStatus.PAYMENT_REQUIRED and AGENTIC_SEARCH_PATH in path:
        return AGENTIC_SEARCH_CREDITS_HINT
    return HINTS_BY_STATUS.get(status_code)


def wait_advice(retry_after: float | None) -> str:
    if not retry_after:
        return "Wait and retry later."
    seconds = math.ceil(retry_after)
    return f"Wait {seconds} second{'' if seconds == 1 else 's'} and retry."
