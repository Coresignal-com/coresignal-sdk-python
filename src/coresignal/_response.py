from collections.abc import Mapping
from dataclasses import dataclass
from typing import Generic, TypeVar

DataT = TypeVar("DataT")


@dataclass(frozen=True, slots=True)
class ApiResponse(Generic[DataT]):  # pylint: disable=too-many-instance-attributes
    """A successful API response: the data exactly as the API sent it, plus the facts from its headers.

    A header the API did not send gives ``None``.

    Attributes:
        data: The response body, unchanged.
        status_code: The HTTP status code.
        headers: All response headers, with lowercase names.
        attempts: How many times the request was sent, retries included.
        credits_remaining: Credits left on the account after this request.
        credits_charged: Credits this request deducted from the account, or ``None`` when the API did not send them.
            A request that is not charged, such as a search other than a preview, gives ``None``.
        total_results: How many results the query matched in total.
        total_pages: How many pages of results the query has in total.
        next_page_after: The cursor to pass to get the next page of results, or ``None`` on the last page.
        snapshot_token: The token that keeps paging on the same snapshot of results.
        correlation_id: The ID of this request, from the ``x-correlation-id`` header. Include it when you contact
            support about this call.
    """

    data: DataT
    status_code: int
    headers: Mapping[str, str]
    attempts: int
    credits_remaining: int | None
    credits_charged: int | None
    total_results: int | None
    total_pages: int | None
    next_page_after: str | None
    snapshot_token: str | None
    correlation_id: str | None = None
