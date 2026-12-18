import math
import time
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from coresignal import (
    APIStatusError,
    AuthenticationError,
    CollectManyResult,
    CoresignalError,
    CreditLimitError,
    NotFoundError,
    PaymentRequiredError,
    RateLimitError,
    RequestValidationError,
    SearchAndCollectResult,
    SearchAndCollectResume,
    ServerError,
    TransportError,
)
from coresignal._paging import SearchPage, collect_many, iter_after, iter_preview, search_and_collect
from coresignal._response import ApiResponse

EMPTY_ID = "company must not be empty"
QUERY = {"match": {"company_name": "Example"}}
SORT = "_score"
CONNECTION_REFUSED = "connection refused"


def page(  # noqa: PLR0913
    data: object,
    *,
    next_page_after: str | None = None,
    total_results: int | None = None,
    snapshot_token: str | None = None,
    credits_remaining: int | None = None,
    credits_charged: int | None = None,
) -> ApiResponse[Any]:
    return ApiResponse(
        data=data,
        status_code=200,
        headers={},
        attempts=1,
        credits_remaining=credits_remaining,
        credits_charged=credits_charged,
        total_results=total_results,
        total_pages=None,
        next_page_after=next_page_after,
        snapshot_token=snapshot_token,
    )


def status_error(error: type[APIStatusError], status_code: int) -> APIStatusError:
    return error("Example message", status_code=status_code, body=None, headers={}, attempts=1)


def transport_error(cause: httpx.RequestError) -> TransportError:
    error = TransportError(str(cause), attempts=1)
    error.__cause__ = cause
    return error


class Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class TestIterAfter:
    cursors: list[str | int | None]

    @pytest.fixture(autouse=True)
    def setup(self) -> None:
        self.cursors = []

    def pages(self, *responses: ApiResponse[Any]) -> Callable[[str | int | None], ApiResponse[Any]]:
        remaining = list(responses)

        def fetch(cursor: str | int | None) -> ApiResponse[Any]:
            self.cursors.append(cursor)
            return remaining.pop(0)

        return fetch

    def test_follows_the_cursor_until_the_last_page(self) -> None:
        fetch = self.pages(page([1, 2], next_page_after="2"), page([3, 4], next_page_after="4"), page([5]))

        assert list(iter_after(fetch, lambda ids: ids, None)) == [1, 2, 3, 4, 5]
        assert self.cursors == [None, "2", "4"]

    def test_starts_from_the_given_cursor(self) -> None:
        fetch = self.pages(page([5]))

        assert list(iter_after(fetch, lambda ids: ids, "4")) == [5]
        assert self.cursors == ["4"]

    def test_stops_at_an_empty_page_even_with_a_cursor(self) -> None:
        fetch = self.pages(page([1], next_page_after="1"), page([], next_page_after="1-more"))

        assert list(iter_after(fetch, lambda ids: ids, None)) == [1]
        assert self.cursors == [None, "1"]

    def test_stops_when_the_cursor_repeats(self) -> None:
        fetch = self.pages(page([1], next_page_after="1"), page([2], next_page_after="1"))

        assert list(iter_after(fetch, lambda ids: ids, None)) == [1, 2]
        assert self.cursors == [None, "1"]

    def test_takes_the_items_out_of_each_page(self) -> None:
        fetch = self.pages(page({"results": [1, 2], "metadata": {}}, next_page_after="2"), page({"results": [3]}))

        assert list(iter_after(fetch, lambda result: result["results"], None)) == [1, 2, 3]

    def test_sends_nothing_until_iterated(self) -> None:
        paginator = iter_after(self.pages(page([1])), lambda ids: ids, None)

        assert not self.cursors
        assert next(iter(paginator)) == 1

    def test_pages_give_each_full_response(self) -> None:
        first, last = page([1, 2], next_page_after="2", total_results=3), page([3], total_results=3)

        assert list(iter_after(self.pages(first, last), lambda ids: ids, None).pages()) == [first, last]
        assert self.cursors == [None, "2"]

    def test_each_loop_starts_again_from_the_first_page(self) -> None:
        paginator = iter_after(self.pages(page([1], next_page_after="1"), page([2]), page([1])), lambda ids: ids, None)

        assert list(paginator) == [1, 2]
        assert next(iter(paginator)) == 1
        assert self.cursors == [None, "1", None]


class TestIterPreview:
    requests: list[tuple[int, bool | None, str | None]]

    @pytest.fixture(autouse=True)
    def setup(self) -> None:
        self.requests = []

    def pages(self, *responses: ApiResponse[Any]) -> Callable[[int, bool | None, str | None], ApiResponse[Any]]:
        remaining = list(responses)

        def fetch(page_number: int, snapshot: bool | None, snapshot_token: str | None) -> ApiResponse[Any]:  # noqa: FBT001
            self.requests.append((page_number, snapshot, snapshot_token))
            return remaining.pop(0)

        return fetch

    def test_asks_for_a_snapshot_on_page_one_and_passes_its_token_after(self) -> None:
        fetch = self.pages(
            page([{"id": 1}, {"id": 2}], total_results=5, snapshot_token="snap-1"),  # noqa: S106
            page([{"id": 3}, {"id": 4}], total_results=5),
            page([{"id": 5}], total_results=5),
        )

        assert [item["id"] for item in iter_preview(fetch, None)] == [1, 2, 3, 4, 5]
        assert self.requests == [(1, True, None), (2, None, "snap-1"), (3, None, "snap-1")]

    def test_pages_give_each_full_response_on_one_snapshot(self) -> None:
        first = page([{"id": 1}], total_results=2, snapshot_token="snap-1")  # noqa: S106
        last = page([{"id": 2}], total_results=2)

        assert list(iter_preview(self.pages(first, last), None).pages()) == [first, last]
        assert self.requests == [(1, True, None), (2, None, "snap-1")]

    def test_asks_for_no_snapshot_when_only_one_page_can_come(self) -> None:
        fetch = self.pages(page([{"id": 1}], total_results=30))

        assert len(list(iter_preview(fetch, 1))) == 1
        assert self.requests == [(1, None, None)]

    def test_a_second_loop_reuses_the_pages_already_fetched(self) -> None:
        paginator = iter_preview(
            self.pages(page([{"id": 1}], total_results=2), page([{"id": 2}], total_results=2)),
            None,
        )

        first_page = next(paginator.pages())
        assert first_page.total_results == 2
        assert [item["id"] for item in paginator] == [1, 2]
        assert [item["id"] for item in paginator] == [1, 2]
        assert [request[0] for request in self.requests] == [1, 2]

    def test_a_page_that_failed_is_asked_for_again_on_the_next_loop(self) -> None:
        unavailable = status_error(ServerError, 503)
        responses: list[ApiResponse[Any] | Exception] = [
            page([{"id": 1}], total_results=2, snapshot_token="snap-1"),  # noqa: S106
            unavailable,
            page([{"id": 2}], total_results=2),
        ]

        def fetch(page_number: int, snapshot: bool | None, snapshot_token: str | None) -> ApiResponse[Any]:  # noqa: FBT001
            self.requests.append((page_number, snapshot, snapshot_token))
            response = responses.pop(0)
            if isinstance(response, Exception):
                raise response
            return response

        paginator = iter_preview(fetch, None)
        seen: list[int] = []
        with pytest.raises(ServerError):
            seen.extend(item["id"] for item in paginator)

        assert seen == [1]
        assert [item["id"] for item in paginator] == [1, 2]
        assert self.requests == [(1, True, None), (2, None, "snap-1"), (2, None, "snap-1")]

    def test_stops_after_the_page_that_reaches_the_total(self) -> None:
        fetch = self.pages(page([{"id": 1}, {"id": 2}], total_results=2))

        assert len(list(iter_preview(fetch, None))) == 2
        assert len(self.requests) == 1

    def test_stops_at_an_empty_page(self) -> None:
        fetch = self.pages(page([{"id": 1}]), page([]))

        assert len(list(iter_preview(fetch, None))) == 1
        assert len(self.requests) == 2

    def test_stops_after_max_pages(self) -> None:
        fetch = self.pages(page([{"id": 1}], total_results=10), page([{"id": 2}], total_results=10))

        assert len(list(iter_preview(fetch, 2))) == 2
        assert [request[0] for request in self.requests] == [1, 2]

    def test_stops_after_page_fifty(self) -> None:
        fetch = self.pages(*[page([{"id": number}]) for number in range(1, 60)])

        assert len(list(iter_preview(fetch, None))) == 50
        assert self.requests[-1][0] == 50

    @pytest.mark.parametrize("max_pages", [0, -1, 51])
    def test_rejects_max_pages_outside_the_range_at_the_call(self, max_pages: int) -> None:
        with pytest.raises(ValueError, match="max_pages"):
            iter_preview(self.pages(), max_pages)


class CollectManyCase:
    collected: list[object]

    @pytest.fixture(autouse=True)
    def setup(self) -> None:
        self.collected = []

    def collector(self, failures: dict[object, Exception]) -> Callable[[object], ApiResponse[Any]]:
        def collect(record_id: object) -> ApiResponse[Any]:
            self.collected.append(record_id)
            if record_id in failures:
                raise failures[record_id]
            return page({"id": record_id})

        return collect

    @staticmethod
    def same(record_id: object) -> object:
        return record_id


class TestCollectMany(CollectManyCase):
    def test_collects_each_id_once_in_order(self) -> None:
        result = collect_many(self.collector({}), [3, 1, 3, 2, 1], self.same)

        assert self.collected == [3, 1, 2]
        assert list(result.records) == [3, 1, 2]
        assert result.records[1] == {"id": 1}
        assert not result.errors
        assert not result.not_collected

    def test_ids_that_make_the_same_request_are_collected_once(self) -> None:
        result = collect_many(self.collector({}), [1, "1", " 1 ", 2], lambda record_id: str(record_id).strip())

        assert self.collected == [1, 2]
        assert list(result.records) == [1, 2]

    def test_an_id_the_key_rejects_is_an_error_without_a_request(self) -> None:
        def key(record_id: object) -> object:
            if record_id == "":
                raise ValueError(EMPTY_ID)
            return record_id

        result = collect_many(self.collector({}), [1, "", 2], key)

        assert self.collected == [1, 2]
        assert isinstance(result.errors[""], ValueError)

    def test_keeps_going_after_an_id_that_fails(self) -> None:
        missing = status_error(NotFoundError, 404)

        result = collect_many(self.collector({2: missing}), [1, 2, 3], self.same)

        assert list(result.records) == [1, 3]
        assert result.errors == {2: missing}
        assert not result.not_collected

    @pytest.mark.parametrize(("error", "status_code"), [(PaymentRequiredError, 402), (RateLimitError, 429)])
    def test_stops_halfway_and_lists_the_ids_not_tried(self, error: type[APIStatusError], status_code: int) -> None:
        stopping = status_error(error, status_code)

        result = collect_many(self.collector({3: stopping}), [1, 2, 3, 4, 5, 4], self.same)

        assert self.collected == [1, 2, 3]
        assert list(result.records) == [1, 2]
        assert result.errors == {3: stopping}
        assert result.not_collected == [4, 5]
        assert result.stopped_by is stopping

    def test_stops_at_the_first_401(self) -> None:
        bad_key = status_error(AuthenticationError, 401)

        result = collect_many(self.collector({1: bad_key}), [1, 2], self.same)

        assert result.errors == {1: bad_key}
        assert result.not_collected == [2]
        assert result.stopped_by is bad_key

    def test_an_error_in_the_arguments_is_raised_once(self) -> None:
        bad_timeout = ValueError("timeout must be greater than 0 seconds.")

        with pytest.raises(ValueError, match="timeout"):
            collect_many(self.collector({1: bad_timeout}), [1, 2, 3], self.same)

        assert self.collected == [1]

    @pytest.mark.parametrize("ids", ["12345", b"12345"])
    def test_rejects_one_string_without_a_request(self, ids: str | bytes) -> None:
        with pytest.raises(TypeError, match="not as one string"):
            collect_many(self.collector({}), ids, self.same)

        assert not self.collected

    def test_rejects_a_mapping_without_a_request(self) -> None:
        with pytest.raises(TypeError, match="not as a mapping"):
            collect_many(self.collector({}), {"metadata": {}, "results": [1, 2]}, self.same)

        assert not self.collected

    def test_no_ids_give_an_empty_result(self) -> None:
        assert collect_many(self.collector({}), [], self.same) == CollectManyResult({}, {}, [], None)

    def test_stops_at_the_third_server_error_in_a_row(self) -> None:
        failures: dict[object, Exception] = {record_id: status_error(ServerError, 502) for record_id in (2, 3, 4)}

        result = collect_many(self.collector(failures), [1, 2, 3, 4, 5, 6], self.same)

        assert self.collected == [1, 2, 3, 4]
        assert list(result.records) == [1]
        assert list(result.errors) == [2, 3, 4]
        assert result.not_collected == [5, 6]
        assert result.stopped_by is failures[4]

    def test_a_success_or_another_error_starts_the_server_error_count_again(self) -> None:
        failures: dict[object, Exception] = {
            1: status_error(ServerError, 500),
            2: status_error(ServerError, 500),
            4: status_error(ServerError, 500),
            5: status_error(ServerError, 500),
            6: status_error(NotFoundError, 404),
            7: status_error(ServerError, 500),
            8: status_error(ServerError, 500),
        }

        result = collect_many(self.collector(failures), [1, 2, 3, 4, 5, 6, 7, 8, 9], self.same)

        assert list(result.records) == [3, 9]
        assert list(result.errors) == [1, 2, 4, 5, 6, 7, 8]
        assert not result.not_collected
        assert result.stopped_by is None


class TestCollectManyCreditLimit(CollectManyCase):
    def charging(self, charges: dict[object, int | None]) -> Callable[[object], ApiResponse[Any]]:
        def collect(record_id: object) -> ApiResponse[Any]:
            self.collected.append(record_id)
            return page({"id": record_id}, credits_charged=charges.get(record_id))

        return collect

    def test_max_credits_stops_the_run_before_a_collect_that_would_go_over_it(self) -> None:
        result = collect_many(self.charging({1: 2, 2: 2, 3: 2}), [1, 2, 3, 4], self.same, max_credits=5)

        assert self.collected == [1, 2]
        assert list(result.records) == [1, 2]
        assert not result.errors
        assert result.not_collected == [3, 4]
        assert isinstance(result.stopped_by, CreditLimitError)
        assert result.stopped_by.max_credits == 5
        assert result.stopped_by.credits_charged == 4

    def test_the_first_collect_is_sent_whatever_max_credits_is(self) -> None:
        result = collect_many(self.charging({1: 3}), [1, 2], self.same, max_credits=1)

        assert self.collected == [1]
        assert result.not_collected == [2]
        assert isinstance(result.stopped_by, CreditLimitError)

    def test_a_collect_without_a_charge_counts_nothing_toward_max_credits(self) -> None:
        result = collect_many(self.charging({1: 2, 2: None, 3: 2, 4: 2}), [1, 2, 3, 4], self.same, max_credits=4)

        assert self.collected == [1, 2, 3]
        assert result.not_collected == [4]

    def test_a_run_that_ends_within_max_credits_is_not_stopped(self) -> None:
        result = collect_many(self.charging({1: 2, 2: 2}), [1, 2], self.same, max_credits=4)

        assert self.collected == [1, 2]
        assert result.stopped_by is None

    def test_without_max_credits_no_charge_stops_the_run(self) -> None:
        result = collect_many(self.charging({1: 5000, 2: 5000}), [1, 2], self.same)

        assert self.collected == [1, 2]
        assert result.stopped_by is None

    @pytest.mark.parametrize("max_credits", [0, -1])
    def test_max_credits_below_1_is_refused_before_any_request(self, max_credits: int) -> None:
        with pytest.raises(ValueError, match="max_credits"):
            collect_many(self.collector({}), [1], self.same, max_credits=max_credits)

        assert not self.collected


class SearchAndCollectCase:
    searches: list[tuple[str | int | None, int]]
    collected: list[int]
    clock: Clock

    @pytest.fixture(autouse=True)
    def setup(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.searches = []
        self.collected = []
        self.clock = Clock()
        monkeypatch.setattr(time, "monotonic", self.clock.monotonic)
        monkeypatch.setattr(time, "sleep", self.clock.sleep)

    def search(self, *answers: ApiResponse[Any] | Exception) -> SearchPage:
        remaining = list(answers)

        def search_page(after: str | int | None, page_size: int) -> ApiResponse[list[int]]:
            self.searches.append((after, page_size))
            answer = remaining.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        return search_page

    def collector(
        self, failures: dict[int, Exception] | None = None, *, seconds: float = 0.0, charged: int | None = None
    ) -> Callable[[int], ApiResponse[Any]]:
        balance = {"credits": 1000}

        def collect(record_id: int) -> ApiResponse[Any]:
            self.collected.append(record_id)
            self.clock.now += seconds
            if failures and record_id in failures:
                raise failures[record_id]
            if charged is None:
                return page({"id": record_id})
            balance["credits"] -= charged
            return page({"id": record_id}, credits_remaining=balance["credits"], credits_charged=charged)

        return collect

    @staticmethod
    def run(  # noqa: PLR0913  # pylint: disable=too-many-arguments
        search: SearchPage,
        collect: Callable[[int], ApiResponse[Any]],
        *,
        max_records: int = 10,
        sort: str = SORT,
        query: dict[str, Any] | None = None,
        requests_per_second: float = 1000.0,
        resume: SearchAndCollectResume | None = None,
        max_credits: int | None = None,
    ) -> SearchAndCollectResult[Any]:
        return search_and_collect(
            search,
            collect,
            query=QUERY if query is None else query,
            sort=sort,
            max_records=max_records,
            requests_per_second=requests_per_second,
            resume=resume,
            max_credits=max_credits,
        )


class TestSearchAndCollect(SearchAndCollectCase):
    def test_collects_the_matches_in_search_order_up_to_max_records(self) -> None:
        search = self.search(
            page([1, 2, 3], next_page_after="c1", total_results=40),
            page([4, 5, 6], next_page_after="c2", total_results=40),
        )

        result = self.run(search, self.collector(), max_records=4)

        assert self.searches == [(None, 4), ("c1", 4)]
        assert self.collected == [1, 2, 3, 4]
        assert result.records == {1: {"id": 1}, 2: {"id": 2}, 3: {"id": 3}, 4: {"id": 4}}
        assert result.total_results == 40
        assert result.stopped_by is None
        assert result.resume == SearchAndCollectResume(
            query=QUERY, sort="_score", after="c2", more_pages=True, pending=(5, 6), total_results=40
        )

    def test_asks_for_at_most_1000_ids_per_page(self) -> None:
        self.run(self.search(page([])), self.collector(), max_records=5000)

        assert self.searches == [(None, 1000)]

    @pytest.mark.parametrize("failure", [status_error(NotFoundError, 404), status_error(ServerError, 500)])
    def test_takes_the_next_match_when_a_record_cannot_be_collected(self, failure: APIStatusError) -> None:
        result = self.run(self.search(page([1, 2, 3, 4])), self.collector({2: failure}), max_records=2)

        assert self.collected == [1, 2, 3]
        assert list(result.records) == [1, 3]
        assert result.errors == {2: failure}
        assert result.stopped_by is None
        assert result.resume is not None
        assert result.resume.pending == (4,)

    @pytest.mark.parametrize(
        "stopping",
        [
            status_error(PaymentRequiredError, 402),
            status_error(AuthenticationError, 401),
            status_error(RateLimitError, 429),
            transport_error(httpx.ConnectError(CONNECTION_REFUSED)),
        ],
    )
    def test_stops_where_every_later_request_would_fail_and_resumes_from_that_record(
        self, stopping: CoresignalError
    ) -> None:
        first = self.run(self.search(page([1, 2, 3], next_page_after="c1")), self.collector({2: stopping}))

        assert self.collected == [1, 2]
        assert list(first.records) == [1]
        assert not first.errors
        assert first.stopped_by is stopping
        assert first.resume is not None
        assert first.resume.pending == (2, 3)

        second = self.run(self.search(page([4])), self.collector(), resume=first.resume)

        assert self.collected == [1, 2, 2, 3, 4]
        assert self.searches == [(None, 10), ("c1", 10)]
        assert list(second.records) == [2, 3, 4]
        assert second.resume is None

    def test_a_failed_search_page_stops_the_run_and_resume_asks_for_it_again(self) -> None:
        unavailable = status_error(ServerError, 503)
        search = self.search(page([1, 2], next_page_after="c1", total_results=4), unavailable)

        first = self.run(search, self.collector(), max_records=4)

        assert list(first.records) == [1, 2]
        assert first.stopped_by is unavailable
        assert first.resume is not None
        assert (first.resume.after, first.resume.more_pages, first.resume.pending) == ("c1", True, ())

        second = self.run(self.search(page([3, 4])), self.collector(), max_records=4, resume=first.resume)

        assert self.searches == [(None, 4), ("c1", 4), ("c1", 4)]
        assert list(second.records) == [3, 4]
        assert second.total_results == 4

    def test_a_failed_first_search_can_be_resumed_from_the_start(self) -> None:
        first = self.run(self.search(TransportError(CONNECTION_REFUSED, attempts=3)), self.collector())

        assert first.resume == SearchAndCollectResume(
            query=QUERY, sort="_score", after=None, more_pages=True, pending=(), total_results=None
        )

        self.run(self.search(page([1])), self.collector(), resume=first.resume)

        assert self.searches == [(None, 10), (None, 10)]
        assert self.collected == [1]

    def test_a_query_or_sort_the_api_refuses_is_raised(self) -> None:
        with pytest.raises(RequestValidationError):
            self.run(self.search(status_error(RequestValidationError, 422)), self.collector())

        assert not self.collected

    def test_ends_when_the_search_has_no_more_pages(self) -> None:
        result = self.run(self.search(page([1, 2], total_results=2)), self.collector())

        assert list(result.records) == [1, 2]
        assert result.total_results == 2
        assert result.resume is None

    def test_no_matches_give_an_empty_result(self) -> None:
        result = self.run(self.search(page([], next_page_after="c1", total_results=0)), self.collector())

        assert result == SearchAndCollectResult({}, {}, 0, None, None, None)
        assert not self.collected

    def test_a_repeated_cursor_ends_the_search(self) -> None:
        search = self.search(page([1], next_page_after="c1"), page([2], next_page_after="c1"))

        result = self.run(search, self.collector())

        assert self.searches == [(None, 10), ("c1", 10)]
        assert list(result.records) == [1, 2]
        assert result.resume is None

    def test_an_id_found_on_two_pages_is_collected_once(self) -> None:
        result = self.run(self.search(page([1, 2], next_page_after="c1"), page([2, 3])), self.collector())

        assert self.collected == [1, 2, 3]
        assert list(result.records) == [1, 2, 3]

    def test_counts_the_credits_from_the_balance_before_the_first_request(self) -> None:
        result = self.run(self.search(page([1, 2, 3], credits_remaining=1000)), self.collector(charged=2))

        assert result.credits_used == 6

    def test_counts_what_the_first_request_charged_when_a_run_starts_with_a_collect(self) -> None:
        resume = SearchAndCollectResume(
            query=QUERY, sort="_score", after=None, more_pages=False, pending=(1, 2), total_results=2
        )

        result = self.run(self.search(), self.collector(charged=2), resume=resume)

        assert result.credits_used == 4

    def test_credits_used_is_none_without_a_balance(self) -> None:
        result = self.run(self.search(page([1])), self.collector())

        assert result.credits_used is None


class TestSearchAndCollectChecks(SearchAndCollectCase):
    def test_spaces_the_requests_to_the_rate(self) -> None:
        self.run(self.search(page([1, 2, 3])), self.collector(), requests_per_second=2)

        assert self.clock.sleeps == [0.5, 0.5, 0.5]

    def test_waits_only_for_the_rest_of_the_interval(self) -> None:
        self.run(self.search(page([1, 2])), self.collector(seconds=0.2), requests_per_second=2)

        assert self.clock.sleeps == pytest.approx([0.5, 0.3])

    def test_a_request_slower_than_the_interval_waits_for_nothing(self) -> None:
        self.run(self.search(page([1, 2])), self.collector(seconds=1.0), requests_per_second=2)

        assert self.clock.sleeps == [0.5]

    def test_a_query_with_its_own_sort_is_refused_without_a_request(self) -> None:
        with pytest.raises(ValueError, match="own sort"):
            self.run(self.search(), self.collector(), query={"match_all": {}, "sort": ["id"]})

        assert not self.searches

    @pytest.mark.parametrize("sort", ["", "  ", ["_score"], ("_score", "id")])
    def test_a_sort_that_is_not_one_field_name_is_refused_without_a_request(self, sort: object) -> None:
        with pytest.raises(ValueError, match="one field name"):
            self.run(self.search(), self.collector(), sort=sort)  # type: ignore[arg-type]

        assert not self.searches

    @pytest.mark.parametrize("max_records", [0, -1])
    def test_max_records_below_one_is_refused_without_a_request(self, max_records: int) -> None:
        with pytest.raises(ValueError, match="max_records"):
            self.run(self.search(), self.collector(), max_records=max_records)

        assert not self.searches

    @pytest.mark.parametrize("requests_per_second", [0, -1, math.nan])
    def test_a_rate_that_is_not_positive_is_refused_without_a_request(self, requests_per_second: float) -> None:
        with pytest.raises(ValueError, match="requests_per_second"):
            self.run(self.search(), self.collector(), requests_per_second=requests_per_second)

        assert not self.searches

    @pytest.mark.parametrize(("query", "sort"), [({"match_all": {}}, SORT), (QUERY, "id"), (QUERY, "last_updated")])
    def test_a_resume_from_another_query_or_sort_is_refused_without_a_request(
        self, query: dict[str, Any], sort: str
    ) -> None:
        resume = SearchAndCollectResume(
            query=QUERY, sort="_score", after="c1", more_pages=True, pending=(3,), total_results=9
        )

        with pytest.raises(ValueError, match="another search"):
            self.run(self.search(), self.collector(), query=query, sort=sort, resume=resume)

        assert not self.searches
        assert not self.collected

    def test_an_error_in_the_arguments_is_raised(self) -> None:
        bad_timeout = ValueError("timeout must be greater than 0 seconds.")

        with pytest.raises(ValueError, match="timeout"):
            self.run(self.search(page([1, 2])), self.collector({1: bad_timeout}))

        assert self.collected == [1]


class TestSearchAndCollectStops(SearchAndCollectCase):
    def test_three_server_errors_in_a_row_stop_the_run_and_resume_tries_them_first(self) -> None:
        failures: dict[int, Exception] = {record_id: status_error(ServerError, 502) for record_id in (2, 3, 4)}

        first = self.run(self.search(page([1, 2, 3, 4, 5])), self.collector(failures))

        assert self.collected == [1, 2, 3, 4]
        assert list(first.records) == [1]
        assert not first.errors
        assert first.stopped_by is failures[4]
        assert first.resume is not None
        assert first.resume.pending == (2, 3, 4, 5)

        second = self.run(self.search(), self.collector(), resume=first.resume)

        assert list(second.records) == [2, 3, 4, 5]

    def test_a_success_or_another_error_starts_the_server_error_count_again(self) -> None:
        failures: dict[int, Exception] = {
            1: status_error(ServerError, 500),
            2: status_error(ServerError, 500),
            4: status_error(ServerError, 500),
            5: status_error(ServerError, 500),
            6: status_error(NotFoundError, 404),
            7: status_error(ServerError, 500),
            8: status_error(ServerError, 500),
        }

        result = self.run(self.search(page([1, 2, 3, 4, 5, 6, 7, 8, 9])), self.collector(failures))

        assert list(result.records) == [3, 9]
        assert list(result.errors) == [1, 2, 4, 5, 6, 7, 8]
        assert result.stopped_by is None

    def test_a_later_search_page_the_api_refuses_stops_the_run_and_keeps_the_records(self) -> None:
        refused = status_error(RequestValidationError, 422)

        result = self.run(self.search(page([1, 2], next_page_after="c1"), refused), self.collector())

        assert list(result.records) == [1, 2]
        assert result.stopped_by is refused
        assert result.resume is not None
        assert (result.resume.after, result.resume.more_pages) == ("c1", True)

    def test_a_refused_search_page_is_raised_while_nothing_was_collected(self) -> None:
        missing = status_error(NotFoundError, 404)
        search = self.search(page([1], next_page_after="c1"), status_error(RequestValidationError, 422))

        with pytest.raises(RequestValidationError):
            self.run(search, self.collector({1: missing}))

    def test_a_query_changed_in_place_after_the_run_is_refused_on_resume(self) -> None:
        query: dict[str, Any] = {"bool": {"must": [{"match": {"company_name": "Example"}}]}}
        first = self.run(self.search(page([1, 2], next_page_after="c1")), self.collector(), query=query, max_records=1)
        query["bool"]["must"].append({"match": {"industry": "Software Development"}})

        with pytest.raises(ValueError, match="another search"):
            self.run(self.search(), self.collector(), query=query, resume=first.resume)

    def test_a_collect_the_api_refuses_is_raised_while_nothing_was_collected(self) -> None:
        refused = status_error(RequestValidationError, 400)

        with pytest.raises(RequestValidationError):
            self.run(self.search(page([1, 2])), self.collector({1: refused}))

        assert self.collected == [1]

    def test_a_collect_the_api_refuses_later_stops_the_run_and_resume_tries_it_first(self) -> None:
        refused = status_error(RequestValidationError, 400)

        result = self.run(self.search(page([1, 2, 3])), self.collector({2: refused}))

        assert list(result.records) == [1]
        assert not result.errors
        assert result.stopped_by is refused
        assert result.resume is not None
        assert result.resume.pending == (2, 3)

    def test_a_connection_that_may_have_reached_the_api_lists_the_record_and_stops(self) -> None:
        timed_out = transport_error(httpx.ReadTimeout("timed out"))

        result = self.run(self.search(page([1, 2, 3])), self.collector({2: timed_out}))

        assert list(result.records) == [1]
        assert result.errors == {2: timed_out}
        assert result.stopped_by is timed_out
        assert result.resume is not None
        assert result.resume.pending == (3,)


class TestSearchAndCollectCreditLimit(SearchAndCollectCase):
    def charging(self, charge: int | None) -> Callable[[int], ApiResponse[Any]]:
        def collect(record_id: int) -> ApiResponse[Any]:
            self.collected.append(record_id)
            return page({"id": record_id}, credits_charged=charge)

        return collect

    def test_max_credits_stops_the_run_before_a_collect_with_its_id_pending(self) -> None:
        result = self.run(self.search(page([1, 2, 3, 4])), self.charging(2), max_credits=5)

        assert self.collected == [1, 2]
        assert list(result.records) == [1, 2]
        assert not result.errors
        assert isinstance(result.stopped_by, CreditLimitError)
        assert result.stopped_by.max_credits == 5
        assert result.stopped_by.credits_charged == 4
        assert result.resume is not None
        assert result.resume.pending == (3, 4)

    def test_max_credits_stops_the_run_before_the_next_search_page_too(self) -> None:
        result = self.run(self.search(page([1, 2], next_page_after="c1")), self.charging(2), max_credits=4)

        assert self.searches == [(None, 10)]
        assert self.collected == [1, 2]
        assert isinstance(result.stopped_by, CreditLimitError)
        assert result.resume is not None
        assert result.resume.after == "c1"
        assert result.resume.pending == ()

    def test_a_resumed_run_counts_only_its_own_credits(self) -> None:
        first = self.run(self.search(page([1, 2, 3])), self.charging(2), max_credits=2)

        second = self.run(self.search(), self.charging(2), max_credits=2, resume=first.resume)

        assert self.collected == [1, 2]
        assert second.resume is not None
        assert second.resume.pending == (3,)

    def test_a_run_that_reaches_max_records_within_max_credits_is_not_stopped(self) -> None:
        result = self.run(self.search(page([1, 2, 3])), self.charging(2), max_records=2, max_credits=4)

        assert self.collected == [1, 2]
        assert result.stopped_by is None

    @pytest.mark.parametrize("max_credits", [0, -1])
    def test_max_credits_below_1_is_refused_before_any_request(self, max_credits: int) -> None:
        with pytest.raises(ValueError, match="max_credits"):
            self.run(self.search(), self.charging(1), max_credits=max_credits)

        assert not self.searches
