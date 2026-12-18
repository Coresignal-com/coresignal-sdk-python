import json
from collections.abc import Callable, Iterable, Iterator

import pytest
from pytest_httpx import HTTPXMock

from coresignal import Coresignal
from coresignal._core import searched_query

BASE_URL = "https://api.example.com"
WRAPPED = {"query": {"match": {"company_name": "Example"}}}
WHOLE_BODY = {**WRAPPED, "sort": ["id"]}
NESTED = {"nested": {"path": "experience", "query": {"match": {"experience.title": "engineer"}}}}
REFUSED = 'top-level "query" key'
SORT_HINT = "sort argument"
DATASETS = ["company_multi_source", "employee_multi_source", "job_multi_source"]
REQUESTS = ["search_es_dsl", "search_es_dsl_preview", "semantic_search_es_dsl", "bulk_collect_es_dsl"]
ITERATORS = ["iter_search_es_dsl", "iter_search_es_dsl_preview", "iter_semantic_search_es_dsl"]
SEARCHES = ["search_es_dsl", "search_es_dsl_preview", "semantic_search_es_dsl"]
TOO_LONG = "bytes as compact UTF-8 JSON, over 15,000. The API limits a query to 15,000 characters"
BY_IDS = "use collect_many, or bulk_collect_ids"


def compact_size(query: object) -> int:
    return len(json.dumps(query, ensure_ascii=False, separators=(",", ":")).encode())


def query_of(size: int, character: str = "é") -> dict[str, object]:
    room = size - compact_size({"match": {"company_name": ""}})
    width = len(character.encode())
    query: dict[str, object] = {"match": {"company_name": character * (room // width) + "a" * (room % width)}}
    assert compact_size(query) == size
    return query


def ids_query(count: int) -> dict[str, object]:
    return {"bool": {"filter": [{"terms": {"id": list(range(1_000_000, 1_000_000 + count))}}]}}


@pytest.fixture(name="client")
def fixture_client() -> Iterator[Coresignal]:
    with Coresignal(api_key="test-key", base_url=BASE_URL, max_retries=0) as client:
        yield client


class TestWrappedQuery:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def function(self, dataset: str, name: str) -> Callable[..., object]:
        found: Callable[..., object] = getattr(getattr(self.client, dataset), name)
        return found

    def iterator(self, dataset: str, name: str) -> Callable[..., Iterable[object]]:
        found: Callable[..., Iterable[object]] = getattr(getattr(self.client, dataset), name)
        return found

    @pytest.mark.parametrize("dataset", DATASETS)
    @pytest.mark.parametrize("name", REQUESTS)
    def test_a_request_refuses_a_query_wrapped_in_a_query_key_without_sending(self, dataset: str, name: str) -> None:
        with pytest.raises(ValueError, match=REFUSED):
            self.function(dataset, name)(WRAPPED)

        assert not self.httpx_mock.get_requests()

    @pytest.mark.parametrize("dataset", DATASETS)
    @pytest.mark.parametrize("name", ITERATORS)
    def test_an_iterator_refuses_a_query_wrapped_in_a_query_key_without_sending(self, dataset: str, name: str) -> None:
        with pytest.raises(ValueError, match=REFUSED):
            list(self.iterator(dataset, name)(WRAPPED))

        assert not self.httpx_mock.get_requests()

    @pytest.mark.parametrize("dataset", DATASETS)
    def test_search_and_collect_refuses_a_whole_request_body_for_its_query_key_without_sending(
        self, dataset: str
    ) -> None:
        with pytest.raises(ValueError, match=REFUSED):
            self.function(dataset, "search_and_collect")(WHOLE_BODY, sort="id", max_records=1)

        assert not self.httpx_mock.get_requests()

    def test_a_wrapped_query_given_as_pairs_is_refused_without_sending(self) -> None:
        with pytest.raises(ValueError, match=REFUSED):
            self.function("company_multi_source", "search_es_dsl")(list(WRAPPED.items()))

        assert not self.httpx_mock.get_requests()

    def test_the_refusal_says_where_a_sort_in_the_body_goes(self) -> None:
        with pytest.raises(ValueError, match=SORT_HINT):
            self.function("company_multi_source", "search_es_dsl")(WHOLE_BODY)

        assert not self.httpx_mock.get_requests()

    def test_a_query_key_below_the_top_level_is_sent_as_it_is(self) -> None:
        self.httpx_mock.add_response(
            method="POST",
            url=f"{BASE_URL}/cdapi/v2/employee_multi_source/search/es_dsl",
            json=[1],
            match_json={"query": NESTED},
        )

        assert self.client.employee_multi_source.search_es_dsl(NESTED).data == [1]


class TestQueryLength:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def function(self, dataset: str, name: str) -> Callable[..., object]:
        found: Callable[..., object] = getattr(getattr(self.client, dataset), name)
        return found

    def iterator(self, dataset: str, name: str) -> Callable[..., Iterable[object]]:
        found: Callable[..., Iterable[object]] = getattr(getattr(self.client, dataset), name)
        return found

    @pytest.mark.parametrize("dataset", DATASETS)
    @pytest.mark.parametrize("name", SEARCHES)
    def test_a_search_refuses_a_query_over_the_limit_without_sending(self, dataset: str, name: str) -> None:
        with pytest.raises(ValueError, match=TOO_LONG):
            self.function(dataset, name)(query_of(15_001))

        assert not self.httpx_mock.get_requests()

    @pytest.mark.parametrize("dataset", DATASETS)
    @pytest.mark.parametrize("name", ITERATORS)
    def test_an_iterator_refuses_a_query_over_the_limit_without_sending(self, dataset: str, name: str) -> None:
        with pytest.raises(ValueError, match=TOO_LONG):
            list(self.iterator(dataset, name)(query_of(15_001)))

        assert not self.httpx_mock.get_requests()

    @pytest.mark.parametrize("dataset", DATASETS)
    def test_search_and_collect_refuses_a_query_over_the_limit_without_sending(self, dataset: str) -> None:
        with pytest.raises(ValueError, match=TOO_LONG):
            self.function(dataset, "search_and_collect")(query_of(15_001), sort="id", max_records=1)

        assert not self.httpx_mock.get_requests()

    @pytest.mark.parametrize("dataset", DATASETS)
    def test_bulk_collect_sends_a_query_over_the_limit(self, dataset: str) -> None:
        query = query_of(15_001)
        self.httpx_mock.add_response(
            method="POST",
            url=f"{BASE_URL}/cdapi/v2/data_requests/{dataset}/es_dsl",
            status_code=201,
            json={"request_id": "request-1"},
            match_json={"es_dsl_query": {"query": query}},
        )

        assert self.function(dataset, "bulk_collect_es_dsl")(query) is not None

    def test_the_message_names_the_size_of_the_query(self) -> None:
        with pytest.raises(ValueError, match="15,001 bytes as compact UTF-8 JSON") as refused:
            self.client.company_multi_source.search_es_dsl(query_of(15_001))

        assert BY_IDS not in str(refused.value)

    def test_a_terms_query_on_id_is_pointed_to_collecting_by_id(self) -> None:
        query = ids_query(2_000)
        assert compact_size(query) > 15_000

        with pytest.raises(ValueError, match=BY_IDS):
            self.client.job_multi_source.search_es_dsl(query)

        assert not self.httpx_mock.get_requests()

    def test_the_sort_is_not_counted(self) -> None:
        query = query_of(15_000)
        self.httpx_mock.add_response(
            method="POST",
            url=f"{BASE_URL}/cdapi/v2/company_multi_source/search/es_dsl",
            json=[1],
            match_json={"query": query, "sort": ["_score"]},
        )

        assert self.client.company_multi_source.search_es_dsl(query, sort=["_score"]).data == [1]

    def test_a_line_separator_counts_as_its_three_utf8_bytes(self) -> None:
        query = query_of(15_000, "\u2028")
        self.httpx_mock.add_response(
            method="POST",
            url=f"{BASE_URL}/cdapi/v2/company_multi_source/search/es_dsl/preview",
            json=[],
            match_json={"query": query},
        )

        assert self.client.company_multi_source.search_es_dsl_preview(query).data == []

    def test_search_and_collect_names_the_querys_own_sort_before_its_length(self) -> None:
        long_query = {**query_of(15_001), "sort": ["id"]}

        with pytest.raises(ValueError, match="its own sort"):
            self.client.company_multi_source.search_and_collect(long_query, sort="id", max_records=1)

        assert not self.httpx_mock.get_requests()

    def test_a_long_query_with_a_short_id_list_gets_no_pointer_to_collecting_by_id(self) -> None:
        query = {"bool": {"filter": [{"terms": {"id": [1, 2]}}], "must": [query_of(15_001)]}}

        with pytest.raises(ValueError, match=TOO_LONG) as refused:
            self.client.job_multi_source.search_es_dsl(query)

        assert BY_IDS not in str(refused.value)

    def test_a_lone_surrogate_is_counted_without_an_error_of_the_check(self) -> None:
        assert searched_query({"match": {"company_name": "\ud800"}}) == {"match": {"company_name": "\ud800"}}
