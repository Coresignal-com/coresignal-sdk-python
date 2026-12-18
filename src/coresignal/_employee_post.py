# ruff: noqa: PLR0913
# pylint: disable=too-many-arguments
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Final, SupportsIndex, Unpack

from coresignal._core import (
    POST_QUERY_BY_IDS,
    RequestOptions,
    SendRequest,
    checked_query,
    positive_whole_number,
    post_filters,
    query_params,
    search_body,
    searched_query,
)
from coresignal._paging import (
    DEFAULT_REQUESTS_PER_SECOND,
    CollectManyResult,
    Paginator,
    PostSearchAndCollectResult,
    PostSearchAndCollectResume,
    checked_post_resume,
    checked_sort,
    collect_many,
    iter_after,
    search_and_collect_posts,
)
from coresignal._response import ApiResponse
from coresignal.types.employee_post import PostEmployeeFilters, PostEmployeeResponseModel

BASE_PATH: Final = "/cdapi/v2/employee_post"
INVALID_POST_ID: Final = "post_id must be a positive whole number, or a string of its digits."


class EmployeePost:
    """Employee posts: one function per endpoint.

    Reach it as ``client.employee_post``. Each endpoint function returns an ``ApiResponse`` whose ``data`` is the JSON
    the API sent; the helpers that send several requests, ``iter_search_es_dsl``, ``iter_search_filter`` and
    ``collect_many``, return their own results. Post IDs are long numbers, and the searches return them as strings,
    which every function here takes. Parameters left as ``None`` are not sent, so the API's own defaults apply. Every
    function also takes ``timeout`` and ``max_retries`` to override the client's settings for that one request.
    """

    def __init__(self, send: SendRequest) -> None:
        """Create the endpoint group. The client does this; you do not need to.

        Args:
            send: The client's request method.
        """
        self._send = send

    def collect(
        self,
        post_id: SupportsIndex | str,
        *,
        fields: Sequence[str] | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> ApiResponse[PostEmployeeResponseModel]:
        """Get one employee post by its ID.

        Args:
            post_id: The post's ID, as a string of its digits, as the searches return it, or as an integer.
            fields: Fields to return. All fields are returned when omitted.
            timeout: Seconds to wait at each step of this request, instead of the client's timeout.
            max_retries: Retries for this request, instead of the client's setting.

        Returns:
            The employee post.

        Raises:
            ValueError: When ``post_id`` is not a positive whole number or a string of its digits.
            NotFoundError: When no post matches.
        """
        return self._send(
            "GET",
            f"{BASE_PATH}/collect/{_checked_post_id(post_id)}",
            params=query_params(fields=fields),
            options=RequestOptions(timeout=timeout, max_retries=max_retries),
        )

    def search_es_dsl(
        self,
        query: Mapping[str, Any],
        *,
        sort: Sequence[str] | None = None,
        items_per_page: int | None = None,
        after: str | int | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> ApiResponse[list[str]]:
        """Search employee posts with an Elasticsearch Query DSL query and get the IDs of the matches.

        Args:
            query: The query, written in Elasticsearch Query DSL: what the API takes as ``query``, not the whole body.
            sort: Fields to sort by, for example ``["_score"]`` or ``["id"]``.
            items_per_page: How many IDs to return per page, from 1 to 1000.
            after: The cursor for the next page, from ``next_page_after`` of the previous response.
            timeout: Seconds to wait at each step of this request, instead of the client's timeout.
            max_retries: Retries for this request, instead of the client's setting.

        Returns:
            The IDs of the matching posts, as strings. ``next_page_after`` is the cursor for the next page, or
            ``None`` on the last page, and ``total_results`` counts all matches.

        Raises:
            ValueError: When the query has a top-level ``query`` key or is longer than 15,000 bytes as compact UTF-8
                JSON.
        """
        return self._send(
            "POST",
            f"{BASE_PATH}/search/es_dsl",
            params=query_params(items_per_page=items_per_page, after=after),
            json_body=search_body(query, sort, POST_QUERY_BY_IDS),
            options=RequestOptions(timeout=timeout, max_retries=max_retries),
        )

    def search_filter(
        self,
        *,
        items_per_page: int | None = None,
        after: str | int | None = None,
        sort: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        **filters: Unpack[PostEmployeeFilters],
    ) -> ApiResponse[list[str]]:
        """Search employee posts by field filters and get the IDs of the matches.

        Filters are keyword arguments, for example ``search_filter(article_body="hiring")``. Filters held in a dict go
        in as ``search_filter(**filters)``.

        Args:
            **filters: The filters, one keyword argument per filter field.
            items_per_page: How many IDs to return per page, from 1 to 1000.
            after: The cursor for the next page, from ``next_page_after`` of the previous response.
            sort: The field to sort by, ``"id"`` or ``"last_updated"``.
            timeout: Seconds to wait at each step of this request, instead of the client's timeout.
            max_retries: Retries for this request, instead of the client's setting.

        Returns:
            The IDs of the matching posts, as strings. ``next_page_after`` is the cursor for the next page, or
            ``None`` on the last page, and ``total_results`` counts all matches.

        Raises:
            ValueError: When a filter is ``None``. Leave a filter out to search without it.
        """
        return self._send(
            "POST",
            f"{BASE_PATH}/search/filter",
            params=query_params(items_per_page=items_per_page, after=after, sort=sort),
            json_body=post_filters(filters),
            options=RequestOptions(timeout=timeout, max_retries=max_retries),
        )

    def iter_search_es_dsl(
        self,
        query: Mapping[str, Any],
        *,
        sort: Sequence[str] | None = None,
        items_per_page: int | None = None,
        after: str | int | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> Paginator[str, list[str]]:
        """Search employee posts with an Elasticsearch Query DSL query and go through the IDs of every match.

        Each page is one ``search_es_dsl`` request. The next request continues from the previous page's
        ``next_page_after``, until the API sends no more cursor.

        Args:
            query: The query, written in Elasticsearch Query DSL: what the API takes as ``query``, not the whole body.
            sort: Fields to sort by, for example ``["_score"]`` or ``["id"]``.
            items_per_page: How many IDs to get per request, from 1 to 1000.
            after: A ``next_page_after`` cursor to continue from. Paging starts on the first page when omitted.
            timeout: Seconds to wait at each step of each request, instead of the client's timeout.
            max_retries: Retries for each request, instead of the client's setting.

        Returns:
            The IDs of the matching posts, as strings: loop over it for each ID, or over ``pages()`` for each page's
            full response. Each request is sent when the loop needs it.
        """
        return iter_after(
            lambda cursor: self.search_es_dsl(
                query,
                sort=sort,
                items_per_page=items_per_page,
                after=cursor,
                timeout=timeout,
                max_retries=max_retries,
            ),
            lambda ids: ids,
            after,
        )

    def iter_search_filter(
        self,
        *,
        items_per_page: int | None = None,
        after: str | int | None = None,
        sort: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        **filters: Unpack[PostEmployeeFilters],
    ) -> Paginator[str, list[str]]:
        """Search employee posts by field filters and go through the IDs of every match, page by page.

        Each page is one ``search_filter`` request with the same filters. The next request continues from the
        previous page's ``next_page_after``, until the API sends no more cursor.

        Args:
            **filters: The filters, one keyword argument per filter field.
            items_per_page: How many IDs to get per request, from 1 to 1000.
            after: A ``next_page_after`` cursor to continue from. Paging starts on the first page when omitted.
            sort: The field to sort by, ``"id"`` or ``"last_updated"``.
            timeout: Seconds to wait at each step of each request, instead of the client's timeout.
            max_retries: Retries for each request, instead of the client's setting.

        Returns:
            The IDs of the matching posts, as strings: loop over it for each ID, or over ``pages()`` for each page's
            full response. Each request is sent when the loop needs it.
        """
        return iter_after(
            lambda cursor: self.search_filter(
                items_per_page=items_per_page,
                after=cursor,
                sort=sort,
                timeout=timeout,
                max_retries=max_retries,
                **filters,
            ),
            lambda ids: ids,
            after,
        )

    def collect_many(
        self,
        post_ids: Iterable[SupportsIndex | str],
        *,
        fields: Sequence[str] | None = None,
        max_credits: int | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> CollectManyResult[SupportsIndex | str, PostEmployeeResponseModel]:
        """Collect many employee posts, one ``collect`` request each, in the order given.

        Each post is collected once, even when its ID is given more than once or in more than one form, such as a
        string and an integer. An ID that fails does not stop the others, except at a ``PaymentRequiredError``, an
        ``AuthenticationError``, a ``RateLimitError`` or a third ``ServerError`` in a row: later IDs would fail the
        same way, so the run stops there and lists the IDs it did not try in ``not_collected``. The results come back
        when the run ends, so an interrupted run returns nothing: send long lists in batches, for example one search
        page at a time with ``pages()``.

        Args:
            post_ids: Post IDs, as ``collect`` takes them, such as a search page's data.
            fields: Fields to return for each post. All fields are returned when omitted.
            max_credits: The most credits the run may be charged, added up from the ``x-credits-charged`` header of
                each collect. The run stops before a collect that would go over it, judged by the charge of the
                last collect, and returns a ``CreditLimitError`` as ``stopped_by``. The first collect is always sent.
                No limit when omitted.
            timeout: Seconds to wait at each step of each request, instead of the client's timeout.
            max_retries: Retries for each request, instead of the client's setting.

        Returns:
            The post of each collected ID, the error of each ID that failed, and the IDs not collected.

        Raises:
            TypeError: When the IDs are given as one string or as a mapping instead of a collection.
            ValueError: When ``max_credits`` is less than 1.
        """
        return collect_many(
            lambda record_id: self.collect(
                record_id,
                fields=fields,
                timeout=timeout,
                max_retries=max_retries,
            ),
            post_ids,
            _checked_post_id,
            max_credits=max_credits,
        )

    def search_and_collect(
        self,
        query: Mapping[str, Any],
        *,
        sort: str,
        max_records: int,
        requests_per_second: float = DEFAULT_REQUESTS_PER_SECOND,
        max_credits: int | None = None,
        fields: Sequence[str] | None = None,
        resume: PostSearchAndCollectResume | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> PostSearchAndCollectResult[PostEmployeeResponseModel]:
        """Search employee posts with an Elasticsearch Query DSL query and collect each matching post, in sort order.

        One call does what ``iter_search_es_dsl`` and ``collect_many`` do together: it pages through the IDs of the
        matches in the order of ``sort`` and collects them one ``collect`` request each, until it has ``max_records``
        posts. Requests are spaced to ``requests_per_second``. A post that cannot be collected, such as one removed
        since the search, is listed in ``errors`` and the next match is taken instead. The run stops at a
        ``PaymentRequiredError``, an ``AuthenticationError``, a ``RateLimitError``, a ``TransportError``, a
        ``RequestValidationError``, a third ``ServerError`` in a row or an error from a search request, and returns
        what it collected; pass its ``resume`` to carry on, from the posts that failed last. A post whose request may
        have reached the API before the connection failed is listed in ``errors`` instead, so a resume does not send
        it again. Each collected post is charged like ``collect``. The post IDs stay the strings the search returns.

        Args:
            query: The query, written in Elasticsearch Query DSL, without a sort: what the API takes as ``query``, not
                the whole body.
            sort: The field to sort by, sent as given, such as ``"_score"`` for the best matches first or ``"id"``.
            max_records: How many posts to collect.
            requests_per_second: The most requests to send per second, searches and collects together. Set it to
                your plan's rate limit. Defaults to 5.
            max_credits: The most credits the run may be charged, added up from the ``x-credits-charged`` header of
                each collect. The run stops before a collect that would go over it, judged by the charge of the
                last collect, and returns a ``CreditLimitError`` as ``stopped_by``. The first collect is always sent.
                No limit when omitted.
            fields: Fields to return for each post. All fields are returned when omitted.
            resume: The ``resume`` of an earlier result, to carry on where that run stopped. Pass the same query and
                sort.
            timeout: Seconds to wait at each step of each request, instead of the client's timeout.
            max_retries: Retries for each request, instead of the client's setting.

        Returns:
            The posts in sort order, the errors of posts that could not be collected, how many posts the query
            matched, the credits used, the error that stopped the run, if any, and where to resume.

        Raises:
            ValueError: When the query has a top-level ``query`` key or its own sort, is longer than 15,000 bytes as
                compact UTF-8 JSON, ``sort`` is empty, ``max_records`` or ``max_credits`` is less than 1,
                ``requests_per_second`` is not greater than 0, or ``resume`` comes from another query or sort or holds a
                pending ID that is not a post ID.
            TypeError: When ``resume.pending`` is one string instead of a tuple of post IDs.
            RequestValidationError: When the API does not accept the query, the sort or ``fields`` before any post
                was collected. Later, it stops the run instead.
        """
        checked_sort(checked_query(query), sort)
        searched_query(query, POST_QUERY_BY_IDS)
        return search_and_collect_posts(
            lambda cursor, page_size: self.search_es_dsl(
                query,
                sort=[sort],
                items_per_page=page_size,
                after=cursor,
                timeout=timeout,
                max_retries=max_retries,
            ),
            lambda post_id: self.collect(post_id, fields=fields, timeout=timeout, max_retries=max_retries),
            query=query,
            sort=sort,
            max_records=max_records,
            requests_per_second=requests_per_second,
            resume=checked_post_resume(resume, _checked_post_id),
            max_credits=max_credits,
        )

    def search_filter_and_collect(
        self,
        *,
        sort: str,
        max_records: int,
        requests_per_second: float = DEFAULT_REQUESTS_PER_SECOND,
        max_credits: int | None = None,
        fields: Sequence[str] | None = None,
        resume: PostSearchAndCollectResume | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        **filters: Unpack[PostEmployeeFilters],
    ) -> PostSearchAndCollectResult[PostEmployeeResponseModel]:
        """Search employee posts by field filters and collect each match's full post, in sort order.

        It works like ``search_and_collect``, with the filters of ``search_filter`` instead of a query: it pages
        through the IDs of the matches in the order of ``sort`` and collects them one ``collect`` request each, until
        it has ``max_records`` posts. Filters are keyword arguments, for example
        ``search_filter_and_collect(sort="last_updated", max_records=100, article_body="hiring")``. As in
        ``search_filter``, a filter does not take ``None``.

        Args:
            **filters: The filters, one keyword argument per filter field.
            sort: The field to sort by, ``"id"`` or ``"last_updated"``.
            max_records: How many posts to collect.
            requests_per_second: The most requests to send per second, searches and collects together. Set it to
                your plan's rate limit. Defaults to 5.
            max_credits: The most credits the run may be charged, added up from the ``x-credits-charged`` header of
                each collect. The run stops before a collect that would go over it, judged by the charge of the
                last collect, and returns a ``CreditLimitError`` as ``stopped_by``. The first collect is always sent.
                No limit when omitted.
            fields: Fields to return for each post. All fields are returned when omitted.
            resume: The ``resume`` of an earlier result, to carry on where that run stopped. Pass the same filters
                and sort.
            timeout: Seconds to wait at each step of each request, instead of the client's timeout.
            max_retries: Retries for each request, instead of the client's setting.

        Returns:
            The posts in sort order, the errors of posts that could not be collected, how many posts the filters
            matched, the credits used, the error that stopped the run, if any, and where to resume.

        Raises:
            ValueError: When a filter is ``None``, ``sort`` is empty, ``max_records`` or ``max_credits`` is less than 1,
                ``requests_per_second`` is not greater than 0, or ``resume`` comes from other filters or another sort or
                holds a pending ID that is not a post ID.
            TypeError: When ``resume.pending`` is one string instead of a tuple of post IDs.
            RequestValidationError: When the API does not accept the filters, the sort or ``fields`` before any post
                was collected. Later, it stops the run instead.
        """
        post_filters(filters)
        return search_and_collect_posts(
            lambda cursor, page_size: self.search_filter(
                items_per_page=page_size,
                after=cursor,
                sort=sort,
                timeout=timeout,
                max_retries=max_retries,
                **filters,
            ),
            lambda post_id: self.collect(post_id, fields=fields, timeout=timeout, max_retries=max_retries),
            query=filters,
            sort=sort,
            max_records=max_records,
            requests_per_second=requests_per_second,
            resume=checked_post_resume(resume, _checked_post_id),
            max_credits=max_credits,
        )


def _checked_post_id(post_id: SupportsIndex | str) -> int:
    number = positive_whole_number(post_id)
    if number is None:
        raise ValueError(INVALID_POST_ID)
    return number
