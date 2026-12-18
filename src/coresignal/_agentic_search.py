# ruff: noqa: PLR0913
# pylint: disable=too-many-arguments
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final, Literal, Protocol, cast, get_args

from coresignal._core import RequestOptions, SendRequest, json_object
from coresignal._errors import CoresignalError
from coresignal._response import ApiResponse
from coresignal.types.agentic_search import AgenticSearchEntity, AgenticSearchMode

BASE_PATH: Final = "/asapi/v1"
MODES: Final = frozenset(get_args(AgenticSearchMode))
ENTITIES: Final = frozenset(get_args(AgenticSearchEntity))
DEFAULT_SORT: Final = "_score"
INVALID_MODE: Final = 'mode must be "fast" or "advanced".'
NO_QUERY: Final = "The API returned no query."
NO_ENTITY: Final = "The API returned no entity for the query."
UNKNOWN_ENTITY: Final = (
    "The API returned a query for {entity!r} data, which this version of the SDK cannot search. Update the "
    "coresignal package."
)


class EsDslSearch(Protocol):
    def search_es_dsl(
        self,
        query: Mapping[str, Any],
        *,
        sort: Sequence[str] | None = None,
        items_per_page: int | None = None,
        after: str | int | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> ApiResponse[list[int]]: ...


@dataclass(frozen=True, slots=True)
class NlQueryResult:
    """The query ``get_query_by_nl_query`` generated from a prompt, and how many records it matches.

    Attributes:
        entity: The data the query searches: ``"employee"``, ``"company"`` or ``"job"``. With ``entity="auto"``, the
            data detected from the prompt.
        query: The generated query, in Elasticsearch Query DSL, without its sort. Pass it with ``sort`` to the
            ``search_and_collect`` or ``search_es_dsl`` function of the same data, such as
            ``client.company_multi_source.search_and_collect``.
        sort: The field the generated query sorts by, or ``"_score"`` when it names none.
        total_results: How many records the query matches, or ``None`` when the search that counts them failed or
            the API did not report a count.
        credits_remaining: Credits left on the account after generating the query, or ``None`` when the API did not
            say.
        search_error: The error of the search that counts the matches, or ``None`` when it succeeded. The query is
            returned even then, because generating it was charged.
    """

    entity: AgenticSearchEntity
    query: dict[str, Any]
    sort: str
    total_results: int | None
    credits_remaining: int | None
    search_error: CoresignalError | None


class AgenticSearch:
    """Agentic Search: describe the records you want in plain words and get a query that finds them.

    Reach it as ``client.agentic_search``. ``get_query_by_nl_query`` returns the query and how many records it
    matches, without collecting any. Check the count, then collect as many records as you need with the
    ``search_and_collect`` function of the data the query searches.

    Example:
        >>> found = client.agentic_search.get_query_by_nl_query(
        ...     "SaaS companies in Germany with more than 200 employees", entity="company"
        ... )
        >>> result = client.company_multi_source.search_and_collect(found.query, sort=found.sort, max_records=100)
    """

    def __init__(self, send: SendRequest, searches: Mapping[AgenticSearchEntity, EsDslSearch]) -> None:
        """Create the endpoint group. The client does this; you do not need to.

        Args:
            send: The client's request method.
            searches: The endpoint group of each kind of data, whose search counts the matches.
        """
        self._send = send
        self._searches = searches

    def get_query_by_nl_query(
        self,
        prompt: str,
        *,
        mode: AgenticSearchMode = "fast",
        entity: AgenticSearchEntity | Literal["auto"] | None = None,
        threshold: float | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> NlQueryResult:
        """Generate an Elasticsearch Query DSL query from a prompt and count the records it matches.

        Agentic Search generates the query without running it, and that request is charged. The function then sends
        one Elasticsearch DSL search of the same data to count the matches. That search costs no credits. No record
        is collected: pass the query and its sort to the ``search_and_collect`` function of that data to collect as
        many records as you choose.

        Args:
            prompt: The records to find, described in plain words.
            mode: ``"fast"``, optimized for speed, or ``"advanced"``, for more complex prompts and slower. Both take
                the same arguments and return the same result. Defaults to ``"fast"``.
            entity: The data to search: ``"employee"``, ``"company"`` or ``"job"``, or ``"auto"`` to detect it from
                the prompt. When the detection is not confident, the API refuses the request and charges no credits.
                When omitted, employee data is searched.
            threshold: The minimum similarity, from 0 to 1, for a synonym to be added to the search. Higher values
                keep only closer synonyms. When omitted, the API uses 0.97.
            timeout: Seconds to wait at each step of each request, instead of the client's timeout.
            max_retries: Retries for each request, instead of the client's setting.

        Returns:
            The data the query searches, the query without its sort, the sort, how many records the query matches,
            and the credits left on the account after generating the query.

        Raises:
            ValueError: When ``mode`` is not ``"fast"`` or ``"advanced"``.
            RequestValidationError: When the API does not accept the prompt, ``entity`` or ``threshold``, or cannot
                detect the data with ``entity="auto"``.
            CoresignalError: When the API returns no query, no entity for it, or a query for data this version of
                the SDK cannot search.
        """
        if mode not in MODES:
            raise ValueError(INVALID_MODE)
        generated = self._send(
            "POST",
            f"{BASE_PATH}/{mode}",
            json_body=json_object({"prompt": prompt, "return_data": False, "entity": entity, "threshold": threshold}),
            options=RequestOptions(timeout=timeout, max_retries=max_retries),
        )
        found_entity, query, sort = generated_query(generated.data)
        total_results: int | None = None
        search_error: CoresignalError | None = None
        try:
            page = self._searches[found_entity].search_es_dsl(
                query, sort=[sort], items_per_page=1, timeout=timeout, max_retries=max_retries
            )
            total_results = page.total_results
        except CoresignalError as error:
            search_error = error
        except ValueError as error:
            search_error = CoresignalError(str(error))
            search_error.__cause__ = error
        return NlQueryResult(
            entity=found_entity,
            query=query,
            sort=sort,
            total_results=total_results,
            credits_remaining=generated.credits_remaining,
            search_error=search_error,
        )


def generated_query(data: object) -> tuple[AgenticSearchEntity, dict[str, Any], str]:
    body = data.get("query") if isinstance(data, dict) else None
    query = body.get("query") if isinstance(body, dict) else None
    if not isinstance(data, dict) or not isinstance(body, dict) or not isinstance(query, dict):
        raise CoresignalError(NO_QUERY)
    entity = data.get("entity")
    if not isinstance(entity, str):
        raise CoresignalError(NO_ENTITY)
    if entity not in ENTITIES:
        raise CoresignalError(UNKNOWN_ENTITY.format(entity=entity))
    return cast("AgenticSearchEntity", entity), query, generated_sort(body.get("sort"))


def generated_sort(sort: object) -> str:
    if isinstance(sort, list) and sort and all(isinstance(field, str) for field in sort):
        return str(sort[0])
    return DEFAULT_SORT
