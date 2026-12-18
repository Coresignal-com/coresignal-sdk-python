# ruff: noqa: PLR0913
# pylint: disable=too-many-arguments
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from functools import partial
from typing import Any, Final, SupportsIndex, Unpack

from coresignal._core import (
    RequestOptions,
    SendRequest,
    checked_query,
    es_dsl_body,
    json_object,
    path_segment,
    query_params,
    search_body,
    searched_query,
    text_or_none,
)
from coresignal._data_requests import (
    DEFAULT_MAX_WAIT,
    DEFAULT_POLL_INTERVAL,
    DataRequests,
    WaitProgress,
    bulk_id_batches,
    bulk_ids,
    bulk_records,
)
from coresignal._paging import (
    DEFAULT_REQUESTS_PER_SECOND,
    CollectManyResult,
    Paginator,
    SearchAndCollectResult,
    SearchAndCollectResume,
    checked_sort,
    collect_many,
    iter_after,
    iter_preview,
    search_and_collect,
)
from coresignal._response import ApiResponse
from coresignal.types.data_requests import DataRequestCreated
from coresignal.types.employee_multi_source import (
    MultiSourceEmployeeBundle,
    MultiSourceEmployeeFilters,
    MultiSourceEmployeePreview,
    MultiSourceEmployeeResponseModel,
)
from coresignal.types.semantic_search import SemanticSearchResult

BASE_PATH: Final = "/cdapi/v2/employee_multi_source"
DATA_REQUESTS_PATH: Final = "/cdapi/v2/data_requests/employee_multi_source"
ENRICH_NEEDS_URL: Final = "Pass a non-empty social_url."
EMPTY_EMPLOYEE: Final = "employee must be an employee ID, a profile URL or a non-empty shorthand name."


class EmployeeMultiSource:
    """Multi-source employee data: one function per endpoint.

    Reach it as ``client.employee_multi_source``. Each endpoint function returns an ``ApiResponse`` whose ``data`` is
    the JSON the API sent; the helpers that send several requests, such as ``iter_search_es_dsl``, ``collect_many`` and
    ``search_and_collect``, return their own results. Parameters left as ``None`` are not sent, so the API's own
    defaults apply, except filters: a filter set to ``None`` finds the employees that have no value for it. Every
    function also takes ``timeout`` and ``max_retries`` to override the client's settings for that one request.
    """

    def __init__(self, send: SendRequest, data_requests: DataRequests) -> None:
        """Create the endpoint group. The client does this; you do not need to.

        Args:
            send: The client's request method.
            data_requests: The client's ``data_requests`` group, which the ``iter_bulk_collect`` functions use.
        """
        self._send = send
        self._data_requests = data_requests

    def collect(
        self,
        employee: int | str,
        *,
        fields: Sequence[str] | None = None,
        bundle: Sequence[MultiSourceEmployeeBundle] | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> ApiResponse[MultiSourceEmployeeResponseModel]:
        """Get one employee record by its ID, profile URL or shorthand name.

        Args:
            employee: The employee's numeric ID, their profile URL, or their shorthand name, the last part of that URL.
                A shorthand name made only of digits is read as an employee ID, so pass the profile URL for such a
                name. A ``#`` fragment in the URL is ignored.
            fields: Fields to return. All fields are returned when omitted.
            bundle: Bundles of fields to return and be charged for. The whole record is returned when omitted.
            timeout: Seconds to wait at each step of this request, instead of the client's timeout.
            max_retries: Retries for this request, instead of the client's setting.

        Returns:
            The employee record.

        Raises:
            ValueError: When ``employee`` is an empty name or has a ``.`` or ``..`` path segment.
            NotFoundError: When no employee matches.
        """
        if isinstance(employee, str) and not employee.strip():
            raise ValueError(EMPTY_EMPLOYEE)
        return self._send(
            "GET",
            f"{BASE_PATH}/collect/{path_segment(employee)}",
            params=query_params(fields=fields, bundle=bundle),
            options=RequestOptions(timeout=timeout, max_retries=max_retries),
        )

    def enrich(
        self,
        *,
        social_url: str,
        fields: Sequence[str] | None = None,
        bundle: Sequence[MultiSourceEmployeeBundle] | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> ApiResponse[MultiSourceEmployeeResponseModel]:
        """Find one employee record by their profile URL.

        Args:
            social_url: The employee's professional network profile URL. Surrounding spaces are removed.
            fields: Fields to return. All fields are returned when omitted.
            bundle: Bundles of fields to return and be charged for. The whole record is returned when omitted.
            timeout: Seconds to wait at each step of this request, instead of the client's timeout.
            max_retries: Retries for this request, instead of the client's setting.

        Returns:
            The employee record.

        Raises:
            ValueError: When ``social_url`` is blank.
            RequestValidationError: When the API does not accept the URL.
            NotFoundError: When no employee matches.
        """
        url = text_or_none(social_url)
        if url is None:
            raise ValueError(ENRICH_NEEDS_URL)
        return self._send(
            "GET",
            f"{BASE_PATH}/enrich",
            params=query_params(social_url=url, fields=fields, bundle=bundle),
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
    ) -> ApiResponse[list[int]]:
        """Search employees with an Elasticsearch Query DSL query and get the IDs of the matches.

        Args:
            query: The query, written in Elasticsearch Query DSL: what the API takes as ``query``, not the whole body.
            sort: Fields to sort by, for example ``["_score"]`` or ``["id"]``.
            items_per_page: How many IDs to return per page, from 1 to 1000.
            after: The cursor for the next page, from ``next_page_after`` of the previous response.
            timeout: Seconds to wait at each step of this request, instead of the client's timeout.
            max_retries: Retries for this request, instead of the client's setting.

        Returns:
            The IDs of the matching employees. ``next_page_after`` is the cursor for the next page, or ``None`` on
            the last page, and ``total_results`` counts all matches.
        """
        return self._send(
            "POST",
            f"{BASE_PATH}/search/es_dsl",
            params=query_params(items_per_page=items_per_page, after=after),
            json_body=search_body(query, sort),
            options=RequestOptions(timeout=timeout, max_retries=max_retries),
        )

    def search_es_dsl_preview(
        self,
        query: Mapping[str, Any],
        *,
        sort: Sequence[str] | None = None,
        page: int | None = None,
        snapshot: bool | None = None,
        snapshot_token: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> ApiResponse[list[MultiSourceEmployeePreview]]:
        """Search employees with an Elasticsearch Query DSL query and get a short preview of each match.

        Args:
            query: The query, written in Elasticsearch Query DSL: what the API takes as ``query``, not the whole body.
            sort: Fields to sort by, for example ``["_score"]`` or ``["id"]``.
            page: The page to return, from 1 to 50.
            snapshot: Set to ``True`` on page 1 to keep later pages consistent; the response then carries a
                ``snapshot_token``.
            snapshot_token: The token from a previous response, to page through the same results.
            timeout: Seconds to wait at each step of this request, instead of the client's timeout.
            max_retries: Retries for this request, instead of the client's setting.

        Returns:
            A short preview of each matching employee.
        """
        return self._send(
            "POST",
            f"{BASE_PATH}/search/es_dsl/preview",
            params=query_params(page=page, snapshot=snapshot, snapshot_token=snapshot_token),
            json_body=search_body(query, sort),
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
        **filters: Unpack[MultiSourceEmployeeFilters],
    ) -> ApiResponse[list[int]]:
        """Search employees by field filters and get the IDs of the matches.

        Filters are keyword arguments, for example
        ``search_filter(location_country="Lithuania", active_experience_title="Data Engineer")``. Filters held in a
        dict go in as ``search_filter(**filters)``. A filter set to ``None`` finds the employees that have no value
        for it; ``exclude_`` filters do not accept ``None``.

        Args:
            **filters: The filters, one keyword argument per filter field.
            items_per_page: How many IDs to return per page, from 1 to 1000.
            after: The cursor for the next page, from ``next_page_after`` of the previous response.
            sort: The field to sort by, ``"id"`` or ``"last_updated"``.
            timeout: Seconds to wait at each step of this request, instead of the client's timeout.
            max_retries: Retries for this request, instead of the client's setting.

        Returns:
            The IDs of the matching employees. ``next_page_after`` is the cursor for the next page, or ``None`` on
            the last page, and ``total_results`` counts all matches.
        """
        return self._send(
            "POST",
            f"{BASE_PATH}/search/filter",
            params=query_params(items_per_page=items_per_page, after=after, sort=sort),
            json_body=dict(filters),
            options=RequestOptions(timeout=timeout, max_retries=max_retries),
        )

    def search_filter_preview(
        self,
        *,
        page: int | None = None,
        snapshot: bool | None = None,
        snapshot_token: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        **filters: Unpack[MultiSourceEmployeeFilters],
    ) -> ApiResponse[list[MultiSourceEmployeePreview]]:
        """Search employees by field filters and get a short preview of each match.

        Filters are keyword arguments, for example ``search_filter_preview(location_country="Lithuania", page=2)``.
        Filters held in a dict go in as ``search_filter_preview(**filters)``. A filter set to ``None`` finds the
        employees that have no value for it; ``exclude_`` filters do not accept ``None``.

        Args:
            **filters: The filters, one keyword argument per filter field.
            page: The page to return, from 1 to 50.
            snapshot: Set to ``True`` on page 1 to keep later pages consistent; the response then carries a
                ``snapshot_token``.
            snapshot_token: The token from a previous response, to page through the same results.
            timeout: Seconds to wait at each step of this request, instead of the client's timeout.
            max_retries: Retries for this request, instead of the client's setting.

        Returns:
            A short preview of each matching employee.
        """
        return self._send(
            "POST",
            f"{BASE_PATH}/search/filter/preview",
            params=query_params(page=page, snapshot=snapshot, snapshot_token=snapshot_token),
            json_body=dict(filters),
            options=RequestOptions(timeout=timeout, max_retries=max_retries),
        )

    def semantic_search_es_dsl(
        self,
        query: Mapping[str, Any],
        *,
        sort: Sequence[str] | None = None,
        items_per_page: int | None = None,
        after: str | int | None = None,
        threshold: float | None = None,
        boost: float | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> ApiResponse[SemanticSearchResult]:
        """Search employees with an Elasticsearch Query DSL query, with synonyms added to some of its phrases.

        Synonyms are injected only into a ``match_phrase`` on ``active_experience_title``,
        ``experience.position_title`` or ``headline``. Every other part of the query runs unchanged.

        Args:
            query: The query, written in Elasticsearch Query DSL: what the API takes as ``query``, not the whole body.
            sort: Fields to sort by, for example ``["_score"]`` or ``["id"]``.
            items_per_page: How many IDs to return per page, from 1 to 1000.
            after: The cursor for the next page, from ``next_page_after`` of the previous response.
            threshold: The minimum confidence score, from 0 to 1, for a synonym to be added. Keep it the same on
                every page.
            boost: The score boost, from 0 to 1, added to a synonym's confidence when its seniority level matches the
                original phrase. Keep it the same on every page.
            timeout: Seconds to wait at each step of this request, instead of the client's timeout.
            max_retries: Retries for this request, instead of the client's setting.

        Returns:
            The IDs of the matching employees under ``results``, and the synonyms that were added under
            ``metadata``.
        """
        return self._send(
            "POST",
            f"{BASE_PATH}/semantic_search/es_dsl",
            params=query_params(items_per_page=items_per_page, threshold=threshold, boost=boost, after=after),
            json_body=search_body(query, sort),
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
    ) -> Paginator[int, list[int]]:
        """Search employees with an Elasticsearch Query DSL query and go through the IDs of every match, page by page.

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
            The IDs of the matching employees: loop over it for each ID, or over ``pages()`` for each page's full
            response. Each request is sent when the loop needs it.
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

    def iter_search_es_dsl_preview(
        self,
        query: Mapping[str, Any],
        *,
        sort: Sequence[str] | None = None,
        max_pages: int | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> Paginator[MultiSourceEmployeePreview, list[MultiSourceEmployeePreview]]:
        """Search employees with an Elasticsearch Query DSL query and go through a preview of every match, page by page.

        Page 1 asks for a snapshot and later pages pass its ``snapshot_token``, so every page comes from the same
        results. Paging stops after the page that reaches ``total_results``, at an empty page, or after page 50.

        Args:
            query: The query, written in Elasticsearch Query DSL: what the API takes as ``query``, not the whole body.
            sort: Fields to sort by, for example ``["_score"]`` or ``["id"]``.
            max_pages: The most pages to request, from 1 to 50. Up to 50 pages are requested when omitted.
            timeout: Seconds to wait at each step of each request, instead of the client's timeout.
            max_retries: Retries for each request, instead of the client's setting.

        Returns:
            A short preview of each matching employee: loop over it for each preview, or over ``pages()`` for each
            page's full response. Each request is sent when the loop needs it.

        Raises:
            ValueError: When ``max_pages`` is not from 1 to 50.
        """
        return iter_preview(
            lambda page, snapshot, snapshot_token: self.search_es_dsl_preview(
                query,
                sort=sort,
                page=page,
                snapshot=snapshot,
                snapshot_token=snapshot_token,
                timeout=timeout,
                max_retries=max_retries,
            ),
            max_pages,
        )

    def iter_search_filter(
        self,
        *,
        items_per_page: int | None = None,
        after: str | int | None = None,
        sort: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        **filters: Unpack[MultiSourceEmployeeFilters],
    ) -> Paginator[int, list[int]]:
        """Search employees by field filters and go through the IDs of every match, page by page.

        Filters are keyword arguments, as in ``search_filter``. Each page is one ``search_filter`` request. The next
        request continues from the previous page's ``next_page_after``, until the API sends no more cursor.

        Args:
            **filters: The filters, one keyword argument per filter field.
            items_per_page: How many IDs to get per request, from 1 to 1000.
            after: A ``next_page_after`` cursor to continue from. Paging starts on the first page when omitted.
            sort: The field to sort by, ``"id"`` or ``"last_updated"``.
            timeout: Seconds to wait at each step of each request, instead of the client's timeout.
            max_retries: Retries for each request, instead of the client's setting.

        Returns:
            The IDs of the matching employees: loop over it for each ID, or over ``pages()`` for each page's full
            response. Each request is sent when the loop needs it.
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

    def iter_search_filter_preview(
        self,
        *,
        max_pages: int | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        **filters: Unpack[MultiSourceEmployeeFilters],
    ) -> Paginator[MultiSourceEmployeePreview, list[MultiSourceEmployeePreview]]:
        """Search employees by field filters and go through a preview of every match, page by page.

        Filters are keyword arguments, as in ``search_filter_preview``. Page 1 asks for a snapshot and later pages
        pass its ``snapshot_token``, so every page comes from the same results. Paging stops after the page that
        reaches ``total_results``, at an empty page, or after page 50.

        Args:
            **filters: The filters, one keyword argument per filter field.
            max_pages: The most pages to request, from 1 to 50. Up to 50 pages are requested when omitted.
            timeout: Seconds to wait at each step of each request, instead of the client's timeout.
            max_retries: Retries for each request, instead of the client's setting.

        Returns:
            A short preview of each matching employee: loop over it for each preview, or over ``pages()`` for each
            page's full response. Each request is sent when the loop needs it.

        Raises:
            ValueError: When ``max_pages`` is not from 1 to 50.
        """
        return iter_preview(
            lambda page, snapshot, snapshot_token: self.search_filter_preview(
                page=page,
                snapshot=snapshot,
                snapshot_token=snapshot_token,
                timeout=timeout,
                max_retries=max_retries,
                **filters,
            ),
            max_pages,
        )

    def iter_semantic_search_es_dsl(
        self,
        query: Mapping[str, Any],
        *,
        sort: Sequence[str] | None = None,
        items_per_page: int | None = None,
        after: str | int | None = None,
        threshold: float | None = None,
        boost: float | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> Paginator[int, SemanticSearchResult]:
        """Search employees with synonyms added, as ``semantic_search_es_dsl`` does, and go through every matching ID.

        Each page is one ``semantic_search_es_dsl`` request with the same ``threshold`` and ``boost``. The next
        request continues from the previous page's ``next_page_after``, until the API sends no more cursor. The
        synonyms that were added are in each page's ``metadata``, through ``pages()``.

        Args:
            query: The query, written in Elasticsearch Query DSL: what the API takes as ``query``, not the whole body.
            sort: Fields to sort by, for example ``["_score"]`` or ``["id"]``.
            items_per_page: How many IDs to get per request, from 1 to 1000.
            after: A ``next_page_after`` cursor to continue from. Paging starts on the first page when omitted.
            threshold: The minimum confidence score, from 0 to 1, for a synonym to be added.
            boost: The score boost, from 0 to 1, added to a synonym's confidence when its seniority level matches the
                original phrase.
            timeout: Seconds to wait at each step of each request, instead of the client's timeout.
            max_retries: Retries for each request, instead of the client's setting.

        Returns:
            The IDs of the matching employees: loop over it for each ID, or over ``pages()`` for each page's full
            response. Each request is sent when the loop needs it.
        """
        return iter_after(
            lambda cursor: self.semantic_search_es_dsl(
                query,
                sort=sort,
                items_per_page=items_per_page,
                after=cursor,
                threshold=threshold,
                boost=boost,
                timeout=timeout,
                max_retries=max_retries,
            ),
            lambda result: result.get("results", []),
            after,
        )

    def collect_many(
        self,
        employees: Iterable[int | str],
        *,
        fields: Sequence[str] | None = None,
        bundle: Sequence[MultiSourceEmployeeBundle] | None = None,
        max_credits: int | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> CollectManyResult[int | str, MultiSourceEmployeeResponseModel]:
        """Collect many employee records, one ``collect`` request each, in the order given.

        Each record is collected once, even when its ID is given more than once or in more than one form, such as
        ``1`` and ``"1"``. An ID that fails does not stop the others, except at a ``PaymentRequiredError``, an
        ``AuthenticationError``, a ``RateLimitError`` or a third ``ServerError`` in a row: later IDs would fail the
        same way, so the run stops there and lists the IDs it did not try in ``not_collected``. The results come back
        when the run ends, so an interrupted run returns nothing: send long lists in batches, for example one search
        page at a time with ``pages()``.

        Args:
            employees: Employee IDs, profile URLs or shorthand names, as ``collect`` takes them.
            fields: Fields to return for each record. All fields are returned when omitted.
            bundle: Bundles of fields to return and be charged for, as in ``collect``.
            max_credits: The most credits the run may be charged, added up from the ``x-credits-charged`` header of
                each collect. The run stops before a collect that would go over it, judged by the charge of the
                last collect, and returns a ``CreditLimitError`` as ``stopped_by``. The first collect is always sent.
                No limit when omitted.
            timeout: Seconds to wait at each step of each request, instead of the client's timeout.
            max_retries: Retries for each request, instead of the client's setting.

        Returns:
            The record of each collected ID, the error of each ID that failed, and the IDs not collected.

        Raises:
            TypeError: When the IDs are given as one string or as a mapping, such as a semantic search page's data,
                instead of a collection.
            ValueError: When ``max_credits`` is less than 1.
        """
        return collect_many(
            lambda record_id: self.collect(
                record_id,
                fields=fields,
                bundle=bundle,
                timeout=timeout,
                max_retries=max_retries,
            ),
            employees,
            path_segment,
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
        bundle: Sequence[MultiSourceEmployeeBundle] | None = None,
        resume: SearchAndCollectResume | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> SearchAndCollectResult[MultiSourceEmployeeResponseModel]:
        """Search employees with an Elasticsearch Query DSL query and collect each match's full record, in sort order.

        One call does what ``iter_search_es_dsl`` and ``collect_many`` do together: it pages through the IDs of the
        matches in the order of ``sort`` and collects them one ``collect`` request each, until it has ``max_records``
        records. Requests are spaced to ``requests_per_second``. A record that cannot be collected, such as one
        removed since the search, is listed in ``errors`` and the next match is taken instead. The run stops at a
        ``PaymentRequiredError``, an ``AuthenticationError``, a ``RateLimitError``, a ``TransportError``, a
        ``RequestValidationError``, a third ``ServerError`` in a row or an error from a search request, and returns
        what it collected; pass its ``resume`` to carry on, from the records that failed last. A record whose request
        may have reached the API before the connection failed is listed in ``errors`` instead, so a resume does not
        send it again. Each collected record is charged like ``collect``.

        Args:
            query: The query, written in Elasticsearch Query DSL, without a sort: what the API takes as ``query``, not
                the whole body.
            sort: The field to sort by, sent as given, such as ``"_score"`` for the best matches first or ``"id"``.
            max_records: How many records to collect.
            requests_per_second: The most requests to send per second, searches and collects together. Set it to
                your plan's rate limit. Defaults to 5.
            max_credits: The most credits the run may be charged, added up from the ``x-credits-charged`` header of
                each collect. The run stops before a collect that would go over it, judged by the charge of the
                last collect, and returns a ``CreditLimitError`` as ``stopped_by``. The first collect is always sent.
                No limit when omitted.
            fields: Fields to return for each record. All fields are returned when omitted.
            bundle: Bundles of fields to return and be charged for, as in ``collect``.
            resume: The ``resume`` of an earlier result, to carry on where that run stopped. Pass the same query and
                sort.
            timeout: Seconds to wait at each step of each request, instead of the client's timeout.
            max_retries: Retries for each request, instead of the client's setting.

        Returns:
            The records in sort order, the errors of records that could not be collected, how many records the query
            matched, the credits used, the error that stopped the run, if any, and where to resume.

        Raises:
            ValueError: When the query has a top-level ``query`` key or its own sort, is longer than 15,000 bytes as
                compact UTF-8 JSON, ``sort`` is empty, ``max_records`` or ``max_credits`` is less than 1,
                ``requests_per_second`` is not greater than 0, or ``resume`` comes from another query or sort.
            RequestValidationError: When the API does not accept the query, the sort, ``fields`` or ``bundle``
                before any record was collected. Later, it stops the run instead.
        """
        checked_sort(checked_query(query), sort)
        searched_query(query)
        return search_and_collect(
            lambda cursor, page_size: self.search_es_dsl(
                query,
                sort=sort,
                items_per_page=page_size,
                after=cursor,
                timeout=timeout,
                max_retries=max_retries,
            ),
            lambda employee_id: self.collect(
                employee_id,
                fields=fields,
                bundle=bundle,
                timeout=timeout,
                max_retries=max_retries,
            ),
            query=query,
            sort=sort,
            max_records=max_records,
            requests_per_second=requests_per_second,
            resume=resume,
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
        bundle: Sequence[MultiSourceEmployeeBundle] | None = None,
        resume: SearchAndCollectResume | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        **filters: Unpack[MultiSourceEmployeeFilters],
    ) -> SearchAndCollectResult[MultiSourceEmployeeResponseModel]:
        """Search employees by field filters and collect each match's full record, in sort order.

        It works like ``search_and_collect``, with the filters of ``search_filter`` instead of a query: it pages
        through the IDs of the matches in the order of ``sort`` and collects them one ``collect`` request each, until
        it has ``max_records`` records. Filters are keyword arguments, for example
        ``search_filter_and_collect(sort="last_updated", max_records=100, location_country="Lithuania")``. As in
        ``search_filter``, a filter set to ``None`` finds the employees that have no value for it.

        Args:
            **filters: The filters, one keyword argument per filter field.
            sort: The field to sort by, ``"id"`` or ``"last_updated"``.
            max_records: How many records to collect.
            requests_per_second: The most requests to send per second, searches and collects together. Set it to
                your plan's rate limit. Defaults to 5.
            max_credits: The most credits the run may be charged, added up from the ``x-credits-charged`` header of
                each collect. The run stops before a collect that would go over it, judged by the charge of the
                last collect, and returns a ``CreditLimitError`` as ``stopped_by``. The first collect is always sent.
                No limit when omitted.
            fields: Fields to return for each record. All fields are returned when omitted.
            bundle: Bundles of fields to return and be charged for, as in ``collect``.
            resume: The ``resume`` of an earlier result, to carry on where that run stopped. Pass the same filters
                and sort.
            timeout: Seconds to wait at each step of each request, instead of the client's timeout.
            max_retries: Retries for each request, instead of the client's setting.

        Returns:
            The records in sort order, the errors of records that could not be collected, how many records the
            filters matched, the credits used, the error that stopped the run, if any, and where to resume.

        Raises:
            ValueError: When ``sort`` is empty, ``max_records`` or ``max_credits`` is less than 1,
                ``requests_per_second`` is not greater than 0, or ``resume`` comes from other filters or another sort.
            RequestValidationError: When the API does not accept the filters, the sort, ``fields`` or ``bundle``
                before any record was collected. Later, it stops the run instead.
        """
        return search_and_collect(
            lambda cursor, page_size: self.search_filter(
                items_per_page=page_size,
                after=cursor,
                sort=sort,
                timeout=timeout,
                max_retries=max_retries,
                **filters,
            ),
            lambda employee_id: self.collect(
                employee_id,
                fields=fields,
                bundle=bundle,
                timeout=timeout,
                max_retries=max_retries,
            ),
            query=filters,
            sort=sort,
            max_records=max_records,
            requests_per_second=requests_per_second,
            resume=resume,
            max_credits=max_credits,
        )

    def bulk_collect_ids(
        self,
        employee_ids: Iterable[SupportsIndex | str],
        *,
        webhook_url: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> ApiResponse[DataRequestCreated]:
        """Start a Bulk Collect request for employee records by ID, up to 10,000 in one request.

        The API prepares the records as files. Pass the ``request_id`` this returns to
        ``client.data_requests.wait_for_files``, then save each file with ``client.data_requests.download``. Each
        call starts a new request, which is charged even when the same IDs were sent before.

        Args:
            employee_ids: The employees' numeric IDs, each given once: integers, including integer types such
                as NumPy's, or strings of digits.
            webhook_url: A URL to get notified at when the data request is ready. It is optional.
            timeout: Seconds to wait at each step of this request, instead of the client's timeout.
            max_retries: Retries for this request, instead of the client's setting.

        Returns:
            The ``request_id`` of the new request, with status 201.

        Raises:
            ValueError: When an ID is not a positive whole number or a string of its digits.
            TypeError: When the IDs are given as one string or as a mapping instead of a collection.
            PaymentRequiredError: When the account does not have enough credits.
            RequestValidationError: When there are more than 10,000 IDs or an ID is given twice.
        """
        return self._send(
            "POST",
            f"{DATA_REQUESTS_PATH}/ids",
            json_body=json_object({"ids": bulk_ids(employee_ids), "webhook_url": webhook_url}),
            options=RequestOptions(timeout=timeout, max_retries=max_retries),
        )

    def bulk_collect_es_dsl(
        self,
        query: Mapping[str, Any],
        *,
        limit: int | None = None,
        webhook_url: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> ApiResponse[DataRequestCreated]:
        """Start a Bulk Collect request for the employees an Elasticsearch Query DSL query matches.

        It takes the same ``query`` as ``search_es_dsl``. The API prepares the matching records as files. Pass the
        ``request_id`` this returns to ``client.data_requests.wait_for_files``, then save each file with
        ``client.data_requests.download``. A request that matches more than 10,000 records fails, so use ``limit``
        for a broad query.

        Args:
            query: The query, written in Elasticsearch Query DSL: what the API takes as ``query``, not the whole body.
            limit: The most records to collect, up to 10,000. Every match is collected when omitted.
            webhook_url: A URL to get notified at when the data request is ready. It is optional.
            timeout: Seconds to wait at each step of this request, instead of the client's timeout.
            max_retries: Retries for this request, instead of the client's setting.

        Returns:
            The ``request_id`` of the new request, with status 201.

        Raises:
            PaymentRequiredError: When the account does not have enough credits.
            APIStatusError: With status 409, while an identical request, with the same query, ``limit`` and
                ``webhook_url``, is still in progress. The same request sent after that one has finished starts a
                new request, which is charged again.
        """
        return self._send(
            "POST",
            f"{DATA_REQUESTS_PATH}/es_dsl",
            json_body=json_object(
                {"es_dsl_query": es_dsl_body(query, None), "limit": limit, "webhook_url": webhook_url}
            ),
            options=RequestOptions(timeout=timeout, max_retries=max_retries),
        )

    def iter_bulk_collect_ids(
        self,
        employee_ids: Iterable[SupportsIndex | str],
        *,
        poll_interval: float = DEFAULT_POLL_INTERVAL,
        max_wait: float = DEFAULT_MAX_WAIT,
        on_progress: Callable[[WaitProgress], object] | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> Iterator[MultiSourceEmployeeResponseModel]:
        """Collect employee records by ID with Bulk Collect, and go through them one by one.

        It does in one call what ``bulk_collect_ids`` and ``client.data_requests`` do in steps: it starts the request,
        waits for its files, downloads each file to a temporary file, deleted after, and gives the records in it. Each
        ID is collected once, even when it is given more than once. More than 10,000 IDs are sent as several requests of
        up to 10,000, one after another: the next starts only once the loop has gone through the records of the one
        before, so leaving the loop early starts no more requests. Each request is charged when it starts, for the
        records it matches. A request that matched no records is skipped, and when none matched, it raises
        ``NoRecordsError``. Any other error after a request has started, such as a lost connection while downloading a
        file, carries a note with the request's ID, so ``client.data_requests`` can still wait for it and download its
        files.

        Args:
            employee_ids: The employees' numeric IDs: integers, including integer types such as NumPy's, or strings of
                digits.
            poll_interval: Seconds between two checks of a request's files. Defaults to 10.
            max_wait: Seconds to wait for a request's files before giving up. Defaults to 1800, half an hour.
            on_progress: Called with a ``WaitProgress`` after each check that finds a request's files not ready yet,
                such as ``print``. An error it raises ends the wait and is raised. The time it takes counts toward
                ``max_wait``.
            timeout: Seconds to wait at each step of each request, instead of the client's timeout.
            max_retries: Retries for each request, instead of the client's setting.

        Yields:
            Each record, with the same fields as ``collect`` returns.

        Raises:
            ValueError: When an ID is not a positive whole number or a string of its digits, or ``poll_interval`` or
                ``max_wait`` is not greater than 0, before any request.
            TypeError: When the IDs are given as one string or as a mapping instead of a collection.
            PaymentRequiredError: When the account does not have enough credits. With several requests, the records of
                the requests before it have come first.
            NoRecordsError: When none of the requests matched any records, a ``NotFoundError`` too.
            NotFoundError: When one of a request's files is not found, after the records before it.
            TimeoutError: When a request's files are not ready after ``max_wait`` seconds. Its message names the
                request, which keeps running, so ``client.data_requests`` can still wait for it and download its files.
        """
        yield from bulk_records(
            self._data_requests,
            (
                partial(self.bulk_collect_ids, batch, timeout=timeout, max_retries=max_retries)
                for batch in bulk_id_batches(employee_ids)
            ),
            poll_interval=poll_interval,
            max_wait=max_wait,
            on_progress=on_progress,
            timeout=timeout,
            max_retries=max_retries,
        )

    def iter_bulk_collect_es_dsl(
        self,
        query: Mapping[str, Any],
        *,
        limit: int | None = None,
        poll_interval: float = DEFAULT_POLL_INTERVAL,
        max_wait: float = DEFAULT_MAX_WAIT,
        on_progress: Callable[[WaitProgress], object] | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> Iterator[MultiSourceEmployeeResponseModel]:
        """Collect the employees an Elasticsearch Query DSL query matches with Bulk Collect, one by one.

        It does in one call what ``bulk_collect_es_dsl`` and ``client.data_requests`` do in steps: it starts the
        request, waits for its files, downloads each file to a temporary file, deleted after, and gives the records in
        it. The request is charged when it starts, for the records it matches. A request that matches more than 10,000
        records fails, so use ``limit`` for a broad query. A query that matched no records raises ``NoRecordsError``.
        Any other error after the request has started, such as a lost connection while downloading a file, carries a
        note with the request's ID, so ``client.data_requests`` can still wait for it and download its files.

        Args:
            query: The query, written in Elasticsearch Query DSL: what the API takes as ``query``, not the whole body.
            limit: The most records to collect, up to 10,000. Every match is collected when omitted.
            poll_interval: Seconds between two checks of the request's files. Defaults to 10.
            max_wait: Seconds to wait for the request's files before giving up. Defaults to 1800, half an hour.
            on_progress: Called with a ``WaitProgress`` after each check that finds the request's files not ready yet,
                such as ``print``. An error it raises ends the wait and is raised. The time it takes counts toward
                ``max_wait``.
            timeout: Seconds to wait at each step of each request, instead of the client's timeout.
            max_retries: Retries for each request, instead of the client's setting.

        Yields:
            Each record, with the same fields as ``collect`` returns.

        Raises:
            ValueError: When the query has a top-level ``query`` key, or ``poll_interval`` or ``max_wait`` is not
                greater than 0, before any request.
            PaymentRequiredError: When the account does not have enough credits.
            NoRecordsError: When the query matched no records, a ``NotFoundError`` too.
            NotFoundError: When one of the request's files is not found, after the records before it.
            RequestValidationError: When the query matched more than 10,000 records.
            APIStatusError: With status 409, while an identical request, with the same query and ``limit``, is still
                in progress.
            TimeoutError: When the files are not ready after ``max_wait`` seconds. Its message names the request,
                which keeps running, so ``client.data_requests`` can still wait for it and download its files.
        """
        yield from bulk_records(
            self._data_requests,
            [partial(self.bulk_collect_es_dsl, query, limit=limit, timeout=timeout, max_retries=max_retries)],
            poll_interval=poll_interval,
            max_wait=max_wait,
            on_progress=on_progress,
            timeout=timeout,
            max_retries=max_retries,
        )
