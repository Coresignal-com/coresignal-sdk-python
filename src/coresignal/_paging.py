import copy
import dataclasses
import time
from collections import deque
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any, Final, Generic, Protocol, TypeVar

import httpx

from coresignal._core import is_retryable_transport_error
from coresignal._errors import (
    AuthenticationError,
    CoresignalError,
    CreditLimitError,
    PaymentRequiredError,
    RateLimitError,
    RequestValidationError,
    ServerError,
    TransportError,
)
from coresignal._response import ApiResponse

IdT = TypeVar("IdT")
IdT_co = TypeVar("IdT_co", covariant=True)
ItemT = TypeVar("ItemT")
PageT = TypeVar("PageT")
RecordT = TypeVar("RecordT")

PREVIEW_LAST_PAGE: Final = 50
INVALID_MAX_PAGES: Final = f"max_pages must be from 1 to {PREVIEW_LAST_PAGE}."
SINGLE_STRING_IDS: Final = "Pass the IDs as a list or another collection, not as one string."
MAPPING_IDS: Final = (
    "Pass the IDs as a list or another collection, not as a mapping. For a semantic search page, pass "
    'page.data["results"].'
)
STOPPING_ERRORS: Final = (AuthenticationError, PaymentRequiredError, RateLimitError)
MAX_SERVER_ERRORS_IN_A_ROW: Final = 3
DEFAULT_REQUESTS_PER_SECOND: Final = 5.0
SEARCH_PAGE_LIMIT: Final = 1000
SORT_IN_QUERY: Final = "The query has its own sort. Pass the sort as the sort argument instead."
INVALID_SORT: Final = 'sort must be one field name, such as "_score" or "id".'
INVALID_MAX_RECORDS: Final = "max_records must be 1 or greater."
INVALID_MAX_CREDITS: Final = "max_credits must be 1 or greater."
INVALID_REQUESTS_PER_SECOND: Final = "requests_per_second must be greater than 0."
INVALID_PENDING_POST_ID: Final = "resume.pending holds {value!r}, which is not a post ID."
PENDING_AS_ONE_STRING: Final = "resume.pending is one string. Give the pending post IDs as a tuple, such as (post_id,)."
RESUME_MISMATCH: Final = (
    "resume comes from another search. Pass the query or filters and the sort of the run it came from."
)

FetchAfter = Callable[[str | int | None], ApiResponse[PageT]]
FetchPreviewPage = Callable[[int, bool | None, str | None], ApiResponse[list[ItemT]]]
SearchPage = Callable[[str | int | None, int], ApiResponse[list[IdT]]]


@dataclass(frozen=True, slots=True)
class CollectManyResult(Generic[IdT, RecordT]):
    """What ``collect_many`` got for the IDs it was given.

    Attributes:
        records: The record of each collected ID, in the order the IDs were given.
        errors: The error of each ID that failed, such as a ``NotFoundError`` or a ``ValueError`` for an ID that
            ``collect`` does not accept.
        not_collected: The IDs that were not tried because the run stopped, in the order they were given. The IDs
            whose errors stopped it are in ``errors``.
        stopped_by: The error that stopped the run: a ``PaymentRequiredError``, an ``AuthenticationError``, a
            ``RateLimitError`` or the third ``ServerError`` in a row, which ``errors`` lists too, or a
            ``CreditLimitError`` when the next collect would have gone over ``max_credits``. ``None`` when the run
            tried every ID.
    """

    records: dict[IdT, RecordT]
    errors: dict[IdT, CoresignalError | ValueError]
    not_collected: list[IdT]
    stopped_by: CoresignalError | None = None


@dataclass(frozen=True, slots=True)
class SearchAndCollectResume:
    """Where a ``search_and_collect`` run stopped. Pass it back as ``resume`` to carry on from there.

    Attributes:
        query: The query or the filters of the run. A resumed run must use the same ones.
        sort: The field the run sorted by. A resumed run must use the same sort.
        after: The cursor of the next search page, or ``None`` when no page is left or none was fetched yet.
        more_pages: Whether the search has pages left to fetch.
        pending: The IDs the search found that were not collected yet, in search order.
        total_results: How many records the query matched, from the last search page.
    """

    query: Mapping[str, Any]
    sort: str
    after: str | int | None
    more_pages: bool
    pending: tuple[int, ...]
    total_results: int | None


@dataclass(frozen=True, slots=True)
class SearchAndCollectResult(Generic[RecordT]):
    """What ``search_and_collect`` got: the records in the order of the sort, and where to carry on.

    Attributes:
        records: The record of each collected ID, in the order of the sort.
        errors: The error of each ID whose record could not be collected, such as a ``NotFoundError`` for a record
            removed since the search. These do not count toward ``max_records``.
        total_results: How many records the query matched in all, or ``None`` when no search page came back.
        credits_used: The credits this run used: the balance the API reported before its first request minus the
            balance after its last one. ``None`` when the API sent no balance. Other requests made with the same API
            key at the same time are counted too.
        stopped_by: The error that stopped the run before ``max_records``: a ``PaymentRequiredError``, an
            ``AuthenticationError``, a ``RateLimitError``, a ``TransportError``, a ``RequestValidationError``, the
            third ``ServerError`` in a row, an error from a search request, or a ``CreditLimitError`` when the next
            collect would have gone over ``max_credits``. ``None`` when the run was not stopped.
        resume: Pass it as ``resume`` to carry on from where this run stopped, after an error or to collect more
            than ``max_records``. ``None`` when every match was tried.
    """

    records: dict[int, RecordT]
    errors: dict[int, CoresignalError]
    total_results: int | None
    credits_used: int | None
    stopped_by: CoresignalError | None
    resume: SearchAndCollectResume | None


@dataclass(frozen=True, slots=True)
class PostSearchAndCollectResume:
    """Where a Posts ``search_and_collect`` run stopped. Pass it back as ``resume`` to carry on from there.

    It is ``SearchAndCollectResume`` with the post IDs as the strings the Posts searches return.

    Attributes:
        query: The query or the filters of the run. A resumed run must use the same ones.
        sort: The field the run sorted by. A resumed run must use the same sort.
        after: The cursor of the next search page, or ``None`` when no page is left or none was fetched yet.
        more_pages: Whether the search has pages left to fetch.
        pending: The post IDs the search found that were not collected yet, in search order.
        total_results: How many posts the query matched, from the last search page.
    """

    query: Mapping[str, Any]
    sort: str
    after: str | int | None
    more_pages: bool
    pending: tuple[str, ...]
    total_results: int | None


@dataclass(frozen=True, slots=True)
class PostSearchAndCollectResult(Generic[RecordT]):
    """What a Posts ``search_and_collect`` got: the posts in the order of the sort, and where to carry on.

    It is ``SearchAndCollectResult`` with the post IDs as the strings the Posts searches return.

    Attributes:
        records: The post of each collected ID, in the order of the sort.
        errors: The error of each ID whose post could not be collected, such as a ``NotFoundError`` for a post
            removed since the search. These do not count toward ``max_records``.
        total_results: How many posts the query matched in all, or ``None`` when no search page came back.
        credits_used: The credits this run used: the balance the API reported before its first request minus the
            balance after its last one. ``None`` when the API sent no balance. Other requests made with the same API
            key at the same time are counted too.
        stopped_by: The error that stopped the run before ``max_records``: a ``PaymentRequiredError``, an
            ``AuthenticationError``, a ``RateLimitError``, a ``TransportError``, a ``RequestValidationError``, the
            third ``ServerError`` in a row, an error from a search request, or a ``CreditLimitError`` when the next
            collect would have gone over ``max_credits``. ``None`` when the run was not stopped.
        resume: Pass it as ``resume`` to carry on from where this run stopped, after an error or to collect more
            than ``max_records``. ``None`` when every match was tried.
    """

    records: dict[str, RecordT]
    errors: dict[str, CoresignalError]
    total_results: int | None
    credits_used: int | None
    stopped_by: CoresignalError | None
    resume: PostSearchAndCollectResume | None


class Paginator(Generic[ItemT, PageT]):
    """Search results, fetched page by page as they are needed.

    Loop over it for each result, or over ``pages()`` for each page's full ``ApiResponse``, with its headers. A
    search paginator starts again from the first page on every loop and sends its requests again. A preview
    paginator fetches each page only once and reuses it in later loops; when a page request fails, the error is
    raised and the next loop asks for that page again.
    """

    def __init__(
        self,
        pages: Callable[[], Iterator[ApiResponse[PageT]]],
        items: Callable[[PageT], list[ItemT]],
        *,
        reuse_pages: bool = False,
    ) -> None:
        """Create the paginator. The search functions do this; you do not need to.

        Args:
            pages: Starts a new run over the pages.
            items: Takes the results out of one page's data.
            reuse_pages: Fetch each page once and give the same pages to every later loop.
        """
        self._start = pages
        self._items = items
        self._fetched: list[ApiResponse[PageT]] | None = [] if reuse_pages else None
        self._source: Iterator[ApiResponse[PageT]] | None = None

    def __iter__(self) -> Iterator[ItemT]:
        """Go through every result, page by page."""
        for page in self.pages():
            yield from self._items(page.data)

    def pages(self) -> Iterator[ApiResponse[PageT]]:
        """Go through every page's full response: its data and its headers, such as ``total_results``.

        Returns:
            An iterator over the pages. Each request is sent when the loop needs the next page.
        """
        if self._fetched is None:
            return self._start()
        return self._reused_pages(self._fetched)

    def _reused_pages(self, fetched: list[ApiResponse[PageT]]) -> Iterator[ApiResponse[PageT]]:
        position = 0
        while True:
            if position == len(fetched):
                if self._source is None:
                    self._source = self._start()
                succeeded = False
                try:
                    page = next(self._source, None)
                    succeeded = True
                finally:
                    if not succeeded:
                        self._source = None
                if page is None:
                    return
                fetched.append(page)
            yield fetched[position]
            position += 1


def iter_after(
    fetch: FetchAfter[PageT], items: Callable[[PageT], list[ItemT]], after: str | int | None
) -> Paginator[ItemT, PageT]:
    return Paginator(lambda: _after_pages(fetch, items, after), items)


def _after_pages(
    fetch: FetchAfter[PageT], items: Callable[[PageT], list[ItemT]], after: str | int | None
) -> Iterator[ApiResponse[PageT]]:
    cursor = after
    while True:
        page = fetch(cursor)
        yield page
        if page.next_page_after is None or not items(page.data) or page.next_page_after == cursor:
            return
        cursor = page.next_page_after


def iter_preview(fetch: FetchPreviewPage[ItemT], max_pages: int | None) -> Paginator[ItemT, list[ItemT]]:
    if max_pages is not None and not 1 <= max_pages <= PREVIEW_LAST_PAGE:
        raise ValueError(INVALID_MAX_PAGES)
    run = _PreviewRun(fetch, max_pages or PREVIEW_LAST_PAGE)
    return Paginator(lambda: _preview_pages(run), lambda results: results, reuse_pages=True)


class _PreviewRun(Generic[ItemT]):
    def __init__(self, fetch: FetchPreviewPage[ItemT], last_page: int) -> None:
        self._fetch = fetch
        self._last_page = last_page
        self._page_number = 1
        self._snapshot_token: str | None = None
        self._seen = 0
        self._done = False

    def next_page(self) -> ApiResponse[list[ItemT]] | None:
        if self._done:
            return None
        first = self._page_number == 1
        snapshot = True if first and self._last_page > 1 else None
        page = self._fetch(self._page_number, snapshot, None if first else self._snapshot_token)
        if first:
            self._snapshot_token = page.snapshot_token
        self._seen += len(page.data)
        self._page_number += 1
        self._done = (
            not page.data
            or (page.total_results is not None and self._seen >= page.total_results)
            or self._page_number > self._last_page
        )
        return page


def _preview_pages(run: _PreviewRun[ItemT]) -> Iterator[ApiResponse[list[ItemT]]]:
    while (page := run.next_page()) is not None:
        yield page


def collect_many(
    collect: Callable[[IdT], ApiResponse[RecordT]],
    ids: Iterable[IdT],
    key: Callable[[IdT], object],
    *,
    max_credits: int | None = None,
) -> CollectManyResult[IdT, RecordT]:
    if isinstance(ids, str | bytes):
        raise TypeError(SINGLE_STRING_IDS)
    if isinstance(ids, Mapping):
        raise TypeError(MAPPING_IDS)
    limit = _CreditLimit(max_credits)
    records: dict[IdT, RecordT] = {}
    errors: dict[IdT, CoresignalError | ValueError] = {}
    pending = _ids_to_collect(ids, key, errors)
    server_errors_in_a_row = 0
    for position, record_id in enumerate(pending):
        reached = limit.reached()
        if reached is not None:
            return CollectManyResult(records, errors, pending[position:], reached)
        try:
            response = collect(record_id)
        except STOPPING_ERRORS as error:
            errors[record_id] = error
            return CollectManyResult(records, errors, pending[position + 1 :], error)
        except ServerError as error:
            errors[record_id] = error
            server_errors_in_a_row += 1
            if server_errors_in_a_row == MAX_SERVER_ERRORS_IN_A_ROW:
                return CollectManyResult(records, errors, pending[position + 1 :], error)
            continue
        except CoresignalError as error:
            errors[record_id] = error
        else:
            limit.observe(response)
            records[record_id] = response.data
        server_errors_in_a_row = 0
    return CollectManyResult(records, errors, [])


def _ids_to_collect(
    ids: Iterable[IdT], key: Callable[[IdT], object], errors: dict[IdT, CoresignalError | ValueError]
) -> list[IdT]:
    pending: list[IdT] = []
    seen: set[object] = set()
    for record_id in ids:
        try:
            request_key = key(record_id)
        except ValueError as error:
            errors.setdefault(record_id, error)
            continue
        if request_key not in seen:
            seen.add(request_key)
            pending.append(record_id)
    return pending


def search_and_collect(  # noqa: PLR0913  # pylint: disable=too-many-arguments
    search: SearchPage[int],
    collect: Callable[[int], ApiResponse[RecordT]],
    *,
    query: Mapping[str, Any],
    sort: str,
    max_records: int,
    requests_per_second: float,
    resume: SearchAndCollectResume | None,
    max_credits: int | None = None,
) -> SearchAndCollectResult[RecordT]:
    run = finished_run(
        search,
        collect,
        query=query,
        sort=sort,
        max_records=max_records,
        requests_per_second=requests_per_second,
        resume=resume,
        max_credits=max_credits,
    )
    return SearchAndCollectResult(
        records=run.records,
        errors=run.errors,
        total_results=run.total_results,
        credits_used=run.credits.used,
        stopped_by=run.stopped_by,
        resume=SearchAndCollectResume(
            query=copy.deepcopy(dict(query)),
            sort=sort,
            after=run.after,
            more_pages=run.more_pages,
            pending=tuple(run.pending),
            total_results=run.total_results,
        )
        if run.more_left
        else None,
    )


def search_and_collect_posts(  # noqa: PLR0913  # pylint: disable=too-many-arguments
    search: SearchPage[str],
    collect: Callable[[str], ApiResponse[RecordT]],
    *,
    query: Mapping[str, Any],
    sort: str,
    max_records: int,
    requests_per_second: float,
    resume: PostSearchAndCollectResume | None,
    max_credits: int | None = None,
) -> PostSearchAndCollectResult[RecordT]:
    run = finished_run(
        search,
        collect,
        query=query,
        sort=sort,
        max_records=max_records,
        requests_per_second=requests_per_second,
        resume=resume,
        max_credits=max_credits,
    )
    return PostSearchAndCollectResult(
        records=run.records,
        errors=run.errors,
        total_results=run.total_results,
        credits_used=run.credits.used,
        stopped_by=run.stopped_by,
        resume=PostSearchAndCollectResume(
            query=copy.deepcopy(dict(query)),
            sort=sort,
            after=run.after,
            more_pages=run.more_pages,
            pending=tuple(run.pending),
            total_results=run.total_results,
        )
        if run.more_left
        else None,
    )


def checked_post_resume(
    resume: PostSearchAndCollectResume | None, checked_id: Callable[[Any], int]
) -> PostSearchAndCollectResume | None:
    if resume is None:
        return None
    if isinstance(resume.pending, str | bytes):
        raise TypeError(PENDING_AS_ONE_STRING)
    pending: list[str] = []
    for post_id in resume.pending:
        try:
            pending.append(str(checked_id(post_id)))
        except (TypeError, ValueError) as error:
            raise ValueError(INVALID_PENDING_POST_ID.format(value=post_id)) from error
    return dataclasses.replace(resume, pending=tuple(pending))


def finished_run(  # noqa: PLR0913  # pylint: disable=too-many-arguments
    search: SearchPage[IdT],
    collect: Callable[[IdT], ApiResponse[RecordT]],
    *,
    query: Mapping[str, Any],
    sort: str,
    max_records: int,
    requests_per_second: float,
    resume: "_ResumePoint[IdT] | None",
    max_credits: int | None = None,
) -> "_SearchAndCollectRun[IdT, RecordT]":
    checked_sort(query, sort)
    if max_records < 1:
        raise ValueError(INVALID_MAX_RECORDS)
    if not requests_per_second > 0:
        raise ValueError(INVALID_REQUESTS_PER_SECOND)
    if resume is not None and (dict(resume.query) != dict(query) or resume.sort != sort):
        raise ValueError(RESUME_MISMATCH)
    run: _SearchAndCollectRun[IdT, RecordT] = _SearchAndCollectRun(
        search, collect, _Pacer(requests_per_second), _CreditLimit(max_credits)
    )
    if resume is not None:
        run.carry_on(
            after=resume.after,
            more_pages=resume.more_pages,
            pending=resume.pending,
            total_results=resume.total_results,
        )
    run.run(max_records, min(max_records, SEARCH_PAGE_LIMIT))
    return run


def checked_sort(query: Mapping[str, Any], sort: str) -> None:
    if "sort" in query:
        raise ValueError(SORT_IN_QUERY)
    if not isinstance(sort, str) or not sort.strip():
        raise ValueError(INVALID_SORT)


def never_reached_the_api(error: TransportError) -> bool:
    cause = error.__cause__
    return isinstance(cause, httpx.RequestError) and is_retryable_transport_error(cause)


class _ResumePoint(Protocol[IdT_co]):
    @property
    def query(self) -> Mapping[str, Any]: ...

    @property
    def sort(self) -> str: ...

    @property
    def after(self) -> str | int | None: ...

    @property
    def more_pages(self) -> bool: ...

    @property
    def pending(self) -> tuple[IdT_co, ...]: ...

    @property
    def total_results(self) -> int | None: ...


class _Pacer:
    def __init__(self, per_second: float) -> None:
        self._interval = 1.0 / per_second
        self._next_at: float | None = None

    def wait(self) -> None:
        now = time.monotonic()
        if self._next_at is not None and now < self._next_at:
            time.sleep(self._next_at - now)
            now = self._next_at
        self._next_at = now + self._interval


class _CreditsUsed:
    def __init__(self) -> None:
        self._before: int | None = None
        self._after: int | None = None

    def observe(self, response: ApiResponse[Any]) -> None:
        if response.credits_remaining is None:
            return
        if self._before is None:
            self._before = response.credits_remaining + (response.credits_charged or 0)
        self._after = response.credits_remaining

    @property
    def used(self) -> int | None:
        if self._before is None or self._after is None:
            return None
        return self._before - self._after


class _CreditLimit:
    def __init__(self, max_credits: int | None) -> None:
        if max_credits is not None and max_credits < 1:
            raise ValueError(INVALID_MAX_CREDITS)
        self._max_credits = max_credits
        self._charged = 0
        self._last_collect = 0

    def observe(self, collected: ApiResponse[Any]) -> None:
        if collected.credits_charged is None:
            return
        self._charged += collected.credits_charged
        self._last_collect = collected.credits_charged

    def reached(self) -> CreditLimitError | None:
        if self._max_credits is None or self._charged + self._last_collect <= self._max_credits:
            return None
        return CreditLimitError(max_credits=self._max_credits, credits_charged=self._charged)


class _SearchAndCollectRun(Generic[IdT, RecordT]):  # pylint: disable=too-many-instance-attributes
    def __init__(
        self,
        search: SearchPage[IdT],
        collect: Callable[[IdT], ApiResponse[RecordT]],
        pacer: _Pacer,
        limit: _CreditLimit,
    ) -> None:
        self._search = search
        self._collect = collect
        self._pacer = pacer
        self._limit = limit
        self.pending: deque[IdT] = deque()
        self.after: str | int | None = None
        self.more_pages = True
        self.total_results: int | None = None
        self.records: dict[IdT, RecordT] = {}
        self.errors: dict[IdT, CoresignalError] = {}
        self.stopped_by: CoresignalError | None = None
        self.credits = _CreditsUsed()
        self._seen: set[IdT] = set()
        self._server_errors_in_a_row: list[IdT] = []

    def carry_on(
        self, *, after: str | int | None, more_pages: bool, pending: Iterable[IdT], total_results: int | None
    ) -> None:
        self.pending.extend(dict.fromkeys(pending))
        self._seen.update(self.pending)
        self.after = after
        self.more_pages = more_pages
        self.total_results = total_results

    @property
    def more_left(self) -> bool:
        return bool(self.pending) or self.more_pages

    def run(self, max_records: int, page_size: int) -> None:
        while len(self.records) < max_records and self.stopped_by is None and self.more_left:
            self.stopped_by = self._limit.reached()
            if self.stopped_by is not None:
                return
            if self.pending:
                self._collect_next()
            else:
                self._search_next(page_size)

    def _search_next(self, page_size: int) -> None:
        self._pacer.wait()
        try:
            page = self._search(self.after, page_size)
        except CoresignalError as error:
            if isinstance(error, RequestValidationError) and not self.records:
                raise
            self.stopped_by = error
            return
        self.credits.observe(page)
        if page.total_results is not None:
            self.total_results = page.total_results
        found = [record_id for record_id in page.data if record_id not in self._seen]
        self._seen.update(found)
        self.pending.extend(found)
        cursor = page.next_page_after
        self.more_pages = cursor is not None and bool(page.data) and cursor != self.after
        self.after = cursor if self.more_pages else None

    def _collect_next(self) -> None:
        record_id = self.pending.popleft()
        self._pacer.wait()
        try:
            response = self._collect(record_id)
        except STOPPING_ERRORS as error:
            self.pending.appendleft(record_id)
            self.stopped_by = error
            return
        except TransportError as error:
            if never_reached_the_api(error):
                self.pending.appendleft(record_id)
            else:
                self.errors[record_id] = error
            self.stopped_by = error
            return
        except RequestValidationError as error:
            if not self.records:
                raise
            self.pending.appendleft(record_id)
            self.stopped_by = error
            return
        except ServerError as error:
            self.errors[record_id] = error
            self._server_errors_in_a_row.append(record_id)
            if len(self._server_errors_in_a_row) == MAX_SERVER_ERRORS_IN_A_ROW:
                for failed_id in self._server_errors_in_a_row:
                    del self.errors[failed_id]
                self.pending.extendleft(reversed(self._server_errors_in_a_row))
                self.stopped_by = error
            return
        except CoresignalError as error:
            self.errors[record_id] = error
            self._server_errors_in_a_row.clear()
            return
        self._server_errors_in_a_row.clear()
        self.credits.observe(response)
        self._limit.observe(response)
        self.records[record_id] = response.data
