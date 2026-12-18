# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## 0.2.0 - 2026-12-18

### Added

- `correlation_id` on `ApiResponse` and on every `APIStatusError`: the ID of the request, from the
  `x-correlation-id` header, to include when you contact support about a call. It is `None` when the API did not
  send the header. The debug line of each attempt names that attempt's correlation ID too.
- `client.company_post` and `client.employee_post` for Posts: `collect`, `search_es_dsl`, `search_filter`, their
  `iter_` iterators and `collect_many`, with types for the posts and their filters. The searches return post IDs as
  strings, as the API sends them, and every function takes a post ID as a string or an integer. A Posts filter does
  not take `None`. Every field of the filter types carries the API's description of that filter.
- `iter_bulk_collect_ids` and `iter_bulk_collect_es_dsl` on every dataset do a Bulk Collect in one call: they start the
  request, wait for its files, download each file to a temporary file and give the records one by one. Each ID is
  collected once, and more than 10,000 IDs are sent as several requests of up to 10,000, one after another, each charged
  when it starts. When nothing matched, they raise the new `NoRecordsError`, a `NotFoundError`; any other 404, such as
  a file that is not found, stays a plain `NotFoundError`.
- Each attempt at a request writes one line to the `coresignal` logger at the `DEBUG` level: the method, the path
  without its query string, the status or the failure, how long it took, the attempt number and the wait before the
  next attempt. The SDK adds no handler, a line never holds the API key or a body, and a line that cannot be written
  never stops a request.
- `is_deleted` in `MultiSourceCompanyFilters` and `MultiSourceEmployeeFilters`: 1 finds only deleted records, 0 only
  records that are not deleted. `MultiSourceCompanyResponseModel` types the `processed_at` field.
- `ExperienceItem` in the multi-source employee types has the `city`, `state`, `country`, `latitude`, `longitude`,
  `company_shorthand_name`, `created_at` and `updated_at` fields, and `EducationItem` has
  `institution_shorthand_name`, `created_at` and `updated_at`.
- `APIStatusError.hint` says what to do next for a 401, 402, 403 or 429, such as checking the API key or getting more
  credits, and `str(error)` prints it after the API's message. It is `None` for any other status.
- `http_client` on `Coresignal` takes an `httpx.Client` that sends the requests, for example through a proxy. The
  client still sends its own URL, API key, identifying headers and timeout, and never follows a redirect. The
  defaults set on the `httpx.Client`, such as its headers, are sent too. `close` leaves that `httpx.Client` open.
- `on_progress` on `wait_for_files`, `iter_bulk_collect_ids` and `iter_bulk_collect_es_dsl` is called with a
  `WaitProgress` after each check that finds a request's files not ready yet: the request's ID, the checks so far and
  the seconds waited. An error it raises ends the wait.
- `search_and_collect` and `search_filter_and_collect` on `client.company_post` and `client.employee_post` keep the
  post IDs as strings: they return a `PostSearchAndCollectResult`, whose `resume` is a
  `PostSearchAndCollectResume`.
- `max_credits` on `collect_many`, `search_and_collect` and `search_filter_and_collect` of every dataset: the run
  adds up the `x-credits-charged` header of its collects and stops before a collect that would take them over the
  limit, judged by the charge of the last collect. The first collect is always sent. The run returns the new
  `CreditLimitError` as `stopped_by`, with the IDs it did not collect in `resume` or `not_collected`.
- `CollectManyResult.stopped_by`: the error that stopped a `collect_many` run, or `None`.
- Recipes in `examples/`: list building, CSV enrichment and bulk export, each a complete program that reads the API key
  from `CORESIGNAL_API_KEY`. The README links them.

### Changed

- `str(error)` of an `APIStatusError` for a 401, 402, 403 or 429 ends with its hint, such as
  `401 Invalid API key. Hint: Check that the API key passed to the client, or in CORESIGNAL_API_KEY, is valid.` A
  full stop goes between the server's message and the hint when the message has none. `message` is unchanged.
- `CompanyMultiSource`, `EmployeeMultiSource` and `JobMultiSource` take the client's `data_requests` group as a second
  argument, which their `iter_bulk_collect` functions use. The client creates them, so code that uses `Coresignal` needs
  no change.
- Every function that takes an Elasticsearch DSL query raises `ValueError` before any request for a query with a
  top-level `query` key. That is a whole request body, which the API does not accept: pass the query inside it, such
  as `query["query"]`.
- The search functions, their iterators and `search_and_collect` raise `ValueError` before any request for a query
  longer than 15,000 bytes as compact UTF-8 JSON, the API's limit of 15,000 characters as the SDK counts it. When most
  of the query is a `terms` list on `id`, the message points to `collect_many` and `bulk_collect_ids`.
  `bulk_collect_es_dsl` does not check the length.
- Before a retry, the client waits a random time between half and all of its backoff delay, which still starts at
  0.5 seconds and doubles up to 60, so clients that fail together do not retry together. A wait the API asks for
  with `Retry-After` stays exact.

### Fixed

- An ID written with digits other than 0 to 9, such as "٤٢", is refused before any request, as the TypeScript and Go
  SDKs do. Job IDs and Bulk Collect IDs read such digits as a number before.
- When a download to a path failed and its `.part` file could not be closed or removed, `download` raised that
  `OSError` instead of the download's own error, such as a `TransportError` for a lost connection. It now raises the
  download's error. A `.part` file that cannot be removed stays next to the path.
- A `search_and_collect` or `search_filter_and_collect` resume whose `pending` lists the same ID twice collects it
  once. For Posts, the same post ID written in two forms, such as with leading zeros or as an integer, counts as one.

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
