import dataclasses
import json
import time
from collections.abc import Iterator

import httpx
import pytest
from pytest_httpx import HTTPXMock

from coresignal import (
    AgenticSearch,
    AuthenticationError,
    Coresignal,
    CoresignalError,
    NlQueryResult,
    PaymentRequiredError,
    RateLimitError,
    RequestValidationError,
    ServerError,
    TransportError,
)

BASE_URL = "https://api.example.com"
FAST = f"{BASE_URL}/asapi/v1/fast"
ADVANCED = f"{BASE_URL}/asapi/v1/advanced"
PROMPT = "Software companies in Germany with more than 200 employees"
QUERY = {"bool": {"filter": [{"term": {"hq_country": "Germany"}}, {"range": {"employees_count": {"gt": 200}}}]}}
GENERATED = {"entity": "company", "query": {"query": QUERY, "sort": ["employees_count"]}}


def search_url(entity: str) -> str:
    return f"{BASE_URL}/cdapi/v2/{entity}_multi_source/search/es_dsl?items_per_page=1"


def requests_sent(httpx_mock: HTTPXMock) -> list[httpx.Request]:
    return list(httpx_mock.get_requests())


@pytest.fixture(name="client")
def fixture_client() -> Iterator[Coresignal]:
    with Coresignal(api_key="test-key", base_url=BASE_URL, max_retries=0) as client:
        yield client


@pytest.fixture(name="sleeps")
def fixture_sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    delays: list[float] = []
    monkeypatch.setattr(time, "sleep", delays.append)
    return delays


class TestGetQueryByNlQuery:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_client_has_the_agentic_search_group(self) -> None:
        assert isinstance(self.client.agentic_search, AgenticSearch)

    def test_returns_the_query_its_sort_and_the_count(self) -> None:
        self.httpx_mock.add_response(method="POST", url=FAST, json=GENERATED, headers={"x-credits-remaining": "980"})
        self.httpx_mock.add_response(
            method="POST", url=search_url("company"), json=[12345], headers={"x-total-results": "1234"}
        )

        result = self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="company")

        assert result == NlQueryResult(
            entity="company",
            query=QUERY,
            sort="employees_count",
            total_results=1234,
            credits_remaining=980,
            search_error=None,
        )

    def test_generates_the_query_without_data(self) -> None:
        self.httpx_mock.add_response(method="POST", url=FAST, json=GENERATED)
        self.httpx_mock.add_response(method="POST", url=search_url("company"), json=[])

        self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="company")

        generate = requests_sent(self.httpx_mock)[0]
        assert generate.url.path == "/asapi/v1/fast"
        assert json.loads(generate.content) == {"prompt": PROMPT, "return_data": False, "entity": "company"}

    def test_counts_with_one_search_of_the_query_and_its_sort(self) -> None:
        self.httpx_mock.add_response(method="POST", url=FAST, json=GENERATED)
        self.httpx_mock.add_response(method="POST", url=search_url("company"), json=[12345])

        self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="company")

        search = requests_sent(self.httpx_mock)[1]
        assert search.url.path == "/cdapi/v2/company_multi_source/search/es_dsl"
        assert dict(search.url.params) == {"items_per_page": "1"}
        assert json.loads(search.content) == {"query": QUERY, "sort": ["employees_count"]}

    def test_advanced_mode_uses_the_advanced_endpoint(self) -> None:
        self.httpx_mock.add_response(method="POST", url=ADVANCED, json=GENERATED)
        self.httpx_mock.add_response(method="POST", url=search_url("company"), json=[])

        result = self.client.agentic_search.get_query_by_nl_query(PROMPT, mode="advanced", entity="company")

        assert requests_sent(self.httpx_mock)[0].url.path == "/asapi/v1/advanced"
        assert result.query == QUERY

    def test_sends_only_the_prompt_by_default_and_searches_the_returned_data(self) -> None:
        self.httpx_mock.add_response(
            method="POST", url=FAST, json={"entity": "employee", "query": {"query": {"match_all": {}}}}
        )
        self.httpx_mock.add_response(
            method="POST", url=search_url("employee"), json=[], headers={"x-total-results": "0"}
        )

        result = self.client.agentic_search.get_query_by_nl_query(PROMPT)

        assert json.loads(requests_sent(self.httpx_mock)[0].content) == {"prompt": PROMPT, "return_data": False}
        assert result.entity == "employee"
        assert result.total_results == 0
        assert result.credits_remaining is None

    def test_sends_the_threshold(self) -> None:
        self.httpx_mock.add_response(method="POST", url=FAST, json=GENERATED)
        self.httpx_mock.add_response(method="POST", url=search_url("company"), json=[])

        self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="company", threshold=0.9)

        assert json.loads(requests_sent(self.httpx_mock)[0].content)["threshold"] == 0.9

    def test_auto_searches_the_detected_data(self) -> None:
        self.httpx_mock.add_response(
            method="POST", url=FAST, json={"entity": "job", "query": {"query": {"match": {"title": "data engineer"}}}}
        )
        self.httpx_mock.add_response(
            method="POST", url=search_url("job"), json=[424242], headers={"x-total-results": "57"}
        )

        result = self.client.agentic_search.get_query_by_nl_query("Data engineer jobs in Berlin", entity="auto")

        assert json.loads(requests_sent(self.httpx_mock)[0].content)["entity"] == "auto"
        assert result.entity == "job"
        assert result.total_results == 57

    @pytest.mark.parametrize("mode", ["reasoning", "FAST", ""])
    def test_rejects_an_unknown_mode_without_a_request(self, mode: str) -> None:
        with pytest.raises(ValueError, match="mode"):
            self.client.agentic_search.get_query_by_nl_query(PROMPT, mode=mode)  # type: ignore[arg-type]

        assert not requests_sent(self.httpx_mock)

    @pytest.mark.parametrize(
        ("generated_sort", "sort"),
        [
            (["id", "last_updated"], "id"),
            ([{"employees_count": {"order": "desc"}}], "_score"),
            (["id", {"last_updated": {"order": "desc"}}], "_score"),
            ([], "_score"),
            ("id", "_score"),
            (None, "_score"),
        ],
    )
    def test_takes_the_first_sort_field_or_score(self, generated_sort: object, sort: str) -> None:
        body: dict[str, object] = {"query": QUERY}
        if generated_sort is not None:
            body["sort"] = generated_sort
        self.httpx_mock.add_response(method="POST", url=FAST, json={"entity": "company", "query": body})
        self.httpx_mock.add_response(method="POST", url=search_url("company"), json=[])

        result = self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="company")

        assert result.sort == sort
        assert result.query == QUERY
        assert json.loads(requests_sent(self.httpx_mock)[1].content)["sort"] == [sort]

    def test_returns_the_query_when_the_count_search_fails(self) -> None:
        self.httpx_mock.add_response(method="POST", url=FAST, json=GENERATED)
        self.httpx_mock.add_response(
            method="POST", url=search_url("company"), status_code=422, json={"detail": "Sort field is not allowed"}
        )

        result = self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="company")

        assert result.query == QUERY
        assert result.total_results is None
        assert isinstance(result.search_error, RequestValidationError)
        assert result.search_error.message == "Sort field is not allowed"

    def test_returns_a_generated_query_the_sdk_refuses_to_search_with_the_refusal_as_the_search_error(self) -> None:
        wrapped: dict[str, object] = {"query": {"match_all": {}}}
        self.httpx_mock.add_response(
            method="POST", url=FAST, json={"entity": "company", "query": {"query": wrapped, "sort": ["_score"]}}
        )

        result = self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="company")

        assert result.query == wrapped
        assert result.total_results is None
        assert isinstance(result.search_error, CoresignalError)
        assert 'top-level "query" key' in str(result.search_error)
        assert isinstance(result.search_error.__cause__, ValueError)
        assert len(requests_sent(self.httpx_mock)) == 1

    def test_returns_a_generated_query_over_the_length_limit_with_the_refusal_as_the_search_error(self) -> None:
        long_query: dict[str, object] = {"terms": {"id": list(range(1_000_000, 1_002_000))}}
        self.httpx_mock.add_response(
            method="POST", url=FAST, json={"entity": "company", "query": {"query": long_query, "sort": ["_score"]}}
        )

        result = self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="company")

        assert result.query == long_query
        assert result.total_results is None
        assert isinstance(result.search_error, CoresignalError)
        assert "over 15,000" in str(result.search_error)
        assert isinstance(result.search_error.__cause__, ValueError)
        assert len(requests_sent(self.httpx_mock)) == 1

    def test_raises_when_the_query_cannot_be_generated(self) -> None:
        self.httpx_mock.add_response(
            method="POST", url=FAST, status_code=422, json={"detail": "Could not determine the entity"}
        )

        with pytest.raises(RequestValidationError, match="Could not determine the entity"):
            self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="auto")

        assert len(requests_sent(self.httpx_mock)) == 1

    @pytest.mark.parametrize(
        "generated",
        [
            {"entity": "company"},
            {"entity": "company", "query": {"sort": ["id"]}},
            {"entity": "company", "query": {"query": "match everything"}},
            ["company"],
        ],
    )
    def test_raises_when_the_api_returns_no_query(self, generated: object) -> None:
        self.httpx_mock.add_response(method="POST", url=FAST, json=generated)

        with pytest.raises(CoresignalError, match="no query"):
            self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="company")

        assert len(requests_sent(self.httpx_mock)) == 1

    @pytest.mark.parametrize(
        "generated",
        [
            {"query": {"query": QUERY}},
            {"entity": None, "query": {"query": QUERY}},
            {"entity": ["company"], "query": {"query": QUERY}},
            {"entity": {"name": "company"}, "query": {"query": QUERY}},
        ],
    )
    def test_raises_when_the_api_returns_no_entity(self, generated: object) -> None:
        self.httpx_mock.add_response(method="POST", url=FAST, json=generated)

        with pytest.raises(CoresignalError, match="no entity"):
            self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="auto")

        assert len(requests_sent(self.httpx_mock)) == 1

    def test_raises_for_data_the_sdk_cannot_search(self) -> None:
        self.httpx_mock.add_response(method="POST", url=FAST, json={"entity": "post", "query": {"query": QUERY}})

        with pytest.raises(CoresignalError, match="'post'"):
            self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="auto")

        assert len(requests_sent(self.httpx_mock)) == 1


class TestDefaultAddress:
    def test_agentic_search_and_the_count_search_share_the_default_host(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(method="POST", url="https://api.coresignal.com/asapi/v1/fast", json=GENERATED)
        httpx_mock.add_response(
            method="POST",
            url="https://api.coresignal.com/cdapi/v2/company_multi_source/search/es_dsl?items_per_page=1",
            json=[],
        )

        with Coresignal(api_key="test-key", max_retries=0) as client:
            client.agentic_search.get_query_by_nl_query(PROMPT, entity="company")

        assert len(httpx_mock.get_requests()) == 2


class TestGenerationRequest:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    @pytest.mark.parametrize(
        ("status_code", "error"),
        [(401, AuthenticationError), (402, PaymentRequiredError), (429, RateLimitError)],
    )
    def test_raises_the_errors_that_stop_the_generation(self, status_code: int, error: type[CoresignalError]) -> None:
        self.httpx_mock.add_response(method="POST", url=FAST, status_code=status_code, json={"detail": "Refused"})

        with pytest.raises(error, match="Refused"):
            self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="company")

        assert len(requests_sent(self.httpx_mock)) == 1

    def test_sends_a_threshold_of_zero(self) -> None:
        self.httpx_mock.add_response(method="POST", url=FAST, json=GENERATED)
        self.httpx_mock.add_response(method="POST", url=search_url("company"), json=[])

        self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="company", threshold=0.0)

        assert json.loads(requests_sent(self.httpx_mock)[0].content)["threshold"] == 0.0

    def test_sends_the_prompt_unchanged(self) -> None:
        prompt = '  Inžinieriai Vilniuje, 10+ metų patirtis, "Python"  '
        self.httpx_mock.add_response(method="POST", url=FAST, json=GENERATED)
        self.httpx_mock.add_response(method="POST", url=search_url("company"), json=[])

        self.client.agentic_search.get_query_by_nl_query(prompt, entity="company")

        assert json.loads(requests_sent(self.httpx_mock)[0].content)["prompt"] == prompt

    def test_retries_a_503_on_the_generation_with_max_retries(self, sleeps: list[float]) -> None:
        self.httpx_mock.add_response(method="POST", url=FAST, status_code=503, json={"detail": "Unavailable"})
        self.httpx_mock.add_response(method="POST", url=FAST, json=GENERATED)
        self.httpx_mock.add_response(
            method="POST", url=search_url("company"), json=[12345], headers={"x-total-results": "8"}
        )

        result = self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="company", max_retries=1)

        assert result.total_results == 8
        assert sleeps == [0.5]
        assert len(requests_sent(self.httpx_mock)) == 3


class TestCountSearch:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    @pytest.mark.parametrize("entity", ["employee", "company", "job"])
    def test_counts_on_the_dataset_of_the_returned_data(self, entity: str) -> None:
        self.httpx_mock.add_response(
            method="POST", url=FAST, json={"entity": entity, "query": {"query": {"match_all": {}}}}
        )
        self.httpx_mock.add_response(method="POST", url=search_url(entity), json=[1], headers={"x-total-results": "3"})

        result = self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="auto")

        assert requests_sent(self.httpx_mock)[1].url.path == f"/cdapi/v2/{entity}_multi_source/search/es_dsl"
        assert result.entity == entity
        assert result.total_results == 3

    def test_returns_a_server_error_of_the_count_search(self) -> None:
        self.httpx_mock.add_response(method="POST", url=FAST, json=GENERATED)
        self.httpx_mock.add_response(
            method="POST", url=search_url("company"), status_code=500, json={"detail": "Internal error"}
        )

        result = self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="company")

        assert isinstance(result.search_error, ServerError)
        assert result.total_results is None
        assert result.query == QUERY

    def test_returns_a_connection_error_of_the_count_search(self) -> None:
        self.httpx_mock.add_response(method="POST", url=FAST, json=GENERATED)
        self.httpx_mock.add_exception(httpx.ConnectError("Connection refused"), url=search_url("company"))

        result = self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="company")

        assert isinstance(result.search_error, TransportError)
        assert result.total_results is None
        assert result.sort == "employees_count"

    def test_gives_no_count_when_the_search_sends_none(self) -> None:
        self.httpx_mock.add_response(method="POST", url=FAST, json=GENERATED)
        self.httpx_mock.add_response(method="POST", url=search_url("company"), json=[12345])

        result = self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="company")

        assert result.total_results is None
        assert result.search_error is None

    def test_retries_a_503_on_the_count_search_with_max_retries(self, sleeps: list[float]) -> None:
        self.httpx_mock.add_response(method="POST", url=FAST, json=GENERATED)
        self.httpx_mock.add_response(
            method="POST", url=search_url("company"), status_code=503, json={"detail": "Unavailable"}
        )
        self.httpx_mock.add_response(
            method="POST", url=search_url("company"), json=[12345], headers={"x-total-results": "5"}
        )

        result = self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="company", max_retries=1)

        assert result.total_results == 5
        assert result.search_error is None
        assert sleeps == [0.5]


class TestTwoStepFlow:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock
        httpx_mock.add_response(method="POST", url=FAST, json=GENERATED)
        httpx_mock.add_response(
            method="POST", url=search_url("company"), json=[12345], headers={"x-total-results": "2"}
        )
        httpx_mock.add_response(
            method="POST",
            url=f"{BASE_URL}/cdapi/v2/company_multi_source/search/es_dsl?items_per_page=2",
            json=[12345, 12346],
            headers={"x-total-results": "2"},
        )

    def collect_url(self, company_id: int) -> str:
        return f"{BASE_URL}/cdapi/v2/company_multi_source/collect/{company_id}"

    def test_the_query_and_sort_go_into_search_and_collect_unchanged(self) -> None:
        self.httpx_mock.add_response(url=self.collect_url(12345), json={"id": 12345})
        self.httpx_mock.add_response(url=self.collect_url(12346), json={"id": 12346})

        found = self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="company")
        result = self.client.company_multi_source.search_and_collect(
            found.query, sort=found.sort, max_records=2, requests_per_second=1000
        )

        searches = [request for request in requests_sent(self.httpx_mock) if request.url.path.endswith("/es_dsl")]
        assert [json.loads(search.content) for search in searches] == [
            {"query": QUERY, "sort": ["employees_count"]},
            {"query": QUERY, "sort": ["employees_count"]},
        ]
        assert result.records == {12345: {"id": 12345}, 12346: {"id": 12346}}
        assert result.total_results == found.total_results == 2

    def test_resume_after_a_402_collects_each_record_once(self) -> None:
        self.httpx_mock.add_response(url=self.collect_url(12345), json={"id": 12345})
        self.httpx_mock.add_response(
            url=self.collect_url(12346), status_code=402, json={"detail": "Insufficient credits"}
        )

        found = self.client.agentic_search.get_query_by_nl_query(PROMPT, entity="company")
        first = self.client.company_multi_source.search_and_collect(
            found.query, sort=found.sort, max_records=2, requests_per_second=1000
        )

        assert isinstance(first.stopped_by, PaymentRequiredError)
        assert first.records == {12345: {"id": 12345}}

        self.httpx_mock.add_response(url=self.collect_url(12346), json={"id": 12346})

        rest = self.client.company_multi_source.search_and_collect(
            found.query,
            sort=found.sort,
            max_records=2 - len(first.records),
            requests_per_second=1000,
            resume=first.resume,
        )

        collected = [request.url.path for request in requests_sent(self.httpx_mock) if "/collect/" in request.url.path]
        assert rest.records == {12346: {"id": 12346}}
        assert collected.count("/cdapi/v2/company_multi_source/collect/12345") == 1


class TestBaseUrl:
    @pytest.mark.parametrize(
        ("base_url", "host"),
        [
            ("https://api.example.com/", "https://api.example.com"),
            ("https://gateway.example.com/coresignal", "https://gateway.example.com/coresignal"),
        ],
    )
    def test_both_apis_are_reached_under_the_base_url(self, httpx_mock: HTTPXMock, base_url: str, host: str) -> None:
        httpx_mock.add_response(method="POST", url=f"{host}/asapi/v1/fast", json=GENERATED)
        httpx_mock.add_response(
            method="POST", url=f"{host}/cdapi/v2/company_multi_source/search/es_dsl?items_per_page=1", json=[]
        )

        with Coresignal(api_key="test-key", base_url=base_url, max_retries=0) as client:
            client.agentic_search.get_query_by_nl_query(PROMPT, entity="company")

        assert len(httpx_mock.get_requests()) == 2


class TestNlQueryResult:
    def test_the_result_cannot_be_changed(self) -> None:
        result = NlQueryResult(
            entity="company",
            query=QUERY,
            sort="id",
            total_results=1,
            credits_remaining=980,
            search_error=None,
        )

        with pytest.raises(dataclasses.FrozenInstanceError):
            result.sort = "_score"  # type: ignore[misc]
