import json
from collections.abc import Iterator

import httpx
import pytest
from pytest_httpx import HTTPXMock

from coresignal import Coresignal, CreditLimitError, JobMultiSource, NotFoundError, PaymentRequiredError

BASE_URL = "https://api.example.com"
API = f"{BASE_URL}/cdapi/v2/job_multi_source"
JOB = {
    "id": 424242,
    "title": "Backend Engineer",
    "company_name": "Example Inc",
    "location": "Vilnius, Lithuania",
    "company_ids": {"li_company_id": 12345},
}
PREVIEW = {"id": 424242, "title": "Backend Engineer", "company_name": "Example Inc", "_score": 3.1}


class WholeNumber:
    def __init__(self, value: int) -> None:
        self.value = value

    def __index__(self) -> int:
        return self.value


@pytest.fixture(name="client")
def fixture_client() -> Iterator[Coresignal]:
    with Coresignal(api_key="test-key", base_url=BASE_URL, max_retries=0) as client:
        yield client


def sent(httpx_mock: HTTPXMock) -> httpx.Request:
    request = httpx_mock.get_request()
    assert request is not None
    return request


class TestCollect:
    client: Coresignal

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal) -> None:
        self.client = client

    def test_collect_by_id_returns_the_record_unchanged(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(
            method="GET", url=f"{API}/collect/424242", json=JOB, headers={"x-credits-remaining": "980"}
        )

        result = self.client.job_multi_source.collect(424242)

        assert result.data == JOB
        assert result.credits_remaining == 980
        assert not sent(httpx_mock).url.params

    def test_collect_sends_fields_as_repeated_parameters(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(json={"id": 424242, "title": "Backend Engineer"})

        self.client.job_multi_source.collect(424242, fields=["id", "title"])

        assert sent(httpx_mock).url.params.get_list("fields") == ["id", "title"]

    @pytest.mark.parametrize("job_id", [424242, "424242", " 424242 ", "0424242", WholeNumber(424242)])
    def test_collect_accepts_integers_and_strings_of_digits(self, httpx_mock: HTTPXMock, job_id: int | str) -> None:
        httpx_mock.add_response(json=JOB)

        self.client.job_multi_source.collect(job_id)

        assert sent(httpx_mock).url.raw_path == b"/cdapi/v2/job_multi_source/collect/424242"

    @pytest.mark.parametrize(
        "job_id",
        [0, -1, True, False, 4.2, "", "0", "-5", "4.2", "backend-engineer", "../enrich", "²", "٤٢", "\uff17\uff15"],
    )
    def test_collect_rejects_anything_but_a_positive_whole_number_without_a_request(
        self, httpx_mock: HTTPXMock, job_id: object
    ) -> None:
        with pytest.raises(ValueError, match="job_id"):
            self.client.job_multi_source.collect(job_id)  # type: ignore[arg-type]

        assert not httpx_mock.get_requests()

    def test_collect_raises_not_found(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(status_code=404, json={"detail": "Job not found"})

        with pytest.raises(NotFoundError, match="Job not found"):
            self.client.job_multi_source.collect(999999)


class TestSearchEsDsl:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_search_es_dsl_sends_the_query_and_paging(self) -> None:
        self.httpx_mock.add_response(
            method="POST",
            json=[424242, 424243],
            headers={"x-next-page-after": "424243", "x-total-results": "2"},
        )

        result = self.client.job_multi_source.search_es_dsl(
            {"match": {"title": "engineer"}},
            sort=["_score"],
            items_per_page=2,
            after="424241",
        )

        request = sent(self.httpx_mock)
        assert request.url.path == "/cdapi/v2/job_multi_source/search/es_dsl"
        assert dict(request.url.params) == {"items_per_page": "2", "after": "424241"}
        assert json.loads(request.content) == {"query": {"match": {"title": "engineer"}}, "sort": ["_score"]}
        assert result.data == [424242, 424243]
        assert result.next_page_after == "424243"
        assert result.total_results == 2

    def test_search_es_dsl_sends_only_the_query_by_default(self) -> None:
        self.httpx_mock.add_response(json=[])

        self.client.job_multi_source.search_es_dsl({"match_all": {}})

        request = sent(self.httpx_mock)
        assert not request.url.params
        assert json.loads(request.content) == {"query": {"match_all": {}}}


class TestSearchEsDslPreview:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_search_es_dsl_preview_sends_snapshot_paging(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[PREVIEW], headers={"x-snapshot-token": "snapshot-1"})

        result = self.client.job_multi_source.search_es_dsl_preview({"match_all": {}}, sort="id", page=1, snapshot=True)

        request = sent(self.httpx_mock)
        assert request.url.path == "/cdapi/v2/job_multi_source/search/es_dsl/preview"
        assert dict(request.url.params) == {"page": "1", "snapshot": "true"}
        assert json.loads(request.content) == {"query": {"match_all": {}}, "sort": ["id"]}
        assert result.data[0]["_score"] == 3.1
        assert result.snapshot_token == "snapshot-1"  # noqa: S105

    def test_search_es_dsl_preview_continues_a_snapshot(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[PREVIEW])

        self.client.job_multi_source.search_es_dsl_preview(
            {"match_all": {}},
            page=2,
            snapshot_token="snapshot-1",  # noqa: S106
        )

        assert dict(sent(self.httpx_mock).url.params) == {"page": "2", "snapshot_token": "snapshot-1"}


class TestSemanticSearchEsDsl:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_semantic_search_es_dsl_returns_results_and_synonyms(self) -> None:
        body = {
            "metadata": {
                "threshold": 0.8,
                "synonyms_injected": [
                    {
                        "field": "title",
                        "original": "product manager",
                        "synonym": "product owner",
                        "score": 0.91,
                        "boosted": False,
                    },
                ],
            },
            "results": [424242],
        }
        self.httpx_mock.add_response(method="POST", json=body, headers={"x-next-page-after": "424242"})

        result = self.client.job_multi_source.semantic_search_es_dsl(
            {"match_phrase": {"title": "product manager"}},
            items_per_page=5,
            after="424240",
            threshold=0.8,
            boost=0.2,
        )

        request = sent(self.httpx_mock)
        assert request.url.path == "/cdapi/v2/job_multi_source/semantic_search/es_dsl"
        assert dict(request.url.params) == {
            "items_per_page": "5",
            "threshold": "0.8",
            "boost": "0.2",
            "after": "424240",
        }
        assert json.loads(request.content) == {"query": {"match_phrase": {"title": "product manager"}}}
        assert result.data == body
        assert result.next_page_after == "424242"


class TestEndpointGroup:
    client: Coresignal

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal) -> None:
        self.client = client

    def test_client_exposes_the_job_endpoints(self) -> None:
        assert isinstance(self.client.job_multi_source, JobMultiSource)

    def test_endpoint_functions_pass_per_request_settings(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(json=JOB)

        self.client.job_multi_source.collect(424242, timeout=90)

        assert sent(httpx_mock).extensions["timeout"]["read"] == 90.0


class TestIterators:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_iter_search_es_dsl_follows_the_cursor_to_the_last_page(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[424242, 424243], headers={"x-next-page-after": "424243"})
        self.httpx_mock.add_response(method="POST", json=[424244])

        found = list(self.client.job_multi_source.iter_search_es_dsl({"match_all": {}}, items_per_page=2))

        first, second = self.httpx_mock.get_requests()
        assert found == [424242, 424243, 424244]
        assert dict(first.url.params) == {"items_per_page": "2"}
        assert dict(second.url.params) == {"items_per_page": "2", "after": "424243"}
        assert json.loads(second.content) == {"query": {"match_all": {}}}

    def test_iter_search_es_dsl_preview_pages_on_one_snapshot(self) -> None:
        self.httpx_mock.add_response(
            method="POST",
            json=[{"id": 424242, "title": "First"}],
            headers={"x-total-results": "2", "x-snapshot-token": "snapshot-1"},
        )
        self.httpx_mock.add_response(method="POST", json=[{"id": 424243}], headers={"x-total-results": "2"})

        found = [item["id"] for item in self.client.job_multi_source.iter_search_es_dsl_preview({"match_all": {}})]

        first, second = self.httpx_mock.get_requests()
        assert found == [424242, 424243]
        assert first.url.path.endswith("/search/es_dsl/preview")
        assert dict(first.url.params) == {"page": "1", "snapshot": "true"}
        assert dict(second.url.params) == {"page": "2", "snapshot_token": "snapshot-1"}

    def test_iter_semantic_search_es_dsl_keeps_threshold_and_boost_on_every_page(self) -> None:
        self.httpx_mock.add_response(
            method="POST", json={"metadata": {}, "results": [424242]}, headers={"x-next-page-after": "424242"}
        )
        self.httpx_mock.add_response(method="POST", json={"metadata": {}, "results": [424243]})

        found = list(
            self.client.job_multi_source.iter_semantic_search_es_dsl({"match_all": {}}, threshold=0.8, boost=0.2)
        )

        first, second = self.httpx_mock.get_requests()
        assert found == [424242, 424243]
        assert first.url.path.endswith("/semantic_search/es_dsl")
        assert dict(first.url.params) == {"threshold": "0.8", "boost": "0.2"}
        assert dict(second.url.params) == {"threshold": "0.8", "boost": "0.2", "after": "424242"}


class TestCollectMany:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_collect_many_collects_each_id_once_and_keeps_going_after_a_404(self) -> None:
        self.httpx_mock.add_response(url=f"{API}/collect/424242?fields=id", json={"id": 424242})
        self.httpx_mock.add_response(
            url=f"{API}/collect/424243?fields=id", status_code=404, json={"detail": "Not found"}
        )
        self.httpx_mock.add_response(url=f"{API}/collect/424244?fields=id", json={"id": 424244})

        result = self.client.job_multi_source.collect_many([424242, 424243, 424242, 424244], fields=["id"])

        assert len(self.httpx_mock.get_requests()) == 3
        assert result.records == {424242: {"id": 424242}, 424244: {"id": 424244}}
        assert isinstance(result.errors[424243], NotFoundError)
        assert not result.not_collected

    def test_collect_many_stops_at_a_402_halfway(self) -> None:
        self.httpx_mock.add_response(url=f"{API}/collect/424242", json={"id": 424242})
        self.httpx_mock.add_response(
            url=f"{API}/collect/424243", status_code=402, json={"detail": "Billing: Insufficient credits"}
        )

        result = self.client.job_multi_source.collect_many([424242, 424243, 424244])

        assert len(self.httpx_mock.get_requests()) == 2
        assert result.records == {424242: {"id": 424242}}
        assert isinstance(result.errors[424243], PaymentRequiredError)
        assert result.not_collected == [424244]

    def test_collect_many_stops_before_a_collect_that_would_go_over_max_credits(self) -> None:
        self.httpx_mock.add_response(
            url=f"{API}/collect/424242", json={"id": 424242}, headers={"x-credits-charged": "1"}
        )

        result = self.client.job_multi_source.collect_many([424242, 424243], max_credits=1)

        assert len(self.httpx_mock.get_requests()) == 1
        assert result.not_collected == [424243]
        assert isinstance(result.stopped_by, CreditLimitError)

    def test_collect_many_reports_an_id_collect_does_not_accept(self) -> None:
        self.httpx_mock.add_response(url=f"{API}/collect/424242", json={"id": 424242})

        result = self.client.job_multi_source.collect_many(["424242", 424242, "backend-engineer"])

        assert len(self.httpx_mock.get_requests()) == 1
        assert result.records == {"424242": {"id": 424242}}
        assert isinstance(result.errors["backend-engineer"], ValueError)


class TestSearchAndCollect:
    def test_search_and_collect_stops_before_a_collect_that_would_go_over_max_credits(
        self, client: Coresignal, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(method="POST", url=f"{API}/search/es_dsl?items_per_page=2", json=[424242, 424243])
        httpx_mock.add_response(url=f"{API}/collect/424242", json={"id": 424242}, headers={"x-credits-charged": "1"})

        result = client.job_multi_source.search_and_collect(
            {"match_all": {}}, sort="id", max_records=2, max_credits=1, requests_per_second=1000
        )

        assert isinstance(result.stopped_by, CreditLimitError)
        assert result.resume is not None
        assert result.resume.pending == (424243,)

    def test_search_and_collect_searches_with_the_sort_and_collects_the_matches_in_order(
        self, client: Coresignal, httpx_mock: HTTPXMock
    ) -> None:
        query = {"match_phrase": {"title": "product manager"}}
        httpx_mock.add_response(
            method="POST",
            url=f"{API}/search/es_dsl?items_per_page=2",
            json=[424242, 424243, 424244],
            headers={"x-next-page-after": "424244", "x-total-results": "9"},
        )
        httpx_mock.add_response(url=f"{API}/collect/424242?fields=id", json={"id": 424242})
        httpx_mock.add_response(url=f"{API}/collect/424243?fields=id", json={"id": 424243})

        result = client.job_multi_source.search_and_collect(
            query, sort="id", max_records=2, fields=["id"], requests_per_second=1000
        )

        search = httpx_mock.get_requests()[0]
        assert json.loads(search.content) == {"query": query, "sort": ["id"]}
        assert result.records == {424242: {"id": 424242}, 424243: {"id": 424243}}
        assert result.total_results == 9
        assert result.resume is not None
        assert result.resume.pending == (424244,)
