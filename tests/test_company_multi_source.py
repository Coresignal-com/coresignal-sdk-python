import json
from collections.abc import Iterator

import httpx
import pytest
from pytest_httpx import HTTPXMock

from coresignal import (
    CompanyMultiSource,
    Coresignal,
    CreditLimitError,
    NotFoundError,
    PaymentRequiredError,
    RequestValidationError,
    ServerError,
)
from coresignal.types import SemanticSearchResult
from coresignal.types.company_multi_source import MultiSourceCompanyFilters

BASE_URL = "https://api.example.com"
API = f"{BASE_URL}/cdapi/v2/company_multi_source"
COMPANY = {
    "id": 12345,
    "company_name": "Example Inc",
    "website": "https://example.com",
    "hq_country": "Lithuania",
    "employees_count": 42,
    "industry": "Software Development",
}
PREVIEW = {"id": 12345, "company_name": "Example Inc", "website": "https://example.com", "_score": 7.5}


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
            method="GET",
            url=f"{API}/collect/12345",
            json=COMPANY,
            headers={"x-credits-remaining": "980", "x-credits-charged": "20"},
        )

        result = self.client.company_multi_source.collect(12345)

        assert result.data == COMPANY
        assert result.credits_remaining == 980
        assert result.credits_charged == 20
        assert not sent(httpx_mock).url.params

    def test_collect_by_shorthand_name(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(method="GET", url=f"{API}/collect/example-inc", json=COMPANY)

        assert self.client.company_multi_source.collect(" example-inc ").data["id"] == 12345

    def test_collect_by_profile_url_keeps_its_slashes(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(json=COMPANY)

        self.client.company_multi_source.collect("https://www.example.com/company/example-inc")

        assert (
            sent(httpx_mock).url.raw_path
            == b"/cdapi/v2/company_multi_source/collect/https%3A//www.example.com/company/example-inc"
        )

    def test_collect_leaves_out_the_fragment_of_a_profile_url(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(json=COMPANY)

        self.client.company_multi_source.collect("https://www.example.com/company/example-inc#about")

        assert (
            sent(httpx_mock).url.raw_path
            == b"/cdapi/v2/company_multi_source/collect/https%3A//www.example.com/company/example-inc"
        )

    def test_collect_escapes_the_shorthand_name(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(json=COMPANY)

        self.client.company_multi_source.collect("café?inc")

        assert sent(httpx_mock).url.raw_path == b"/cdapi/v2/company_multi_source/collect/caf%C3%A9%3Finc"

    @pytest.mark.parametrize("company", ["", "   "])
    def test_collect_rejects_an_empty_name_without_a_request(self, company: str) -> None:
        with pytest.raises(ValueError, match="company"):
            self.client.company_multi_source.collect(company)

    @pytest.mark.parametrize("company", ["../enrich", "../../employee_multi_source/collect/1"])
    def test_collect_rejects_dot_segments_without_a_request(self, httpx_mock: HTTPXMock, company: str) -> None:
        with pytest.raises(ValueError, match="path segment"):
            self.client.company_multi_source.collect(company)

        assert not httpx_mock.get_requests()

    def test_collect_sends_fields_and_bundles_as_repeated_parameters(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(json={"id": 12345})

        self.client.company_multi_source.collect(12345, fields=["id", "company_name"], bundle=["core_company_data"])

        params = sent(httpx_mock).url.params
        assert params.get_list("fields") == ["id", "company_name"]
        assert params.get_list("bundle") == ["core_company_data"]

    def test_collect_raises_not_found(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(status_code=404, json={"detail": "Company not found"})

        with pytest.raises(NotFoundError, match="Company not found"):
            self.client.company_multi_source.collect(99999)


class TestEnrich:
    client: Coresignal

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal) -> None:
        self.client = client

    @pytest.mark.parametrize(
        ("website", "social_url"),
        [("example.com", None), (None, "https://www.example.com/company/example-inc")],
    )
    def test_enrich_sends_one_identifier(
        self, httpx_mock: HTTPXMock, website: str | None, social_url: str | None
    ) -> None:
        httpx_mock.add_response(method="GET", json=COMPANY)

        result = self.client.company_multi_source.enrich(website=website, social_url=social_url)

        request = sent(httpx_mock)
        expected = {"website": website} if website else {"social_url": social_url}
        assert request.url.path == "/cdapi/v2/company_multi_source/enrich"
        assert dict(request.url.params) == expected
        assert result.data == COMPANY

    def test_enrich_strips_the_identifier_before_sending(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(method="GET", json=COMPANY)

        self.client.company_multi_source.enrich(website="  example.com ", social_url="  ")

        assert dict(sent(httpx_mock).url.params) == {"website": "example.com"}

    @pytest.mark.parametrize(
        ("website", "social_url"),
        [
            (None, None),
            ("example.com", "https://example.com/x"),
            ("", None),
            ("  ", None),
            (None, "  "),
            ("", "  "),
        ],
    )
    def test_enrich_needs_exactly_one_identifier(self, website: str | None, social_url: str | None) -> None:
        with pytest.raises(ValueError, match="exactly one"):
            self.client.company_multi_source.enrich(website=website, social_url=social_url)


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
            json=[12345, 12346],
            headers={"x-next-page-after": "12346", "x-total-results": "2"},
        )

        result = self.client.company_multi_source.search_es_dsl(
            {"match": {"company_name": "example"}},
            sort=["_score"],
            items_per_page=2,
            after="12344",
        )

        request = sent(self.httpx_mock)
        assert request.url.path == "/cdapi/v2/company_multi_source/search/es_dsl"
        assert dict(request.url.params) == {"items_per_page": "2", "after": "12344"}
        assert json.loads(request.content) == {"query": {"match": {"company_name": "example"}}, "sort": ["_score"]}
        assert result.data == [12345, 12346]
        assert result.next_page_after == "12346"
        assert result.total_results == 2

    def test_search_es_dsl_accepts_a_single_sort_field(self) -> None:
        self.httpx_mock.add_response(json=[])

        self.client.company_multi_source.search_es_dsl({"match_all": {}}, sort="id")

        assert json.loads(sent(self.httpx_mock).content) == {"query": {"match_all": {}}, "sort": ["id"]}

    def test_search_es_dsl_sends_only_the_query_by_default(self) -> None:
        self.httpx_mock.add_response(json=[], headers={"x-next-page-after": "None"})

        result = self.client.company_multi_source.search_es_dsl({"match_all": {}})

        request = sent(self.httpx_mock)
        assert not request.url.params
        assert json.loads(request.content) == {"query": {"match_all": {}}}
        assert result.next_page_after is None


class TestSearchEsDslPreview:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_search_es_dsl_preview_sends_snapshot_paging(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[PREVIEW], headers={"x-snapshot-token": "snapshot-1"})

        result = self.client.company_multi_source.search_es_dsl_preview({"match_all": {}}, page=1, snapshot=True)

        request = sent(self.httpx_mock)
        assert request.url.path == "/cdapi/v2/company_multi_source/search/es_dsl/preview"
        assert dict(request.url.params) == {"page": "1", "snapshot": "true"}
        assert result.data[0]["_score"] == 7.5
        assert result.snapshot_token == "snapshot-1"  # noqa: S105


class TestSearchFilter:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_search_filter_sends_the_filters_and_sort(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[12345])

        result = self.client.company_multi_source.search_filter(
            hq_country_iso2="US",
            industry="Software Development",
            items_per_page=10,
            sort="last_updated",
        )

        request = sent(self.httpx_mock)
        assert request.url.path == "/cdapi/v2/company_multi_source/search/filter"
        assert dict(request.url.params) == {"items_per_page": "10", "sort": "last_updated"}
        assert json.loads(request.content) == {"hq_country_iso2": "US", "industry": "Software Development"}
        assert result.data == [12345]

    def test_search_filter_takes_filters_from_a_dict(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[12345])
        filters: MultiSourceCompanyFilters = {"name": "Example", "hq_country_iso2": ["US", "GB"]}

        self.client.company_multi_source.search_filter(**filters)

        request = sent(self.httpx_mock)
        assert not request.url.params
        assert json.loads(request.content) == {"name": "Example", "hq_country_iso2": ["US", "GB"]}

    def test_search_filter_sends_a_filter_set_to_none_as_null(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[])

        self.client.company_multi_source.search_filter(name=None, industry="Software")

        assert json.loads(sent(self.httpx_mock).content) == {"name": None, "industry": "Software"}

    def test_search_filter_leaves_refusing_none_on_exclude_filters_to_the_api(self) -> None:
        self.httpx_mock.add_response(method="POST", status_code=422, json={"detail": "The request was refused."})

        with pytest.raises(RequestValidationError, match="The request was refused"):
            self.client.company_multi_source.search_filter(exclude_name=None)

        assert json.loads(sent(self.httpx_mock).content) == {"exclude_name": None}

    def test_search_filter_without_filters_sends_an_empty_body(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[])

        self.client.company_multi_source.search_filter(items_per_page=5)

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

        result = self.client.company_multi_source.search_filter_preview(
            name="Example",
            page=2,
            snapshot_token="snapshot-1",  # noqa: S106
        )

        request = sent(self.httpx_mock)
        assert request.url.path == "/cdapi/v2/company_multi_source/search/filter/preview"
        assert dict(request.url.params) == {"page": "2", "snapshot_token": "snapshot-1"}
        assert json.loads(request.content) == {"name": "Example"}
        assert result.data == [PREVIEW]

    def test_search_filter_preview_sends_a_filter_set_to_none_as_null(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[])

        self.client.company_multi_source.search_filter_preview(name=None, industry="Software", page=1)

        assert json.loads(sent(self.httpx_mock).content) == {"name": None, "industry": "Software"}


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
                        "field": "active_job_postings.job_posting_title",
                        "original": "software engineer",
                        "synonym": "software developer",
                        "score": 0.96,
                        "boosted": False,
                    },
                ],
            },
            "results": [12345],
        }
        self.httpx_mock.add_response(method="POST", json=body)

        result = self.client.company_multi_source.semantic_search_es_dsl(
            {"match_phrase": {"active_job_postings.job_posting_title": "software engineer"}},
            items_per_page=5,
            threshold=0.8,
            boost=0.2,
        )

        request = sent(self.httpx_mock)
        assert request.url.path == "/cdapi/v2/company_multi_source/semantic_search/es_dsl"
        assert dict(request.url.params) == {"items_per_page": "5", "threshold": "0.8", "boost": "0.2"}
        assert result.data == body


class TestEndpointGroup:
    client: Coresignal

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal) -> None:
        self.client = client

    def test_client_exposes_the_company_endpoints(self) -> None:
        assert isinstance(self.client.company_multi_source, CompanyMultiSource)

    def test_endpoint_functions_pass_per_request_settings(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(json=COMPANY)

        self.client.company_multi_source.collect(12345, timeout=90)

        assert sent(httpx_mock).extensions["timeout"]["read"] == 90.0


class TestIterators:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_iter_search_es_dsl_follows_the_cursor_to_the_last_page(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[12345, 12346], headers={"x-next-page-after": "12346"})
        self.httpx_mock.add_response(method="POST", json=[12347])

        found = list(self.client.company_multi_source.iter_search_es_dsl({"match_all": {}}, items_per_page=2))

        first, second = self.httpx_mock.get_requests()
        assert found == [12345, 12346, 12347]
        assert dict(first.url.params) == {"items_per_page": "2"}
        assert dict(second.url.params) == {"items_per_page": "2", "after": "12346"}
        assert json.loads(second.content) == {"query": {"match_all": {}}}

    def test_iter_search_es_dsl_preview_pages_on_one_snapshot(self) -> None:
        self.httpx_mock.add_response(
            method="POST",
            json=[{"id": 12345, "company_name": "First"}],
            headers={"x-total-results": "2", "x-snapshot-token": "snapshot-1"},
        )
        self.httpx_mock.add_response(method="POST", json=[{"id": 12346}], headers={"x-total-results": "2"})

        found = [item["id"] for item in self.client.company_multi_source.iter_search_es_dsl_preview({"match_all": {}})]

        first, second = self.httpx_mock.get_requests()
        assert found == [12345, 12346]
        assert first.url.path.endswith("/search/es_dsl/preview")
        assert dict(first.url.params) == {"page": "1", "snapshot": "true"}
        assert dict(second.url.params) == {"page": "2", "snapshot_token": "snapshot-1"}

    def test_iter_semantic_search_es_dsl_keeps_threshold_and_boost_on_every_page(self) -> None:
        self.httpx_mock.add_response(
            method="POST", json={"metadata": {}, "results": [12345]}, headers={"x-next-page-after": "12345"}
        )
        self.httpx_mock.add_response(method="POST", json={"metadata": {}, "results": [12346]})

        found = list(
            self.client.company_multi_source.iter_semantic_search_es_dsl({"match_all": {}}, threshold=0.8, boost=0.2)
        )

        first, second = self.httpx_mock.get_requests()
        assert found == [12345, 12346]
        assert first.url.path.endswith("/semantic_search/es_dsl")
        assert dict(first.url.params) == {"threshold": "0.8", "boost": "0.2"}
        assert dict(second.url.params) == {"threshold": "0.8", "boost": "0.2", "after": "12345"}

    def test_iter_search_filter_sends_the_filters_on_every_page(self) -> None:
        self.httpx_mock.add_response(method="POST", json=[12345], headers={"x-next-page-after": "12345"})
        self.httpx_mock.add_response(method="POST", json=[12346])

        found = list(self.client.company_multi_source.iter_search_filter(industry="Software", sort="id"))

        first, second = self.httpx_mock.get_requests()
        assert found == [12345, 12346]
        assert first.url.path.endswith("/search/filter")
        assert dict(second.url.params) == {"sort": "id", "after": "12345"}
        assert json.loads(first.content) == json.loads(second.content) == {"industry": "Software"}

    def test_iter_search_filter_preview_stops_at_max_pages(self) -> None:
        self.httpx_mock.add_response(
            method="POST", json=[PREVIEW], headers={"x-total-results": "40", "x-snapshot-token": "snapshot-1"}
        )

        found = list(self.client.company_multi_source.iter_search_filter_preview(industry="Software", max_pages=1))

        (request,) = self.httpx_mock.get_requests()
        assert found == [PREVIEW]
        assert request.url.path.endswith("/search/filter/preview")
        assert dict(request.url.params) == {"page": "1"}
        assert json.loads(request.content) == {"industry": "Software"}

    def test_pages_give_each_page_with_its_headers(self) -> None:
        self.httpx_mock.add_response(
            method="POST",
            json=[12345, 12346],
            headers={"x-next-page-after": "12346", "x-total-results": "3", "x-credits-remaining": "980"},
        )
        self.httpx_mock.add_response(method="POST", json=[12347], headers={"x-total-results": "3"})

        pages = list(self.client.company_multi_source.iter_search_es_dsl({"match_all": {}}).pages())

        assert [response.data for response in pages] == [[12345, 12346], [12347]]
        assert pages[0].total_results == 3
        assert pages[0].credits_remaining == 980
        assert pages[0].next_page_after == "12346"

    def test_semantic_pages_carry_the_synonyms_that_were_added(self) -> None:
        synonym = {"field": "business_areas", "original": "fintech", "synonym": "financial technology", "score": 0.9}
        self.httpx_mock.add_response(
            method="POST", json={"metadata": {"threshold": 0.8, "synonyms_injected": [synonym]}, "results": [12345]}
        )

        (response,) = self.client.company_multi_source.iter_semantic_search_es_dsl(
            {"match_phrase": {"business_areas": "fintech"}}
        ).pages()

        assert response.data["metadata"]["synonyms_injected"] == [synonym]
        assert response.data["results"] == [12345]

    def test_a_preview_paginator_buys_each_page_once(self) -> None:
        self.httpx_mock.add_response(
            method="POST", json=[PREVIEW], headers={"x-total-results": "1", "x-snapshot-token": "snapshot-1"}
        )
        paginator = self.client.company_multi_source.iter_search_es_dsl_preview({"match_all": {}})

        assert next(paginator.pages()).total_results == 1
        assert list(paginator) == [PREVIEW]
        assert len(self.httpx_mock.get_requests()) == 1

    def test_a_preview_page_that_failed_is_asked_for_again_on_the_next_loop(self) -> None:
        headers = {"x-total-results": "2", "x-snapshot-token": "snapshot-1"}
        self.httpx_mock.add_response(method="POST", json=[{"id": 12345}], headers=headers)
        self.httpx_mock.add_response(method="POST", status_code=503, json={"Error": "Service is unavailable"})
        self.httpx_mock.add_response(method="POST", json=[{"id": 12346}], headers={"x-total-results": "2"})
        paginator = self.client.company_multi_source.iter_search_es_dsl_preview({"match_all": {}})

        with pytest.raises(ServerError):
            list(paginator)
        found = [item["id"] for item in paginator]

        requests = self.httpx_mock.get_requests()
        assert found == [12345, 12346]
        assert [dict(request.url.params) for request in requests] == [
            {"page": "1", "snapshot": "true"},
            {"page": "2", "snapshot_token": "snapshot-1"},
            {"page": "2", "snapshot_token": "snapshot-1"},
        ]

    def test_iterators_reject_max_pages_outside_the_range_at_the_call(self) -> None:
        with pytest.raises(ValueError, match="max_pages"):
            self.client.company_multi_source.iter_search_es_dsl_preview({"match_all": {}}, max_pages=51)


class TestCollectMany:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_collect_many_collects_each_id_once_and_keeps_going_after_a_404(self) -> None:
        self.httpx_mock.add_response(url=f"{API}/collect/12345?fields=id", json={"id": 12345})
        self.httpx_mock.add_response(
            url=f"{API}/collect/12346?fields=id", status_code=404, json={"detail": "Not found"}
        )
        self.httpx_mock.add_response(url=f"{API}/collect/12347?fields=id", json={"id": 12347})

        result = self.client.company_multi_source.collect_many([12345, 12346, 12345, 12347], fields=["id"])

        assert len(self.httpx_mock.get_requests()) == 3
        assert result.records == {12345: {"id": 12345}, 12347: {"id": 12347}}
        assert isinstance(result.errors[12346], NotFoundError)
        assert not result.not_collected

    def test_collect_many_collects_one_record_once_whatever_form_its_id_takes(self) -> None:
        self.httpx_mock.add_response(url=f"{API}/collect/12345", json={"id": 12345})

        result = self.client.company_multi_source.collect_many([12345, "12345", " 12345 "])

        assert len(self.httpx_mock.get_requests()) == 1
        assert result.records == {12345: {"id": 12345}}

    def test_collect_many_rejects_one_string_without_a_request(self) -> None:
        with pytest.raises(TypeError, match="not as one string"):
            self.client.company_multi_source.collect_many("12345")

        assert not self.httpx_mock.get_requests()

    def test_collect_many_rejects_a_semantic_search_page_without_a_request(self) -> None:
        page: SemanticSearchResult = {"metadata": {"threshold": 0.8}, "results": [12345]}

        with pytest.raises(TypeError, match=r'page\.data\["results"\]'):
            self.client.company_multi_source.collect_many(page)

        assert not self.httpx_mock.get_requests()

    def test_collect_many_raises_an_argument_error_once(self) -> None:
        with pytest.raises(ValueError, match="timeout"):
            self.client.company_multi_source.collect_many([12345, 12346], timeout=0)

        assert not self.httpx_mock.get_requests()

    def test_collect_many_stops_at_a_402_halfway(self) -> None:
        self.httpx_mock.add_response(url=f"{API}/collect/12345", json={"id": 12345})
        self.httpx_mock.add_response(
            url=f"{API}/collect/12346", status_code=402, json={"detail": "Billing: Insufficient credits"}
        )

        result = self.client.company_multi_source.collect_many([12345, 12346, 12347])

        assert len(self.httpx_mock.get_requests()) == 2
        assert result.records == {12345: {"id": 12345}}
        assert isinstance(result.errors[12346], PaymentRequiredError)
        assert result.not_collected == [12347]


class TestSearchAndCollect:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_search_and_collect_searches_with_the_sort_and_collects_the_matches_in_order(self) -> None:
        query = {"match": {"company_name": "Example"}}
        collect = f"{API}/collect/{{}}?fields=id&bundle=core_company_data"
        self.httpx_mock.add_response(
            method="POST",
            url=f"{API}/search/es_dsl?items_per_page=2",
            json=[12345, 12346],
            headers={"x-next-page-after": "12346", "x-total-results": "40", "x-credits-remaining": "1000"},
        )
        self.httpx_mock.add_response(
            url=collect.format(12345),
            json={"id": 12345},
            headers={"x-credits-remaining": "998", "x-credits-charged": "2"},
        )
        self.httpx_mock.add_response(url=collect.format(12346), status_code=404, json={"detail": "Not found"})
        self.httpx_mock.add_response(
            method="POST",
            url=f"{API}/search/es_dsl?items_per_page=2&after=12346",
            json=[12347],
            headers={"x-total-results": "40", "x-credits-remaining": "998"},
        )
        self.httpx_mock.add_response(
            url=collect.format(12347),
            json={"id": 12347},
            headers={"x-credits-remaining": "996", "x-credits-charged": "2"},
        )

        result = self.client.company_multi_source.search_and_collect(
            query,
            sort="_score",
            max_records=2,
            fields=["id"],
            bundle=["core_company_data"],
            requests_per_second=1000,
        )

        searches = [request for request in self.httpx_mock.get_requests() if request.method == "POST"]
        assert [json.loads(request.content) for request in searches] == [{"query": query, "sort": ["_score"]}] * 2
        assert result.records == {12345: {"id": 12345}, 12347: {"id": 12347}}
        assert isinstance(result.errors[12346], NotFoundError)
        assert result.total_results == 40
        assert result.credits_used == 4
        assert result.stopped_by is None
        assert result.resume is None

    def test_search_and_collect_stops_at_a_402_and_resumes_from_that_record(self) -> None:
        query: dict[str, object] = {"match_all": {}}
        self.httpx_mock.add_response(
            method="POST",
            url=f"{API}/search/es_dsl?items_per_page=2",
            json=[12345, 12346],
            headers={"x-next-page-after": "12346"},
        )
        self.httpx_mock.add_response(
            url=f"{API}/collect/12345", status_code=402, json={"detail": "Insufficient credits"}
        )

        first = self.client.company_multi_source.search_and_collect(
            query, sort="id", max_records=2, requests_per_second=1000
        )

        assert not first.records
        assert isinstance(first.stopped_by, PaymentRequiredError)
        assert first.resume is not None
        assert first.resume.pending == (12345, 12346)

        self.httpx_mock.add_response(url=f"{API}/collect/12345", json={"id": 12345})
        self.httpx_mock.add_response(url=f"{API}/collect/12346", json={"id": 12346})

        second = self.client.company_multi_source.search_and_collect(
            query, sort="id", max_records=2, requests_per_second=1000, resume=first.resume
        )

        assert second.records == {12345: {"id": 12345}, 12346: {"id": 12346}}
        assert second.resume is not None
        assert (second.resume.after, second.resume.more_pages) == ("12346", True)

    def test_search_and_collect_refuses_a_query_with_its_own_sort_without_a_request(self) -> None:
        with pytest.raises(ValueError, match="own sort"):
            self.client.company_multi_source.search_and_collect(
                {"match_all": {}, "sort": ["id"]}, sort="id", max_records=10
            )

        assert not self.httpx_mock.get_requests()

    def test_search_filter_and_collect_sends_the_filters_and_sort_and_collects_in_order(self) -> None:
        self.httpx_mock.add_response(
            method="POST",
            url=f"{API}/search/filter?items_per_page=2&sort=last_updated",
            json=[12345, 12346],
            headers={"x-total-results": "2"},
        )
        self.httpx_mock.add_response(url=f"{API}/collect/12345?fields=id", json={"id": 12345})
        self.httpx_mock.add_response(url=f"{API}/collect/12346?fields=id", json={"id": 12346})

        result = self.client.company_multi_source.search_filter_and_collect(
            sort="last_updated", max_records=2, fields=["id"], requests_per_second=1000, hq_country_iso2="US"
        )

        search = self.httpx_mock.get_requests()[0]
        assert json.loads(search.content) == {"hq_country_iso2": "US"}
        assert result.records == {12345: {"id": 12345}, 12346: {"id": 12346}}
        assert result.total_results == 2
        assert result.resume is None

    def test_search_filter_and_collect_stops_before_a_collect_that_would_go_over_max_credits(self) -> None:
        self.httpx_mock.add_response(
            method="POST", url=f"{API}/search/filter?items_per_page=2&sort=id", json=[12345, 12346]
        )
        self.httpx_mock.add_response(url=f"{API}/collect/12345", json={"id": 12345}, headers={"x-credits-charged": "2"})

        result = self.client.company_multi_source.search_filter_and_collect(
            sort="id", max_records=2, max_credits=3, requests_per_second=1000, hq_country_iso2="US"
        )

        assert isinstance(result.stopped_by, CreditLimitError)
        assert result.resume is not None
        assert result.resume.pending == (12346,)

    def test_search_filter_and_collect_refuses_a_resume_from_other_filters_without_a_request(self) -> None:
        self.httpx_mock.add_response(
            method="POST", url=f"{API}/search/filter?items_per_page=1&sort=id", json=[12345, 12346]
        )
        self.httpx_mock.add_response(url=f"{API}/collect/12345", json={"id": 12345})
        first = self.client.company_multi_source.search_filter_and_collect(
            sort="id", max_records=1, requests_per_second=1000, hq_country_iso2="US"
        )

        with pytest.raises(ValueError, match="another search"):
            self.client.company_multi_source.search_filter_and_collect(
                sort="id", max_records=1, resume=first.resume, hq_country_iso2="LT"
            )

        assert len(self.httpx_mock.get_requests()) == 2
