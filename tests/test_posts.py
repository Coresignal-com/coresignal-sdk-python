import json
from collections.abc import Iterator
from typing import Any, SupportsIndex

import httpx
import pytest
from pytest_httpx import HTTPXMock

from coresignal import (
    CompanyPost,
    Coresignal,
    CreditLimitError,
    EmployeePost,
    NotFoundError,
    PostSearchAndCollectResult,
    PostSearchAndCollectResume,
)

BASE_URL = "https://api.example.com"
POST_ID = "7535541960690840123"
NEXT_POST_ID = "7535541960690840124"
GROUPS = ["company_post", "employee_post"]
FILTERS: dict[str, dict[str, Any]] = {
    "company_post": {"company_url": "https://www.professional-network.com/company/example", "article_body": "hiring"},
    "employee_post": {"author_profile_url": "https://www.professional-network.com/in/jane-doe", "comments_body": "hi"},
}


class WholeNumber:
    def __init__(self, value: int) -> None:
        self.value = value

    def __index__(self) -> int:
        return self.value


def record(post_id: str = POST_ID) -> dict[str, object]:
    return {"id": int(post_id), "url": f"https://www.professional-network.com/posts/{post_id}", "article_body": "Hi"}


def sent(httpx_mock: HTTPXMock) -> httpx.Request:
    request = httpx_mock.get_request()
    assert request is not None
    return request


class PostsCase:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, httpx_mock: HTTPXMock) -> Iterator[None]:
        self.httpx_mock = httpx_mock
        with Coresignal(api_key="test-key", base_url=BASE_URL, max_retries=0) as client:
            self.client = client
            yield

    def group(self, name: str) -> CompanyPost | EmployeePost:
        groups: dict[str, CompanyPost | EmployeePost] = {
            "company_post": self.client.company_post,
            "employee_post": self.client.employee_post,
        }
        return groups[name]


@pytest.mark.parametrize("name", GROUPS)
class TestCollect(PostsCase):
    def test_collect_returns_the_post_unchanged_with_its_whole_id(self, name: str) -> None:
        self.httpx_mock.add_response(
            method="GET",
            url=f"{BASE_URL}/cdapi/v2/{name}/collect/{POST_ID}",
            json=record(),
            headers={"x-credits-remaining": "99"},
        )

        result = self.group(name).collect(POST_ID)

        assert result.data == record()
        assert result.data["id"] == 7535541960690840123
        assert result.credits_remaining == 99

    @pytest.mark.parametrize(
        "post_id", [int(POST_ID), POST_ID, f" {POST_ID} ", f"0{POST_ID}", WholeNumber(int(POST_ID))]
    )
    def test_collect_accepts_integers_and_strings_of_digits(self, name: str, post_id: SupportsIndex | str) -> None:
        self.httpx_mock.add_response(json=record())

        self.group(name).collect(post_id)

        assert sent(self.httpx_mock).url.raw_path == f"/cdapi/v2/{name}/collect/{POST_ID}".encode()

    @pytest.mark.parametrize(
        "post_id", [0, -1, True, 4.2, "", "0", "-5", "4.2", "a-post", "../search", "²", "٤٢", "\uff17\uff15"]
    )
    def test_collect_refuses_anything_but_a_positive_whole_number_before_any_request(
        self, name: str, post_id: object
    ) -> None:
        with pytest.raises(ValueError, match="post_id"):
            self.group(name).collect(post_id)  # type: ignore[arg-type]

        assert not self.httpx_mock.get_requests()

    def test_collect_sends_fields_as_repeated_parameters(self, name: str) -> None:
        self.httpx_mock.add_response(json={"id": int(POST_ID)})

        self.group(name).collect(POST_ID, fields=["id", "article_body"])

        assert sent(self.httpx_mock).url.params.get_list("fields") == ["id", "article_body"]

    def test_collect_raises_not_found(self, name: str) -> None:
        self.httpx_mock.add_response(status_code=404, json={"detail": "Post not found"})

        with pytest.raises(NotFoundError, match="Post not found"):
            self.group(name).collect(POST_ID)


@pytest.mark.parametrize("name", GROUPS)
class TestSearch(PostsCase):
    def test_search_es_dsl_sends_the_query_and_paging_and_returns_the_ids_as_strings(self, name: str) -> None:
        self.httpx_mock.add_response(
            method="POST",
            url=f"{BASE_URL}/cdapi/v2/{name}/search/es_dsl?items_per_page=2&after=cursor-1",
            json=[POST_ID, NEXT_POST_ID],
            headers={"x-next-page-after": "cursor-2", "x-total-results": "40"},
        )

        result = self.group(name).search_es_dsl(
            {"match": {"article_body": "hiring"}}, sort=["id"], items_per_page=2, after="cursor-1"
        )

        assert json.loads(sent(self.httpx_mock).content) == {
            "query": {"match": {"article_body": "hiring"}},
            "sort": ["id"],
        }
        assert result.data == [POST_ID, NEXT_POST_ID]
        assert result.next_page_after == "cursor-2"
        assert result.total_results == 40

    def test_search_es_dsl_refuses_a_whole_request_body_before_any_request(self, name: str) -> None:
        with pytest.raises(ValueError, match='top-level "query" key'):
            self.group(name).search_es_dsl({"query": {"match_all": {}}})

        assert not self.httpx_mock.get_requests()

    def test_search_es_dsl_refuses_a_query_over_15000_bytes_before_any_request(self, name: str) -> None:
        with pytest.raises(ValueError, match="too long"):
            self.group(name).search_es_dsl({"match": {"article_body": "x" * 15_000}})

        assert not self.httpx_mock.get_requests()

    def test_a_long_list_of_post_ids_points_to_collect_many_only(self, name: str) -> None:
        with pytest.raises(ValueError, match="too long") as raised:
            self.group(name).search_es_dsl({"terms": {"id": [POST_ID] * 1000}})

        assert str(raised.value).endswith(" To get posts by their IDs, use collect_many.")
        assert "bulk" not in str(raised.value)

    def test_search_filter_sends_the_filters_and_paging_and_returns_the_ids_as_strings(self, name: str) -> None:
        self.httpx_mock.add_response(
            method="POST",
            url=f"{BASE_URL}/cdapi/v2/{name}/search/filter?items_per_page=5&after=cursor-1&sort=last_updated",
            json=[POST_ID],
        )

        result = self.group(name).search_filter(
            items_per_page=5, after="cursor-1", sort="last_updated", date_published_gte="2026-01-01", **FILTERS[name]
        )

        assert json.loads(sent(self.httpx_mock).content) == {**FILTERS[name], "date_published_gte": "2026-01-01"}
        assert result.data == [POST_ID]

    def test_search_filter_refuses_a_none_filter_before_any_request(self, name: str) -> None:
        filters: dict[str, Any] = {**FILTERS[name], "comments_profile_url": None}

        with pytest.raises(ValueError, match="comments_profile_url is None"):
            self.group(name).search_filter(**filters)

        assert not self.httpx_mock.get_requests()

    def test_iter_search_filter_refuses_a_none_filter_before_any_request(self, name: str) -> None:
        filters: dict[str, Any] = {**FILTERS[name], "date_published_lte": None}

        with pytest.raises(ValueError, match="date_published_lte is None"):
            list(self.group(name).iter_search_filter(**filters))

        assert not self.httpx_mock.get_requests()


@pytest.mark.parametrize("name", GROUPS)
class TestClient(PostsCase):
    def test_the_client_exposes_both_groups(self, name: str) -> None:
        assert isinstance(self.group(name), {"company_post": CompanyPost, "employee_post": EmployeePost}[name])


@pytest.mark.parametrize("name", GROUPS)
class TestPagingAndCollectMany(PostsCase):
    def test_iter_search_es_dsl_follows_the_cursor_to_the_last_page(self, name: str) -> None:
        url = f"{BASE_URL}/cdapi/v2/{name}/search/es_dsl"
        self.httpx_mock.add_response(url=url, json=[POST_ID], headers={"x-next-page-after": "cursor-1"})
        self.httpx_mock.add_response(
            url=f"{url}?after=cursor-1", json=[NEXT_POST_ID], headers={"x-next-page-after": "None"}
        )

        assert list(self.group(name).iter_search_es_dsl({"match_all": {}})) == [POST_ID, NEXT_POST_ID]

    def test_iter_search_filter_keeps_the_filters_and_sort_on_every_page(self, name: str) -> None:
        url = f"{BASE_URL}/cdapi/v2/{name}/search/filter"
        self.httpx_mock.add_response(url=f"{url}?sort=id", json=[POST_ID], headers={"x-next-page-after": "cursor-1"})
        self.httpx_mock.add_response(url=f"{url}?after=cursor-1&sort=id", json=[NEXT_POST_ID])

        ids = list(self.group(name).iter_search_filter(sort="id", **FILTERS[name]))

        assert ids == [POST_ID, NEXT_POST_ID]
        assert [json.loads(request.content) for request in self.httpx_mock.get_requests()] == [FILTERS[name]] * 2

    def test_collect_many_collects_each_post_once_and_keeps_going_after_a_404(self, name: str) -> None:
        url = f"{BASE_URL}/cdapi/v2/{name}/collect"
        self.httpx_mock.add_response(url=f"{url}/{POST_ID}", json=record())
        self.httpx_mock.add_response(url=f"{url}/{NEXT_POST_ID}", status_code=404, json={"detail": "Post not found"})

        result = self.group(name).collect_many([POST_ID, int(POST_ID), NEXT_POST_ID])

        assert result.records == {POST_ID: record()}
        assert list(result.errors) == [NEXT_POST_ID]
        assert isinstance(result.errors[NEXT_POST_ID], NotFoundError)
        assert not result.not_collected

    def test_collect_many_lists_a_refused_id_without_sending_it(self, name: str) -> None:
        self.httpx_mock.add_response(url=f"{BASE_URL}/cdapi/v2/{name}/collect/{POST_ID}", json=record())

        result = self.group(name).collect_many(["a-post", POST_ID])

        assert list(result.records) == [POST_ID]
        assert isinstance(result.errors["a-post"], ValueError)
        assert len(self.httpx_mock.get_requests()) == 1

    def test_collect_many_stops_before_a_collect_that_would_go_over_max_credits(self, name: str) -> None:
        self.httpx_mock.add_response(
            url=f"{BASE_URL}/cdapi/v2/{name}/collect/{POST_ID}", json=record(), headers={"x-credits-charged": "1"}
        )

        result = self.group(name).collect_many([POST_ID, NEXT_POST_ID], max_credits=1)

        assert list(result.records) == [POST_ID]
        assert result.not_collected == [NEXT_POST_ID]
        assert isinstance(result.stopped_by, CreditLimitError)

    @pytest.mark.parametrize("post_ids", [POST_ID, {POST_ID: "a post"}])
    def test_collect_many_refuses_one_string_or_a_mapping_before_any_request(self, name: str, post_ids: object) -> None:
        with pytest.raises(TypeError):
            self.group(name).collect_many(post_ids)  # type: ignore[arg-type]

        assert not self.httpx_mock.get_requests()


@pytest.mark.parametrize("name", GROUPS)
class TestSearchAndCollect(PostsCase):
    def collects(self, name: str, *post_ids: str) -> None:
        for post_id in post_ids:
            self.httpx_mock.add_response(url=f"{BASE_URL}/cdapi/v2/{name}/collect/{post_id}", json=record(post_id))

    def test_search_and_collect_keeps_the_post_ids_as_strings(self, name: str) -> None:
        self.httpx_mock.add_response(
            url=f"{BASE_URL}/cdapi/v2/{name}/search/es_dsl?items_per_page=2",
            json=[POST_ID, NEXT_POST_ID],
            headers={"x-next-page-after": "cursor-1", "x-total-results": "5"},
        )
        self.collects(name, POST_ID, NEXT_POST_ID)

        result = self.group(name).search_and_collect({"match_all": {}}, sort="id", max_records=2)

        assert isinstance(result, PostSearchAndCollectResult)
        assert result.records == {POST_ID: record(POST_ID), NEXT_POST_ID: record(NEXT_POST_ID)}
        assert result.resume == PostSearchAndCollectResume(
            query={"match_all": {}}, sort="id", after="cursor-1", more_pages=True, pending=(), total_results=5
        )
        assert json.loads(self.httpx_mock.get_requests()[0].content) == {"query": {"match_all": {}}, "sort": ["id"]}

    def test_a_resume_with_string_ids_collects_them_before_any_search(self, name: str) -> None:
        self.collects(name, NEXT_POST_ID)
        resume = PostSearchAndCollectResume(
            query={"match_all": {}}, sort="id", after=None, more_pages=False, pending=(NEXT_POST_ID,), total_results=2
        )

        result = self.group(name).search_and_collect({"match_all": {}}, sort="id", max_records=5, resume=resume)

        assert list(result.records) == [NEXT_POST_ID]
        assert result.resume is None

    def test_search_filter_and_collect_sends_the_filters_and_the_sort(self, name: str) -> None:
        self.httpx_mock.add_response(
            url=f"{BASE_URL}/cdapi/v2/{name}/search/filter?items_per_page=1&sort=last_updated",
            json=[POST_ID],
            headers={"x-next-page-after": "cursor-1"},
        )
        self.collects(name, POST_ID)

        result = self.group(name).search_filter_and_collect(sort="last_updated", max_records=1, **FILTERS[name])

        assert result.records == {POST_ID: record(POST_ID)}
        assert result.resume == PostSearchAndCollectResume(
            query=FILTERS[name], sort="last_updated", after="cursor-1", more_pages=True, pending=(), total_results=None
        )
        assert json.loads(self.httpx_mock.get_requests()[0].content) == FILTERS[name]

    def test_search_and_collect_stops_before_a_collect_that_would_go_over_max_credits(self, name: str) -> None:
        self.httpx_mock.add_response(
            url=f"{BASE_URL}/cdapi/v2/{name}/search/es_dsl?items_per_page=2", json=[POST_ID, NEXT_POST_ID]
        )
        self.httpx_mock.add_response(
            url=f"{BASE_URL}/cdapi/v2/{name}/collect/{POST_ID}", json=record(), headers={"x-credits-charged": "1"}
        )

        result = self.group(name).search_and_collect({"match_all": {}}, sort="id", max_records=2, max_credits=1)

        assert isinstance(result.stopped_by, CreditLimitError)
        assert result.resume is not None
        assert result.resume.pending == (NEXT_POST_ID,)

    def test_search_filter_and_collect_stops_before_a_collect_that_would_go_over_max_credits(self, name: str) -> None:
        self.httpx_mock.add_response(
            url=f"{BASE_URL}/cdapi/v2/{name}/search/filter?items_per_page=2&sort=id", json=[POST_ID, NEXT_POST_ID]
        )
        self.httpx_mock.add_response(
            url=f"{BASE_URL}/cdapi/v2/{name}/collect/{POST_ID}", json=record(), headers={"x-credits-charged": "1"}
        )

        result = self.group(name).search_filter_and_collect(sort="id", max_records=2, max_credits=1, **FILTERS[name])

        assert isinstance(result.stopped_by, CreditLimitError)
        assert result.resume is not None
        assert result.resume.pending == (NEXT_POST_ID,)

    def test_a_resume_from_another_query_is_refused_before_any_request(self, name: str) -> None:
        resume = PostSearchAndCollectResume(
            query={"match_all": {}}, sort="id", after=None, more_pages=False, pending=(POST_ID,), total_results=1
        )

        with pytest.raises(ValueError, match="another search"):
            self.group(name).search_and_collect({"match": {"x": "y"}}, sort="id", max_records=1, resume=resume)

        assert not self.httpx_mock.get_requests()

    def test_search_filter_and_collect_refuses_a_none_filter_before_any_request(self, name: str) -> None:
        filters: dict[str, Any] = {**FILTERS[name], "article_body": None}

        with pytest.raises(ValueError, match="article_body"):
            self.group(name).search_filter_and_collect(sort="id", max_records=1, **filters)

        assert not self.httpx_mock.get_requests()

    @pytest.mark.parametrize("pending", ["", " ", "7535541960690840123x"])
    def test_a_resume_with_a_pending_id_that_is_not_a_post_id_is_refused_before_any_request(
        self, name: str, pending: str
    ) -> None:
        resume = PostSearchAndCollectResume(
            query={"match_all": {}},
            sort="id",
            after=None,
            more_pages=False,
            pending=(POST_ID, pending),
            total_results=2,
        )

        with pytest.raises(ValueError, match="not a post ID"):
            self.group(name).search_and_collect({"match_all": {}}, sort="id", max_records=5, resume=resume)

        assert not self.httpx_mock.get_requests()

    def test_a_resume_with_one_string_as_pending_is_refused_before_any_request(self, name: str) -> None:
        pending: Any = POST_ID
        resume = PostSearchAndCollectResume(
            query={"match_all": {}}, sort="id", after=None, more_pages=False, pending=pending, total_results=1
        )

        with pytest.raises(TypeError, match="one string"):
            self.group(name).search_and_collect({"match_all": {}}, sort="id", max_records=5, resume=resume)

        assert not self.httpx_mock.get_requests()

    def test_a_pending_id_given_as_an_integer_is_collected_once(self, name: str) -> None:
        self.collects(name, POST_ID, NEXT_POST_ID)
        self.httpx_mock.add_response(
            url=f"{BASE_URL}/cdapi/v2/{name}/search/es_dsl?items_per_page=5&after=cursor-1",
            json=[POST_ID, NEXT_POST_ID],
        )
        pending: tuple[Any, ...] = (int(POST_ID),)
        resume = PostSearchAndCollectResume(
            query={"match_all": {}}, sort="id", after="cursor-1", more_pages=True, pending=pending, total_results=2
        )

        result = self.group(name).search_and_collect({"match_all": {}}, sort="id", max_records=5, resume=resume)

        assert list(result.records) == [POST_ID, NEXT_POST_ID]
        assert len(self.httpx_mock.get_requests()) == 3
