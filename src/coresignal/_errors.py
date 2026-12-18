from collections.abc import Callable, Mapping
from typing import TypeVar

ErrorT = TypeVar("ErrorT", bound="CoresignalError")


def _restore_error(error_class: type[ErrorT], args: tuple[object, ...], state: dict[str, object]) -> ErrorT:
    error = error_class.__new__(error_class)
    error.args = args
    error.__dict__.update(state)
    return error


class CoresignalError(Exception):
    """Base class for every error from the API or the connection.

    Catch this to handle any API or connection failure in one place. A missing or invalid API key raises it too, when
    the client is created. An invalid argument raises ``ValueError`` instead, and IDs or a ``download`` destination of
    the wrong type raise ``TypeError``. Errors can be pickled, so they reach the caller unchanged from a worker process,
    for example one in a ``ProcessPoolExecutor``.
    """

    def __reduce__(self) -> tuple[Callable[..., "CoresignalError"], tuple[object, ...]]:
        """Describe the error for pickling, with all of its attributes."""
        return (_restore_error, (type(self), self.args, dict(self.__dict__)))


class APIStatusError(CoresignalError):
    """The API answered with an error status.

    The more specific subclasses below cover the statuses that need different handling. Any other error status
    raises this class itself.

    Attributes:
        message: The server's own error message, unchanged. When the response has none, the HTTP reason phrase.
        status_code: The HTTP status code.
        body: The response body, parsed from JSON when possible, otherwise the raw text, or ``None`` when empty.
        headers: The response headers, with lowercase names.
        attempts: How many times the request was sent, retries included.
        retry_after: Seconds the API asked to wait before trying again, from its ``Retry-After`` header, or
            ``None`` when it did not say. The API sends it with 429 responses and sometimes with 503.
        hint: What to do next, for a 401, 402, 403 or 429, such as checking the API key or getting more credits,
            or ``None`` for any other status. ``str(error)`` prints it after the server's message.
        correlation_id: The ID of the request, from the response's ``x-correlation-id`` header, or ``None`` when
            the response has none. Include it when you contact support about this call.
    """

    retry_after: float | None = None
    hint: str | None = None

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        body: object,
        headers: Mapping[str, str],
        attempts: int,
    ) -> None:
        """Create the error from the facts of the failed response.

        Args:
            message: The server's own error message, unchanged.
            status_code: The HTTP status code.
            body: The parsed response body.
            headers: The response headers, with lowercase names.
            attempts: How many times the request was sent, retries included.
        """
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.body = body
        self.headers = dict(headers)
        self.attempts = attempts
        self.correlation_id = self.headers.get("x-correlation-id")

    def __str__(self) -> str:
        """Return the status code followed by the server's message, and the hint when there is one."""
        text = f"{self.status_code} {self.message}"
        if self.hint is None:
            return text
        stop = "" if self.message.endswith((".", "!", "?")) else "."
        return f"{text}{stop} Hint: {self.hint}"


class RequestValidationError(APIStatusError):
    """The API rejected the request as invalid (400 or 422).

    Check the parameters: ``message`` and ``body`` say which ones the API did not accept.
    """


class AuthenticationError(APIStatusError):
    """The API key is missing, wrong, or not allowed to use this endpoint (401 or 403)."""


class PaymentRequiredError(APIStatusError):
    """The account does not have enough credits for this request (402)."""


class NotFoundError(APIStatusError):
    """The requested record or page does not exist (404)."""


class NoRecordsError(NotFoundError):
    """A Bulk Collect matched no records (404), so there is nothing to deliver.

    ``iter_bulk_collect_ids`` and ``iter_bulk_collect_es_dsl`` raise it when their request, or every one of their
    requests, matched no records. It is a ``NotFoundError``, so code that catches that catches it too. Any other 404,
    such as a file that cannot be downloaded, raises a plain ``NotFoundError``. ``client.data_requests`` raises a plain
    ``NotFoundError`` for a request that matched no records too, since the API answers the same 404 once 30 days have
    passed since a request.
    """


def no_records(error: NotFoundError) -> NoRecordsError:
    return _restore_error(NoRecordsError, error.args, vars(error))


class RateLimitError(APIStatusError):
    """Too many requests in a short time (429).

    The client already retried the request before raising this error, unless the API asked to wait longer than
    a minute. ``retry_after`` says how long the API asked to wait.
    """


class ServerError(APIStatusError):
    """The API failed to handle the request (5xx).

    Only 503 is retried automatically. A 500, 502 or 504 is raised at once.
    """


class TransportError(CoresignalError):
    """The request failed before a complete, readable response arrived.

    Causes include a refused connection, a timeout, a connection dropped after the request was sent, or a
    response body that could not be decoded. The original error is available as ``__cause__``. Only refused
    connections and connection timeouts are retried.

    Attributes:
        message: What went wrong.
        attempts: How many times the request was sent, retries included.
    """

    def __init__(self, message: str, *, attempts: int) -> None:
        """Create the error.

        Args:
            message: What went wrong.
            attempts: How many times the request was sent, retries included.
        """
        super().__init__(message)
        self.message = message
        self.attempts = attempts


class CreditLimitError(CoresignalError):
    """A run stopped because its next collect would have taken the credits it was charged over ``max_credits``.

    ``collect_many``, ``search_and_collect`` and ``search_filter_and_collect`` do not raise it: they return it as
    ``stopped_by``. The run stops before its next request, a search page or a collect, and does not send it.
    ``search_and_collect`` carries on from there with ``resume``, and ``collect_many`` lists the IDs it did not try in
    ``not_collected``.

    Attributes:
        message: What stopped the run.
        max_credits: The ``max_credits`` the run was given.
        credits_charged: The credits the run was charged, added up from the ``x-credits-charged`` header of its
            collects.
    """

    def __init__(self, *, max_credits: int, credits_charged: int) -> None:
        """Create the error.

        Args:
            max_credits: The ``max_credits`` the run was given.
            credits_charged: The credits the run was charged.
        """
        message = (
            f"The run stopped at max_credits={max_credits}: it was charged {credits_charged} credits, and the next "
            "collect would go over the limit."
        )
        super().__init__(message)
        self.message = message
        self.max_credits = max_credits
        self.credits_charged = credits_charged
