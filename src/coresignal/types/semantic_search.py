from typing import TypedDict


class InjectedSynonym(TypedDict, total=False):
    """A synonym that semantic search added to the query.

    Attributes:
        field: The field the synonym was added to.
        original: The term in the query.
        synonym: The synonym that was added.
        score: How confident the match is, from 0 to 1.
        boosted: Whether the score was boosted.
    """

    field: str
    original: str
    synonym: str
    score: float
    boosted: bool


class SemanticSearchMetadata(TypedDict, total=False):
    """What semantic search did to the query.

    Attributes:
        threshold: The minimum confidence score a synonym needed.
        synonyms_injected: The synonyms that were added.
    """

    threshold: float
    synonyms_injected: list[InjectedSynonym]


class SemanticSearchResult(TypedDict, total=False):
    """The body of a semantic search response.

    Attributes:
        metadata: What semantic search did to the query.
        results: IDs of the matching records.
    """

    metadata: SemanticSearchMetadata
    results: list[int]
