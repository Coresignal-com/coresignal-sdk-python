import json
from collections.abc import Iterator

import httpx
import pytest
from pytest_httpx import HTTPXMock

from coresignal import (
    Coresignal,
    CreditLimitError,
    EmployeeMultiSource,
    NotFoundError,
    PaymentRequiredError,
    RequestValidationError,
)
from coresignal.types.employee_multi_source import MultiSourceEmployeeFilters

BASE_URL = "https://api.example.com"
API = f"{BASE_URL}/cdapi/v2/employee_multi_source"
PROFILE_URL = "https://www.example.com/in/jane-doe"
EMPLOYEE = {
    "id": 67890,
    "full_name": "Jane Doe",
    "headline": "Software Engineer at Example Inc",
    "location_country": "Lithuania",
    "active_experience_title": "Software Engineer",
}
PREVIEW = {"id": 67890, "full_name": "Jane Doe", "headline": "Software Engineer at Example Inc", "_score": 4.2}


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
            method="GET", url=f"{API}/collect/67890", json=EMPLOYEE, headers={"x-credits-remaining": "980"}
        )

        result = self.client.employee_multi_source.collect(67890)

        assert result.data == EMPLOYEE
        assert result.credits_remaining == 980
        assert not sent(httpx_mock).url.params

    def test_collect_by_shorthand_name(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(method="GET", url=f"{API}/collect/jane-doe", json=EMPLOYEE)

        assert self.client.employee_multi_source.collect(" jane-doe ").data["id"] == 67890

    def test_collect_by_profile_url_keeps_its_slashes(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(json=EMPLOYEE)

        self.client.employee_multi_source.collect(PROFILE_URL)

        assert (
            sent(httpx_mock).url.raw_path
            == b"/cdapi/v2/employee_multi_source/collect/https%3A//www.example.com/in/jane-doe"
        )

    def test_collect_leaves_out_the_fragment_of_a_profile_url(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(json=EMPLOYEE)

        self.client.employee_multi_source.collect(f"{PROFILE_URL}/#experience")

        assert (
            sent(httpx_mock).url.raw_path
            == b"/cdapi/v2/employee_multi_source/collect/https%3A//www.example.com/in/jane-doe/"
        )

    def test_collect_rejects_a_value_that_is_only_a_fragment(self, httpx_mock: HTTPXMock) -> None:
        with pytest.raises(ValueError, match="fragment"):
            self.client.employee_multi_source.collect("#experience")

        assert not httpx_mock.get_requests()

    def test_collect_escapes_the_shorthand_name(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(json=EMPLOYEE)

        self.client.employee_multi_source.collect("józef?doe")

        assert sent(httpx_mock).url.raw_path == b"/cdapi/v2/employee_multi_source/collect/j%C3%B3zef%3Fdoe"

    @pytest.mark.parametrize("employee", ["", "   "])
    def test_collect_rejects_an_empty_name_without_a_request(self, employee: str) -> None:
        with pytest.raises(ValueError, match="employee"):
            self.client.employee_multi_source.collect(employee)

    @pytest.mark.parametrize("employee", ["../enrich", "../../company_multi_source/collect/1"])
    def test_collect_rejects_dot_segments_without_a_request(self, httpx_mock: HTTPXMock, employee: str) -> None:
        with pytest.raises(ValueError, match="path segment"):
            self.client.employee_multi_source.collect(employee)

        assert not httpx_mock.get_requests()

    def test_collect_sends_fields_and_bundles_as_repeated_parameters(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(json={"id": 67890})

        self.client.employee_multi_source.collect(
            67890, fields=["id", "full_name"], bundle=["core_employee_data", "career_intelligence"]
        )

        params = sent(httpx_mock).url.params
        assert params.get_list("fields") == ["id", "full_name"]
        assert params.get_list("bundle") == ["core_employee_data", "career_intelligence"]

    def test_collect_raises_not_found(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(status_code=404, json={"detail": "Employee not found"})

        with pytest.raises(NotFoundError, match="Employee not found"):
            self.client.employee_multi_source.collect(99999)


class TestEnrich:
    client: Coresignal

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal) -> None:
        self.client = client

    def test_enrich_sends_the_profile_url(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(method="GET", json=EMPLOYEE)

        result = self.client.employee_multi_source.enrich(social_url=f"  {PROFILE_URL} ", fields=["id"])

        request = sent(httpx_mock)
        assert request.url.path == "/cdapi/v2/employee_multi_source/enrich"
        assert request.url.params.get_list("social_url") == [PROFILE_URL]
        assert request.url.params.get_list("fields") == ["id"]
        assert result.data == EMPLOYEE

    @pytest.mark.parametrize("social_url", ["", "   "])
    def test_enrich_rejects_a_blank_url_without_a_request(self, social_url: str) -> None:
        with pytest.raises(ValueError, match="social_url"):
            self.client.employee_multi_source.enrich(social_url=social_url)

    def test_enrich_leaves_checking_the_url_to_the_api(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(json=EMPLOYEE)

        self.client.employee_multi_source.enrich(social_url="jane-doe")

        assert dict(sent(httpx_mock).url.params) == {"social_url": "jane-doe"}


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
            json=[67890, 67891],
            headers={"x-next-page-after": "67891", "x-total-results": "2"},
        )

        result = self.client.employee_multi_source.search_es_dsl(
            {"match": {"headline": "engineer"}},
            sort=["_score"],
            items_per_page=2,
            after="67889",
        )

        request = sent(self.httpx_mock)
        assert request.url.path == "/cdapi/v2/employee_multi_source/search/es_dsl"
        assert dict(request.url.params) == {"items_per_page": "2", "after": "67889"}
        assert json.loads(request.content) == {"query": {"match": {"headline": "engineer"}}, "sort": ["_score"]}
        assert result.data == [67890, 67891]
        assert result.next_page_after == "67891"
        assert result.total_results == 2

    def test_search_es_dsl_sends_only_the_query_by_default(self) -> None:
        self.httpx_mock.add_response(json=[])

        self.client.employee_multi_source.search_es_dsl({"match_all": {}})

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

        result = self.client.employee_multi_source.search_es_dsl_preview(
            {"match_all": {}}, sort="id", page=1, snapshot=True
        )

        request = sent(self.httpx_mock)
        assert request.url.path == "/cdapi/v2/employee_multi_source/search/es_dsl/preview"
        assert dict(request.url.params) == {"page": "1", "snapshot": "true"}
        assert json.loads(request.content) == {"query": {"match_all": {}}, "sort": ["id"]}
        assert result.data[0]["_score"] == 4.2
        assert result.snapshot_token == "snapshot-1"  # noqa: S105

    def test_search_es_dsl_preview_continues_a_snapshot(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[PREVIEW])

        self.client.employee_multi_source.search_es_dsl_preview(
            {"match_all": {}},
            page=2,
            snapshot_token="snapshot-1",  # noqa: S106
        )

        assert dict(sent(self.httpx_mock).url.params) == {"page": "2", "snapshot_token": "snapshot-1"}


class TestSearchFilter:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_search_filter_sends_the_filters_and_sort(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[67890])

        result = self.client.employee_multi_source.search_filter(
            location_country="Lithuania",
            active_experience_title="Data Engineer",
            items_per_page=10,
            sort="last_updated",
        )

        request = sent(self.httpx_mock)
        assert request.url.path == "/cdapi/v2/employee_multi_source/search/filter"
        assert dict(request.url.params) == {"items_per_page": "10", "sort": "last_updated"}
        assert json.loads(request.content) == {
            "location_country": "Lithuania",
            "active_experience_title": "Data Engineer",
        }
        assert result.data == [67890]

    def test_search_filter_takes_filters_from_a_dict(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[67890])
        filters: MultiSourceEmployeeFilters = {"is_working": True, "location_city": ["Vilnius", "Kaunas"]}

        self.client.employee_multi_source.search_filter(**filters)

        request = sent(self.httpx_mock)
        assert not request.url.params
        assert json.loads(request.content) == {"is_working": True, "location_city": ["Vilnius", "Kaunas"]}

    def test_search_filter_sends_a_filter_set_to_none_as_null(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[])

        self.client.employee_multi_source.search_filter(full_name=None, headline="Engineer")

        assert json.loads(sent(self.httpx_mock).content) == {"full_name": None, "headline": "Engineer"}

    def test_search_filter_leaves_refusing_none_on_exclude_filters_to_the_api(self) -> None:
        self.httpx_mock.add_response(method="POST", status_code=422, json={"detail": "The request was refused."})

        with pytest.raises(RequestValidationError, match="The request was refused"):
            self.client.employee_multi_source.search_filter(exclude_headline=None)

        assert json.loads(sent(self.httpx_mock).content) == {"exclude_headline": None}

    def test_search_filter_without_filters_sends_an_empty_body(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[])

        self.client.employee_multi_source.search_filter(items_per_page=5)

        assert not json.loads(sent(self.httpx_mock).content)


class TestSearchFilterPreview:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_search_filter_preview_continues_a_snapshot(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[PREVIEW])

        result = self.client.employee_multi_source.search_filter_preview(
            headline="Engineer",
            page=2,
            snapshot_token="snapshot-1",  # noqa: S106
        )

        request = sent(self.httpx_mock)
        assert request.url.path == "/cdapi/v2/employee_multi_source/search/filter/preview"
        assert dict(request.url.params) == {"page": "2", "snapshot_token": "snapshot-1"}
        assert json.loads(request.content) == {"headline": "Engineer"}
        assert result.data == [PREVIEW]

    def test_search_filter_preview_sends_a_filter_set_to_none_as_null(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[])

        self.client.employee_multi_source.search_filter_preview(full_name=None, headline="Engineer", page=1)

        assert json.loads(sent(self.httpx_mock).content) == {"full_name": None, "headline": "Engineer"}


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
                        "field": "active_experience_title",
                        "original": "software engineer",
                        "synonym": "software developer",
                        "score": 0.96,
                        "boosted": True,
                    },
                ],
            },
            "results": [67890],
        }
        self.httpx_mock.add_response(method="POST", json=body, headers={"x-next-page-after": "67890"})

        result = self.client.employee_multi_source.semantic_search_es_dsl(
            {"match_phrase": {"active_experience_title": "software engineer"}},
            items_per_page=5,
            after="67880",
            threshold=0.8,
            boost=0.2,
        )

        request = sent(self.httpx_mock)
        assert request.url.path == "/cdapi/v2/employee_multi_source/semantic_search/es_dsl"
        assert dict(request.url.params) == {"items_per_page": "5", "threshold": "0.8", "boost": "0.2", "after": "67880"}
        assert json.loads(request.content) == {
            "query": {"match_phrase": {"active_experience_title": "software engineer"}}
        }
        assert result.data == body
        assert result.next_page_after == "67890"


class TestEndpointGroup:
    client: Coresignal

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal) -> None:
        self.client = client

    def test_client_exposes_the_employee_endpoints(self) -> None:
        assert isinstance(self.client.employee_multi_source, EmployeeMultiSource)

    def test_endpoint_functions_pass_per_request_settings(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(json=EMPLOYEE)

        self.client.employee_multi_source.collect(67890, timeout=90)

        assert sent(httpx_mock).extensions["timeout"]["read"] == 90.0


class TestIterators:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_iter_search_es_dsl_follows_the_cursor_to_the_last_page(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[67890, 67891], headers={"x-next-page-after": "67891"})
        self.httpx_mock.add_response(method="POST", json=[67892])

        found = list(self.client.employee_multi_source.iter_search_es_dsl({"match_all": {}}, items_per_page=2))

        first, second = self.httpx_mock.get_requests()
        assert found == [67890, 67891, 67892]
        assert dict(first.url.params) == {"items_per_page": "2"}
        assert dict(second.url.params) == {"items_per_page": "2", "after": "67891"}
        assert json.loads(second.content) == {"query": {"match_all": {}}}

    def test_iter_search_es_dsl_preview_pages_on_one_snapshot(self) -> None:
        self.httpx_mock.add_response(
            method="POST",
            json=[{"id": 67890, "full_name": "First"}],
            headers={"x-total-results": "2", "x-snapshot-token": "snapshot-1"},
        )
        self.httpx_mock.add_response(method="POST", json=[{"id": 67891}], headers={"x-total-results": "2"})

        found = [item["id"] for item in self.client.employee_multi_source.iter_search_es_dsl_preview({"match_all": {}})]

        first, second = self.httpx_mock.get_requests()
        assert found == [67890, 67891]
        assert first.url.path.endswith("/search/es_dsl/preview")
        assert dict(first.url.params) == {"page": "1", "snapshot": "true"}
        assert dict(second.url.params) == {"page": "2", "snapshot_token": "snapshot-1"}

    def test_iter_semantic_search_es_dsl_keeps_threshold_and_boost_on_every_page(self) -> None:
        self.httpx_mock.add_response(
            method="POST", json={"metadata": {}, "results": [67890]}, headers={"x-next-page-after": "67890"}
        )
        self.httpx_mock.add_response(method="POST", json={"metadata": {}, "results": [67891]})

        found = list(
            self.client.employee_multi_source.iter_semantic_search_es_dsl({"match_all": {}}, threshold=0.8, boost=0.2)
        )

        first, second = self.httpx_mock.get_requests()
        assert found == [67890, 67891]
        assert first.url.path.endswith("/semantic_search/es_dsl")
        assert dict(first.url.params) == {"threshold": "0.8", "boost": "0.2"}
        assert dict(second.url.params) == {"threshold": "0.8", "boost": "0.2", "after": "67890"}

    def test_iter_search_filter_sends_the_filters_on_every_page(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[67890], headers={"x-next-page-after": "67890"})
        self.httpx_mock.add_response(method="POST", json=[67891])

        found = list(self.client.employee_multi_source.iter_search_filter(headline="Engineer", sort="id"))

        first, second = self.httpx_mock.get_requests()
        assert found == [67890, 67891]
        assert first.url.path.endswith("/search/filter")
        assert dict(second.url.params) == {"sort": "id", "after": "67890"}
        assert json.loads(first.content) == json.loads(second.content) == {"headline": "Engineer"}

    def test_iter_search_filter_preview_stops_at_max_pages(self) -> None:
        self.httpx_mock.add_response(
            method="POST", json=[PREVIEW], headers={"x-total-results": "40", "x-snapshot-token": "snapshot-1"}
        )

        found = list(self.client.employee_multi_source.iter_search_filter_preview(headline="Engineer", max_pages=1))

        (request,) = self.httpx_mock.get_requests()
        assert found == [PREVIEW]
        assert request.url.path.endswith("/search/filter/preview")
        assert dict(request.url.params) == {"page": "1"}
        assert json.loads(request.content) == {"headline": "Engineer"}


class TestCollectMany:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_collect_many_collects_each_id_once_and_keeps_going_after_a_404(self) -> None:
        self.httpx_mock.add_response(url=f"{API}/collect/67890?fields=id", json={"id": 67890})
        self.httpx_mock.add_response(
            url=f"{API}/collect/67891?fields=id", status_code=404, json={"detail": "Not found"}
        )
        self.httpx_mock.add_response(url=f"{API}/collect/67892?fields=id", json={"id": 67892})

        result = self.client.employee_multi_source.collect_many([67890, 67891, 67890, 67892], fields=["id"])

        assert len(self.httpx_mock.get_requests()) == 3
        assert result.records == {67890: {"id": 67890}, 67892: {"id": 67892}}
        assert isinstance(result.errors[67891], NotFoundError)
        assert not result.not_collected

    def test_collect_many_stops_at_a_402_halfway(self) -> None:
        self.httpx_mock.add_response(url=f"{API}/collect/67890", json={"id": 67890})
        self.httpx_mock.add_response(
            url=f"{API}/collect/67891", status_code=402, json={"detail": "Billing: Insufficient credits"}
        )

        result = self.client.employee_multi_source.collect_many([67890, 67891, 67892])

        assert len(self.httpx_mock.get_requests()) == 2
        assert result.records == {67890: {"id": 67890}}
        assert isinstance(result.errors[67891], PaymentRequiredError)
        assert result.not_collected == [67892]

    def test_collect_many_stops_before_a_collect_that_would_go_over_max_credits(self) -> None:
        self.httpx_mock.add_response(url=f"{API}/collect/67890", json={"id": 67890}, headers={"x-credits-charged": "2"})

        result = self.client.employee_multi_source.collect_many([67890, 67891], max_credits=3)

        assert len(self.httpx_mock.get_requests()) == 1
        assert result.not_collected == [67891]
        assert isinstance(result.stopped_by, CreditLimitError)


class TestSearchAndCollect:
    def test_search_and_collect_stops_before_a_collect_that_would_go_over_max_credits(
        self, client: Coresignal, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(method="POST", url=f"{API}/search/es_dsl?items_per_page=2", json=[67890, 67891])
        httpx_mock.add_response(url=f"{API}/collect/67890", json={"id": 67890}, headers={"x-credits-charged": "2"})

        result = client.employee_multi_source.search_and_collect(
            {"match_all": {}}, sort="id", max_records=2, max_credits=3, requests_per_second=1000
        )

        assert isinstance(result.stopped_by, CreditLimitError)
        assert result.resume is not None
        assert result.resume.pending == (67891,)

    def test_search_filter_and_collect_stops_before_a_collect_that_would_go_over_max_credits(
        self, client: Coresignal, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(method="POST", url=f"{API}/search/filter?items_per_page=2&sort=id", json=[67890, 67891])
        httpx_mock.add_response(url=f"{API}/collect/67890", json={"id": 67890}, headers={"x-credits-charged": "2"})

        result = client.employee_multi_source.search_filter_and_collect(
            sort="id", max_records=2, max_credits=3, requests_per_second=1000, location_country="Lithuania"
        )

        assert isinstance(result.stopped_by, CreditLimitError)
        assert result.resume is not None
        assert result.resume.pending == (67891,)

    def test_search_and_collect_searches_with_the_sort_and_collects_the_matches_in_order(
        self, client: Coresignal, httpx_mock: HTTPXMock
    ) -> None:
        query = {"match_phrase": {"headline": "data engineer"}}
        httpx_mock.add_response(
            method="POST",
            url=f"{API}/search/es_dsl?items_per_page=2",
            json=[67890, 67891],
            headers={"x-total-results": "2"},
        )
        httpx_mock.add_response(url=f"{API}/collect/67890?fields=id&bundle=core_employee_data", json={"id": 67890})
        httpx_mock.add_response(url=f"{API}/collect/67891?fields=id&bundle=core_employee_data", json={"id": 67891})

        result = client.employee_multi_source.search_and_collect(
            query,
            sort="_score",
            max_records=2,
            fields=["id"],
            bundle=["core_employee_data"],
            requests_per_second=1000,
        )

        search = httpx_mock.get_requests()[0]
        assert json.loads(search.content) == {"query": query, "sort": ["_score"]}
        assert result.records == {67890: {"id": 67890}, 67891: {"id": 67891}}
        assert result.total_results == 2
        assert result.resume is None

    def test_search_filter_and_collect_sends_the_filters_and_sort_and_collects_in_order(
        self, client: Coresignal, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            method="POST",
            url=f"{API}/search/filter?items_per_page=2&sort=last_updated",
            json=[67890, 67891],
            headers={"x-total-results": "2"},
        )
        httpx_mock.add_response(url=f"{API}/collect/67890?fields=id&bundle=core_employee_data", json={"id": 67890})
        httpx_mock.add_response(url=f"{API}/collect/67891?fields=id&bundle=core_employee_data", json={"id": 67891})

        result = client.employee_multi_source.search_filter_and_collect(
            sort="last_updated",
            max_records=2,
            fields=["id"],
            bundle=["core_employee_data"],
            requests_per_second=1000,
            location_country="Lithuania",
        )

        search = httpx_mock.get_requests()[0]
        assert json.loads(search.content) == {"location_country": "Lithuania"}
        assert result.records == {67890: {"id": 67890}, 67891: {"id": 67891}}
        assert result.total_results == 2
        assert result.resume is None

    def test_search_filter_and_collect_refuses_a_resume_from_other_filters_without_a_request(
        self, client: Coresignal, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(method="POST", url=f"{API}/search/filter?items_per_page=1&sort=id", json=[67890, 67891])
        httpx_mock.add_response(url=f"{API}/collect/67890", json={"id": 67890})
        first = client.employee_multi_source.search_filter_and_collect(
            sort="id", max_records=1, requests_per_second=1000, location_country="Lithuania"
        )

        with pytest.raises(ValueError, match="another search"):
            client.employee_multi_source.search_filter_and_collect(
                sort="id", max_records=1, resume=first.resume, location_country="Latvia"
            )

        assert len(httpx_mock.get_requests()) == 2
