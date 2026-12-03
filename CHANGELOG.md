# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## 0.1.0 - 2026-12-03

### Added

- A README with installation, authentication, examples of every function of each dataset, responses, paging,
  collecting many records, errors and retries, and the versioning policy.
- `Coresignal` client with one pool of connections, a 60-second default timeout for each step of a request with at
  most 10 seconds to connect, and the API key taken from `api_key` or the `CORESIGNAL_API_KEY` environment variable.
  `base_url` is the address of the API without `/cdapi`, `https://api.coresignal.com` by default.
- Works with httpx 0.27 or newer, below 1.0. The 1.0 development builds of httpx change its API, so httpx 1.0 waits
  for a later release of the SDK.
- Automatic retries only for requests that cannot have run: 429 and 503 responses, refused connections and connection
  timeouts. The wait starts at 0.5 seconds and doubles up to 60 seconds, and the API's `Retry-After` is followed for
  up to 60 seconds.
  Other failures are raised at once.
- Typed errors that keep the server's message unchanged, with the status, body, headers, number of attempts and the
  wait the API asked for. Errors can be pickled, so they cross process boundaries intact.
- `client.company_multi_source` with one function per multi-source company endpoint: `collect` (by ID, profile URL
  or shorthand name), `enrich` (by website or social URL), `search_es_dsl`, `search_es_dsl_preview`,
  `search_filter`, `search_filter_preview` and `semantic_search_es_dsl`. Filters are typed keyword arguments, and a
  filter set to `None` finds the companies without a value for it. Other parameters left as `None` are not sent, and
  every function takes `timeout` and `max_retries` for that one request.
- `client.employee_multi_source` with one function per multi-source employee endpoint: `collect` (by ID, profile URL
  or shorthand name), `enrich` (by profile URL), `search_es_dsl`, `search_es_dsl_preview`, `search_filter`,
  `search_filter_preview` and `semantic_search_es_dsl`, with the same per-request `timeout` and `max_retries`.
  Filters are typed keyword arguments, and a filter set to `None` finds the employees without a value for it.
- `client.job_multi_source` with one function per multi-source job endpoint: `collect` (by job ID), `search_es_dsl`,
  `search_es_dsl_preview` and `semantic_search_es_dsl`, with the same per-request `timeout` and `max_retries`.
- An `iter_` version of every search function, returning a `Paginator`. Looping over it gives each result, and
  `pages()` gives each page's full response with its headers. The search iterators follow `next_page_after` from
  page to page; the preview iterators page on one snapshot, stop after the last result, at an empty page, after
  page 50 or after `max_pages`, and fetch each page only once. Requests are sent only as the loop needs them.
- `collect_many` on every dataset: it collects each record once, in the order given, also when its ID comes in more
  than one form such as `1` and `"1"`, and returns a `CollectManyResult` with the records and the errors by ID. It
  stops at the first `PaymentRequiredError`, `AuthenticationError` or `RateLimitError`, or at a third `ServerError`
  in a row, and lists the IDs it did not try. A single string or a mapping, such as a semantic search page's `data`,
  raises `TypeError`.
- `search_and_collect` on every dataset: it searches with an Elasticsearch DSL query and collects the full record of
  each match in the order of the required `sort`, until it has the required `max_records` records, spacing its
  requests to `requests_per_second` (5 by default). It returns a `SearchAndCollectResult` with the records, the errors
  by ID, the number of matches, the credits used and the error that stopped the run, if any, and a
  `SearchAndCollectResume` to carry on from where it stopped. A query with its own sort raises `ValueError`.
  `search_filter_and_collect` on company and employee data does the same with the filters of `search_filter`.
- `client.agentic_search.get_query_by_nl_query`: Agentic Search generates an Elasticsearch DSL query from a prompt,
  with the `fast` or the `advanced` mode, and a free search counts its matches. No record is collected. It returns an
  `NlQueryResult` with the data the query searches, the query, its sort, the count and the credits remaining, ready
  for that dataset's `search_and_collect`. `AgenticSearchMode` and `AgenticSearchEntity` are in
  `coresignal.types`.
- Bulk Collect on every dataset: `bulk_collect_ids` for up to 10,000 IDs, and `bulk_collect_es_dsl` for the records a
  query matches, with an optional `limit`. Both take an optional `webhook_url` and return the `request_id`.
  `client.data_requests` checks a request's files with `files`, waits for them with `wait_for_files` (every 10 seconds,
  for up to half an hour by default) and saves each one with `download`, to a path, which gets the whole file or none
  of it, even when two downloads go to the same path at once, or into an open binary file.
  The response types are `DataRequestCreated` and `DataRequestFiles` in `coresignal.types`.
- `coresignal.types.company_multi_source` with `TypedDict` types for the company records, previews and filters,
  every field optional, so new or missing fields never break a call, and the allowed `bundle` values as
  `MultiSourceCompanyBundle`. `coresignal.types` itself holds the semantic search types every dataset shares.
- `coresignal.types.employee_multi_source` with `TypedDict` types for the employee records, previews and filters,
  every field optional, and the allowed `bundle` values as `MultiSourceEmployeeBundle`.
- `coresignal.types.job_multi_source` with `TypedDict` types for the job records and previews, every field optional.
- `ApiResponse` with the response data exactly as the API sent it, all response headers, and typed fields for the
  credits remaining, total results, total pages, next page cursor and snapshot token. `credits_charged` gives the
  credits the request deducted, or `None` when the API did not send them.
