# Generated from the public Coresignal API specification. Do not edit.
# pylint: disable=line-too-long,too-many-lines

from __future__ import annotations

from typing import TypedDict


class CommentItem(TypedDict, total=False):
    full_name: str | None
    headline: str | None
    profile_url: str | None
    body: str | None
    reaction_count: int | None
    date_published: str | None
    created_at: str | None
    updated_at: str | None
    deleted: int | None


class MentionItem(TypedDict, total=False):
    full_name: str | None
    url: str | None


class PostCompanyFilters(TypedDict, total=False):
    company_url: str
    """
    Professional network URL of the company that authored the post. Takes the full URL; a shorthand name does not match.
    """
    article_body: str
    """
    Text in the body of the company post. E.g.: 'hiring'; '(product launch) OR announcement'
    """
    comments_profile_url: str
    """
    Professional network profile URL of a commenter on the post. Takes the full URL; a shorthand name does not match.
    """
    comments_body: str
    """
    Text in the body of a comment on the post. E.g.: 'congratulations'; '(great news) OR welcome'
    """
    date_published_gte: str
    """
    Date when the post was published. Greater (or equal) than {value}. Format: YYYY-MM-DD. E.g.: 2021-02-26
    """
    date_published_lte: str
    """
    Date when the post was published. Less (or equal) than {value}. Format: YYYY-MM-DD. E.g.: 2021-02-26
    """


class ResharedPostItem(TypedDict, total=False):
    id: str | None
    url: str | None
    author_name: str | None
    author_profile_url: str | None
    article_body: str | None
    image_url: list[str] | None
    hashtags: list[str] | None
    date_published: str | None
    company_id: int | None


class PostCompanyResponseModel(TypedDict, total=False):
    id: int | None
    url: str | None
    company_id: int | None
    company_source_id: int | None
    company_name: str | None
    company_url: str | None
    company_headline: str | None
    company_logo_url: str | None
    company_posts_count: int | None
    follower_count: int | None
    date_published: str | None
    created_at: str | None
    deleted: int | None
    updated_at: str | None
    processed_at: str | None
    received_at: str | None
    article_body: str | None
    image_url: str | None
    hashtags: list[str] | None
    mentions: list[MentionItem] | None
    reaction_count: int | None
    comment_count: int | None
    comments: list[CommentItem] | None
    reshared_post: ResharedPostItem | None
