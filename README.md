# Coresignal Python SDK

[![PyPI](https://img.shields.io/pypi/v/coresignal)](https://pypi.org/project/coresignal/)
[![Python versions](https://img.shields.io/pypi/pyversions/coresignal)](https://pypi.org/project/coresignal/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/Coresignal-com/coresignal-sdk-python/blob/main/LICENSE)

[![20% off Coresignal's B2B Data and Agentic Search APIs with promo code SDK20](https://cdn.prod.website-files.com/65cdf74a7bd27bfabec90175/6b111a5d554109b643a04de7_Python%20SDK_GitHub%20banner_F2%20midnight%20navy%20%282%29.png)](https://dashboard.coresignal.com/sign-up?utm_source=sdk_readme&utm_medium=referral&utm_campaign=sdk_launch_python&utm_content=promo_banner)

The official Python SDK for the
[Coresignal API](https://docs.coresignal.com/?utm_source=sdk_readme&utm_medium=referral&utm_campaign=sdk_launch_python&utm_content=docs).
Access multi-source company, employee, and jobs data, company and employee posts, plus Agentic Search, without
writing the plumbing yourself.

- One simple function for every API request
- Responses in JSON
- Automatic retries and clear error messages
- Big searches and bulk record collection handled for you

## Table of contents

- [Installation](#installation)
- [Authentication](#authentication)
- [Quick start](#quick-start)
- [Recipes](#recipes)
- [Datasets](#datasets)
- [Responses](#responses)
- [Paging](#paging)
- [Searching and collecting](#searching-and-collecting)
- [Agentic Search](#agentic-search)
- [Collecting many records](#collecting-many-records)
- [Credit limit](#credit-limit)
- [Bulk Collect](#bulk-collect)
- [Errors and retries](#errors-and-retries)
- [Debug log](#debug-log)
- [Versioning](#versioning)
- [Support](#support)
- [About Coresignal](#about-coresignal)
- [License](#license)

## Installation

```bash
pip install coresignal
```

The SDK needs Python 3.11 or newer.

## Authentication

You need a Coresignal API key.
[Sign up](https://dashboard.coresignal.com/sign-up?utm_source=sdk_readme&utm_medium=referral&utm_campaign=sdk_launch_python&utm_content=auth_signup)
for free to get one, or find it in
[your dashboard](https://dashboard.coresignal.com/?utm_source=sdk_readme&utm_medium=referral&utm_campaign=sdk_launch_python&utm_content=auth_dashboard).

Pass your Coresignal API key as `api_key`, or set the `CORESIGNAL_API_KEY` environment variable:

```python
from coresignal import Coresignal

client = Coresignal(api_key="your-api-key")
client = Coresignal()  # reads CORESIGNAL_API_KEY
```

Create one client and reuse it: it keeps a pool of open connections. Close it with `client.close()`, or use it as a
context manager:

```python
with Coresignal() as client:
    ...
```

## Quick start

```python
from coresignal import Coresignal

with Coresignal() as client:
    company = client.company_multi_source.collect("example-inc", fields=["id", "company_name", "website"])
    print(company.data["company_name"])
    print(company.credits_remaining)
```

## Recipes

Complete programs for common tasks, in [`examples/`][examples]:

- [List building][list-building]: search companies by filters, collect each match and write the list to a CSV file.
- [CSV enrichment][csv-enrichment]: read a CSV file of company websites, add each company's data and write a new CSV
  file.
- [Bulk export][bulk-export]: run a Bulk Collect with an Elasticsearch DSL query and save every record as a JSON line.

Each one reads the API key from `CORESIGNAL_API_KEY`. Run it with `--help` to see its arguments.

The searches are free. List building and CSV enrichment collect the Core Company Data bundle, 10 credits a company.
CSV enrichment makes one request for each row with a website, and a website that matches no company costs nothing.
Bulk export collects full records, 20 credits a company, and at most 100 companies unless `--limit` says otherwise.
See [Pricing][pricing]. CSV enrichment looks each website up once, and list building with `--resume-file` carries on
where the last run stopped instead of paying again for the companies already written.

[examples]: https://github.com/Coresignal-com/coresignal-sdk-python/tree/main/examples
[list-building]: https://github.com/Coresignal-com/coresignal-sdk-python/blob/main/examples/list_building.py
[csv-enrichment]: https://github.com/Coresignal-com/coresignal-sdk-python/blob/main/examples/csv_enrichment.py
[bulk-export]: https://github.com/Coresignal-com/coresignal-sdk-python/blob/main/examples/bulk_export.py
[pricing]: https://docs.coresignal.com/pricing

## Datasets

Each dataset has its own group on the client, with one function per endpoint. Parameters are named as in the API,
and a parameter you leave out is not sent, so the API's default applies. Every function also takes `timeout` and
`max_retries` for that one request.

Each endpoint function returns an `ApiResponse`: `.data` is the response body, and its other attributes hold what
came with it, such as `total_results` or `credits_remaining` (see [Responses](#responses)). The helpers that send
several requests, such as `iter_search_es_dsl`, `collect_many` and `search_and_collect`, return their own results.

An Elasticsearch DSL query is the query itself, such as `{"match": {"company_name": "Example"}}`, not the whole
request body: a query with a top-level `query` key raises `ValueError` before any request.

The API limits a query to 15,000 characters. The search functions, their iterators and `search_and_collect` count the
query as compact JSON in UTF-8 bytes, so a character outside ASCII counts as two to four, and raise `ValueError` before
any request for a longer one; `bulk_collect_es_dsl` does not check the length. To get records by ID, use `collect_many`,
or `bulk_collect_ids` for a long list, not a `terms` query on `id`.

### Multi-source Company Data

```python
from coresignal.types.company_multi_source import MultiSourceCompanyFilters

companies = client.company_multi_source

# Collect one record
company = companies.collect(12345).data                       # by ID
company = companies.collect("example-inc").data               # by shorthand name or profile URL
company = companies.collect(12345, fields=["id", "company_name", "website"]).data
company = companies.collect(12345, bundle=["core_company_data", "financial_information"]).data
company = companies.enrich(website="example.com").data
company = companies.enrich(social_url="https://social.example.com/example-inc").data

# Search with an Elasticsearch DSL query
query = {"match": {"company_name": "Example"}}
ids = companies.search_es_dsl(query).data                     # the IDs of the matches, a page at a time
ids = companies.search_es_dsl(query, items_per_page=100, sort=["id"]).data
previews = companies.search_es_dsl_preview(query).data        # a short preview of each match

# Search with filters, as keyword arguments or as a dict
ids = companies.search_filter(hq_country_iso2="US", industry="Software Development").data
filters: MultiSourceCompanyFilters = {"hq_country_iso2": "US", "industry": "Software Development"}
ids = companies.search_filter(**filters).data
previews = companies.search_filter_preview(**filters).data
ids = companies.search_filter(hq_country_iso2="US", industry=None).data  # US companies without an industry

# Semantic search: synonyms are added to a match_phrase on the fields the docs list
semantic_query = {"match_phrase": {"active_job_postings.job_posting_title": "data engineer"}}
found = companies.semantic_search_es_dsl(semantic_query, threshold=0.8).data
found["results"]                                              # the IDs of the matches
found["metadata"]["synonyms_injected"]                        # the synonyms that were added

# Every search, page after page (see Paging)
for company_id in companies.iter_search_es_dsl(query):
    ...
for company_id in companies.iter_search_filter(**filters):
    ...
for company_id in companies.iter_semantic_search_es_dsl(semantic_query):
    ...
for preview in companies.iter_search_es_dsl_preview(query, max_pages=2):
    ...
for preview in companies.iter_search_filter_preview(max_pages=2, **filters):
    ...

# Search and collect the full records in one call (see Searching and collecting)
result = companies.search_and_collect(query, sort="_score", max_records=10)
result = companies.search_filter_and_collect(sort="last_updated", max_records=10, **filters)

# Collect many records (see Collecting many records)
collected = companies.collect_many([12345, 12346, 12347])

# Bulk Collect: the API prepares the records as files (see Bulk Collect)
request_id = companies.bulk_collect_ids([12345, 12346, 12347]).data["request_id"]
request_id = companies.bulk_collect_es_dsl(query, limit=1000).data["request_id"]

# Bulk Collect in one call: the records, one by one (see Bulk Collect)
for company in companies.iter_bulk_collect_ids([12345, 12346, 12347]):
    ...
for company in companies.iter_bulk_collect_es_dsl(query, limit=1000):
    ...
```

### Multi-source Employee Data

```python
from coresignal.types.employee_multi_source import MultiSourceEmployeeFilters

employees = client.employee_multi_source

# Collect one record
employee = employees.collect(67890).data                      # by ID
employee = employees.collect("jane-doe").data                 # by shorthand name or profile URL
employee = employees.collect(67890, fields=["id", "full_name", "headline"]).data
employee = employees.collect(67890, bundle=["core_employee_data", "career_intelligence"]).data
employee = employees.enrich(social_url="https://www.example.com/in/jane-doe").data

# Search with an Elasticsearch DSL query
query = {"match_phrase": {"headline": "data engineer"}}
ids = employees.search_es_dsl(query).data
previews = employees.search_es_dsl_preview(query).data

# Search with filters, as keyword arguments or as a dict
ids = employees.search_filter(location_country="Lithuania", active_experience_title="Data Engineer").data
filters: MultiSourceEmployeeFilters = {"location_country": "Lithuania", "active_experience_title": "Data Engineer"}
ids = employees.search_filter(**filters).data
previews = employees.search_filter_preview(**filters).data

# Semantic search
semantic_query = {"match_phrase": {"active_experience_title": "data engineer"}}
found = employees.semantic_search_es_dsl(semantic_query).data

# Every search, page after page
for employee_id in employees.iter_search_es_dsl(query):
    ...
for employee_id in employees.iter_search_filter(**filters):
    ...
for employee_id in employees.iter_semantic_search_es_dsl(semantic_query):
    ...
for preview in employees.iter_search_es_dsl_preview(query, max_pages=2):
    ...
for preview in employees.iter_search_filter_preview(max_pages=2, **filters):
    ...

# Search and collect the full records in one call
result = employees.search_and_collect(query, sort="_score", max_records=10)
result = employees.search_filter_and_collect(sort="last_updated", max_records=10, **filters)

# Collect many records
collected = employees.collect_many([67890, 67891, "jane-doe"])

# Bulk Collect
request_id = employees.bulk_collect_ids([67890, 67891]).data["request_id"]
request_id = employees.bulk_collect_es_dsl(query, limit=1000).data["request_id"]

# Bulk Collect in one call
for employee in employees.iter_bulk_collect_ids([67890, 67891]):
    ...
for employee in employees.iter_bulk_collect_es_dsl(query, limit=1000):
    ...
```

### Multi-source Jobs Data

```python
jobs = client.job_multi_source

# Collect one record
job = jobs.collect(424242).data                               # by ID, also as a string of digits
job = jobs.collect(424242, fields=["id", "title", "company_name"]).data

# Search with an Elasticsearch DSL query
query = {"match_phrase": {"title": "product manager"}}
ids = jobs.search_es_dsl(query).data
previews = jobs.search_es_dsl_preview(query).data

# Semantic search
found = jobs.semantic_search_es_dsl(query).data

# Every search, page after page
for job_id in jobs.iter_search_es_dsl(query):
    ...
for job_id in jobs.iter_semantic_search_es_dsl(query):
    ...
for preview in jobs.iter_search_es_dsl_preview(query, max_pages=2):
    ...

# Search and collect the full records in one call
result = jobs.search_and_collect(query, sort="_score", max_records=10)

# Collect many records
collected = jobs.collect_many([424242, 424243])

# Bulk Collect
request_id = jobs.bulk_collect_ids([424242, 424243]).data["request_id"]
request_id = jobs.bulk_collect_es_dsl(query, limit=1000).data["request_id"]

# Bulk Collect in one call
for job in jobs.iter_bulk_collect_ids([424242, 424243]):
    ...
for job in jobs.iter_bulk_collect_es_dsl(query, limit=1000):
    ...
```

### Company Posts

Post IDs are long numbers. The searches return them as strings, and every Posts function takes them as strings or
integers. Collecting a post costs 1 credit; the searches are free. Posts have no preview and no Bulk Collect. The
Posts filters do not take `None`: `search_filter` and `iter_search_filter` raise `ValueError` for one before any
request, so leave a filter out to search without it. `search_and_collect` and `search_filter_and_collect` work as on
the multi-source datasets (see [Searching and collecting](#searching-and-collecting)) and keep the post IDs as strings,
in a `PostSearchAndCollectResult` whose `resume` is a `PostSearchAndCollectResume`.

```python
company_posts = client.company_post

# Collect one post
post = company_posts.collect("7535541960690840123").data      # by ID, as the searches return it
post = company_posts.collect("7535541960690840123", fields=["id", "article_body", "date_published"]).data

# Search with an Elasticsearch DSL query
query = {"match": {"article_body": "hiring"}}
post_ids = company_posts.search_es_dsl(query, sort=["id"]).data

# Search with filters, as keyword arguments
post_ids = company_posts.search_filter(article_body="hiring", date_published_gte="2026-01-01").data

# Every search, page after page
for post_id in company_posts.iter_search_es_dsl(query):
    ...
for post_id in company_posts.iter_search_filter(article_body="hiring", sort="id"):
    ...

# Collect many posts
collected = company_posts.collect_many(post_ids)

# Search and collect in one call
run = company_posts.search_and_collect(query, sort="id", max_records=100)
run.records  # each post under its ID, as a string
run = company_posts.search_filter_and_collect(sort="last_updated", max_records=100, article_body="hiring")
```

### Employee Posts

The same functions as Company Posts, with the employee posts filters.

```python
employee_posts = client.employee_post

# Collect one post
post = employee_posts.collect("7535547851901280123").data
post = employee_posts.collect("7535547851901280123", fields=["id", "author_name", "article_body"]).data

# Search with an Elasticsearch DSL query
query = {"match": {"article_body": "product launch"}}
post_ids = employee_posts.search_es_dsl(query).data

# Search with filters, as keyword arguments
post_ids = employee_posts.search_filter(comments_body="congratulations", date_published_gte="2026-01-01").data

# Every search, page after page
for post_id in employee_posts.iter_search_es_dsl(query):
    ...
for post_id in employee_posts.iter_search_filter(comments_body="congratulations"):
    ...

# Collect many posts
collected = employee_posts.collect_many(post_ids)

# Search and collect in one call
run = employee_posts.search_and_collect(query, sort="id", max_records=100)
run = employee_posts.search_filter_and_collect(sort="last_updated", max_records=100, comments_body="congratulations")
```

## Responses

A function that sends one request and returns its data, such as `collect` or `search_es_dsl`, returns an
`ApiResponse`:

| Attribute | What it holds |
| --- | --- |
| `data` | The response body, exactly as the API sent it. |
| `credits_remaining` | Remaining credit balance after this request. |
| `credits_charged` | Credits this request deducted, or `None` when the API did not send them. |
| `total_results`, `total_pages` | Total number of matching results and pages. |
| `next_page_after` | The cursor for the next page of a search, or `None` on the last page. |
| `snapshot_token` | The token that keeps preview pages on one snapshot of the results. |
| `correlation_id` | The ID of this request, to give support, or `None` when the API did not send one. |
| `headers`, `status_code`, `attempts` | All headers, the status code, and how many times the request was sent. |

`data` holds plain dicts and lists. The `TypedDict` types in `coresignal.types` give editors and type checkers the
field names. Every field is optional. Fields named after the professional network are left out of the types, but
`data` still holds them. Read them with `.get()`, which type checkers see as `object`, or cast `data` to
`dict[str, Any]` first.

## Paging

A search returns up to 1,000 IDs per page. Each search function has an `iter_` version that follows the API's
`next_page_after` cursor for you:

```python
query = {"match": {"industry": "Software Development"}}

for company_id in client.company_multi_source.iter_search_es_dsl(query):
    ...  # one ID at a time; each page is requested when the loop needs it
```

Use `pages()` to work one page at a time, with each page's headers:

```python
for page in client.company_multi_source.iter_search_es_dsl(query).pages():
    print(len(page.data), page.total_results, page.credits_remaining)
```

Preview iterators page through one snapshot of the results, up to page 50. Each preview page is charged
([Credits](https://docs.coresignal.com/api-introduction/credits)), and without `max_pages` a preview iterator requests
up to 50 pages. `max_pages` limits how many pages are requested:

```python
for preview in client.company_multi_source.iter_search_es_dsl_preview(query, max_pages=2):
    print(preview["company_name"])
```

## Searching and collecting

`search_and_collect` searches with an Elasticsearch DSL query and collects the full record of each match, in the order
of `sort`, until it has `max_records` records:

```python
query = {"match": {"company_name": "Example"}}

# The 10 best matches
result = client.company_multi_source.search_and_collect(query, sort="_score", max_records=10)

for company_id, company in result.records.items():
    print(company_id, company["company_name"])

result.total_results  # how many companies the query matched
result.credits_used  # the credits this call used
```

- `sort` and `max_records` are required. `sort` is one field name, sent as given, such as `"_score"` for the best
  matches first or `"id"`. A query with its own `sort` raises `ValueError`.
- Each record uses one `collect` request, charged like any other. A record that cannot be collected, such as one
  removed since the search, is listed in `result.errors`, and the next match is taken instead.
- Requests are spaced to `requests_per_second`, 5 by default. Set it to your plan's rate limit.
- A `PaymentRequiredError`, `AuthenticationError`, `RateLimitError`, `TransportError`, `RequestValidationError`, a
  third `ServerError` in a row or an error from a search request stops the run. It returns the records collected so
  far, with the error in `result.stopped_by`, and the records that failed last are tried first when it is resumed. A
  record whose request may have reached the API before the connection failed is listed in `result.errors` instead,
  so a resume does not send it again.
- A `RequestValidationError` before any record was collected, such as for a misspelled field in `fields`, is raised.
- `result.resume` carries on where the run stopped, after an error or to collect the next `max_records` records. Pass
  it with the same query and sort. It is `None` when every match was tried:

```python
companies = client.company_multi_source
collected = {}

result = companies.search_and_collect(query, sort="id", max_records=500)
collected.update(result.records)
while result.stopped_by is None and result.resume is not None:  # the next 500
    result = companies.search_and_collect(query, sort="id", max_records=500, resume=result.resume)
    collected.update(result.records)
```

For company and employee data, `search_filter_and_collect` does the same with the filters of `search_filter` instead
of a query. Supported `sort` values are `"id"` and `"last_updated"`:

```python
result = client.company_multi_source.search_filter_and_collect(
    sort="last_updated", max_records=100, hq_country_iso2="US", industry="Software Development"
)
```

## Agentic Search

`client.agentic_search.get_query_by_nl_query` turns a plain-English prompt into an Elasticsearch DSL query and counts
the records it matches, before collecting any. Check the count, then collect as many records as you need:

```python
found = client.agentic_search.get_query_by_nl_query(
    "Software companies in Germany with more than 200 employees", entity="company"
)
print(found.total_results)  # how many companies the query matches

result = client.company_multi_source.search_and_collect(found.query, sort=found.sort, max_records=100)
```

- `mode` is `"fast"`, optimized for speed and the default, or `"advanced"`, for more complex prompts and slower. Both
  take the same arguments and return the same result.
- `entity` is `"employee"`, `"company"` or `"job"`, or `"auto"` to detect it from the prompt. Without it, employee
  data is searched. `threshold`, from 0 to 1, is the minimum similarity for a synonym to be added to the search.
- Generating the query is charged ([Pricing](https://docs.coresignal.com/pricing)). The search that counts its
  matches is not. If that search fails, the query is still returned, with the error in `found.search_error` and
  `found.total_results` set to `None`.
- `found.query` has no sort. The field the query sorts by is in `found.sort`, or `"_score"` when it names none.
- `max_records=100` collects the first 100 matches in the order of `found.sort`. They are the top 100 by a field only
  when the prompt asks for that order, such as "the 100 largest software companies in Germany by employee count".
  Otherwise the sort is `"_score"`, which ranks records by how well they match the query, not by size, date or any
  other field.
- Every sort field except `id` sorts in descending order, and `id` in ascending order. A prompt that asks for the
  smallest, fewest or oldest records still gets the largest, most or newest first, or the `"_score"` order.

`found.entity` names the data the query searches. With `entity="auto"`, collect from the dataset it names. When the
account runs out of credits, top up and carry on with `resume`: running the query again would pay again for the
records already collected.

```python
from coresignal import CompanyMultiSource, EmployeeMultiSource, JobMultiSource, PaymentRequiredError

found = client.agentic_search.get_query_by_nl_query("Data engineers in Berlin", entity="auto")
datasets: dict[str, CompanyMultiSource | EmployeeMultiSource | JobMultiSource] = {
    "company": client.company_multi_source,
    "employee": client.employee_multi_source,
    "job": client.job_multi_source,
}
dataset = datasets[found.entity]

result = dataset.search_and_collect(found.query, sort=found.sort, max_records=500)
if isinstance(result.stopped_by, PaymentRequiredError):
    ...  # top up the account, then collect the rest
    rest = dataset.search_and_collect(
        found.query, sort=found.sort, max_records=500 - len(result.records), resume=result.resume
    )
```

## Collecting many records

`collect_many` collects a list of records in the order given. Each ID is one `collect` request, charged like any
other:

```python
result = client.company_multi_source.collect_many([12345, 12346, 12347], fields=["id", "company_name"])

result.records  # {12345: {...}, 12347: {...}}
result.errors  # {12346: NotFoundError(...)}
result.not_collected  # the IDs not tried after the run stopped
result.stopped_by  # the error that stopped the run, or None
```

- Each record is collected once, even when its ID is given twice or in two forms, such as `1` and `"1"`.
- Pass the IDs themselves. A semantic search page's `data` holds them in `results`, so pass `page.data["results"]`. A
  mapping or a single string raises `TypeError`.
- An ID that fails does not stop the others. A `PaymentRequiredError`, `AuthenticationError` or `RateLimitError` does,
  and so does a third `ServerError` in a row: later IDs would fail the same way, so they are listed in `not_collected`.
  The error that stopped the run is in `result.stopped_by` too.
- The results come back when the run ends. Collect long lists in batches, for example, one search page at a time,
  and keep each batch's records before the next page:

```python
from itertools import islice

collected = {}
for page in islice(client.company_multi_source.iter_search_es_dsl(query).pages(), 3):  # the first 3 pages
    result = client.company_multi_source.collect_many(page.data)
    collected.update(result.records)
```

## Credit limit

`collect_many`, `search_and_collect` and `search_filter_and_collect` take `max_credits`, the most credits the run may
be charged:

```python
from coresignal import CreditLimitError

query = {"match": {"company_name": "Example"}}
result = client.company_multi_source.search_and_collect(query, sort="_score", max_records=1000, max_credits=500)

if isinstance(result.stopped_by, CreditLimitError):
    print(result.stopped_by.credits_charged)  # the credits the run was charged
```

- The run adds up the `x-credits-charged` header of its collects. Before each request, it checks whether the credits
  charged so far plus the charge of the last collect would go over `max_credits`, and stops without sending it if so.
- The first collect is always sent, since its charge is not known before. With a `max_credits` lower than the charge
  of one record, the run stops after the first record.
- A stopped run returns a `CreditLimitError` in `result.stopped_by`. `search_and_collect` keeps the IDs it did not
  collect in `result.resume`, and `collect_many` lists them in `result.not_collected`.
- A collect that fails without a response, such as after a read timeout, may still have been charged but is not
  counted. `search_and_collect` stops there; `collect_many` goes on with the next ID.
- Each run counts only its own charges: a resumed run starts again from 0.
- Without `max_credits`, the run has no limit. A `max_credits` lower than 1 raises `ValueError`.

## Bulk Collect

Bulk Collect gets many records in one request: up to 10,000 records by ID, or the records an Elasticsearch DSL query
matches. The API prepares them as files. `iter_bulk_collect_ids` and `iter_bulk_collect_es_dsl` do every step in one
call and give the records one by one, each with the same fields as `collect` returns:

```python
import json

with open("companies.jsonl", "w", encoding="utf-8") as file:
    for company in client.company_multi_source.iter_bulk_collect_es_dsl(query, limit=1000):
        file.write(json.dumps(company) + "\n")
```

- They start the request, wait for its files, download each file to a temporary file, deleted after, and read the
  records out of it, so a large export is never in memory at once.
- `iter_bulk_collect_ids` collects each ID once. More than 10,000 IDs are sent as several requests of up to 10,000, one
  after another: the next starts only once the loop has gone through the records of the one before, so leaving the
  loop early starts no more requests. Each request is charged when it starts.
- A request that fails, such as one the account does not have enough credits for, raises after the records of the
  requests before it; with several requests, one that matched no records is skipped. When no request matched any
  records, they raise `NoRecordsError`, a `NotFoundError`, so you can tell an empty result from a failure: any other
  404, such as a file that is not found, is a plain `NotFoundError`. Any other error after a request has started, such
  as a lost connection while downloading a file, carries a note with the request's ID, so `client.data_requests` can
  still wait for it and download its files. `NoRecordsError` has no such note, since there are no files to download.

```python
from coresignal import NoRecordsError

try:
    companies = list(client.company_multi_source.iter_bulk_collect_es_dsl(query, limit=100))
except NoRecordsError:
    companies = []
```

Pass `on_progress` to see how a wait is going. It is called with a `WaitProgress` after each check that finds a
request's files not ready yet: the request's `request_id`, the number of checks so far as `polls`, and the seconds
waited as `waited`. An error it raises ends the wait and is raised. `wait_for_files` takes it too:

```python
from coresignal import WaitProgress


def show(progress: WaitProgress) -> None:
    print(f"Request {progress.request_id}: not ready after {progress.waited:.0f} seconds")


companies = list(client.company_multi_source.iter_bulk_collect_ids([12345, 12346], on_progress=show))
```

To keep the files as the API sends them, run the steps yourself: start a request on a dataset, wait for its files,
then save them:

```python
from pathlib import Path

started = client.company_multi_source.bulk_collect_es_dsl(query, limit=1000)
request_id = started.data["request_id"]

for file_name in client.data_requests.wait_for_files(request_id):
    client.data_requests.download(request_id, file_name, Path(file_name).name)
```

- `bulk_collect_ids` takes up to 10,000 IDs, each given once. `bulk_collect_es_dsl` takes the same `query` as
  `search_es_dsl`. A request that matches more than 10,000 records fails, so set a `limit` for a broad query.
- Credits are deducted for the records a request matches, as the
  [Bulk Collect](https://docs.coresignal.com/api-introduction/requests/bulk-collect) page describes.
- Pass `webhook_url` to get notified when the data request is ready.
- A `bulk_collect_es_dsl` request identical to one still in progress, with the same query, `limit` and `webhook_url`,
  raises an `APIStatusError` with status 409. Any other repeat, a repeated `bulk_collect_ids` included, starts a new
  request that is charged again, so a request sent again after a `TransportError` may be charged twice.
- `wait_for_files` checks every 10 seconds and raises `TimeoutError` after half an hour. Change that with
  `poll_interval` and `max_wait`.
- `download` saves a file as the API sends it, gzip-compressed JSON, to a path or into a binary file you opened, such as
  an `io.BytesIO`. A path gets the file only once all of it has arrived. Each file can be downloaded for 30 days.

`files` checks once, without waiting. Its `data` lists the files in `data_request_files` once the data is ready, and
has no `data_request_files` before that:

```python
check = client.data_requests.files(request_id)
check.data.get("data_request_files")  # None until the data is ready
```

## Errors and retries

Every error from the API or the connection is a `CoresignalError`, and so is a missing or invalid API key when the
client is created. An invalid argument raises `ValueError`. IDs given to `collect_many` or `bulk_collect_ids` as a
single string, bytes, a mapping or a value that is not iterable, and a `download` destination of the wrong type, raise
`TypeError`. When the API answers with an error status, the error is an `APIStatusError`, with the API's own message
in `message`, and its `status_code`, `body` and `headers`:

| Error | Status |
| --- | --- |
| `RequestValidationError` | 400, 422 |
| `AuthenticationError` | 401, 403 |
| `PaymentRequiredError` | 402 |
| `NotFoundError` | 404 |
| `NoRecordsError`, a `NotFoundError` | 404 when `iter_bulk_collect_ids` or `iter_bulk_collect_es_dsl` matched nothing |
| `RateLimitError` | 429 |
| `ServerError` | 500 and above |
| `APIStatusError` | Any other error status |

A `TransportError` means no answer came back, for example because the connection failed.

A 401, 402, 403 or 429 error also has a `hint` that says what to do next, such as checking the API key or getting
more credits, and `str(error)` prints it after the API's message. Any other error has `hint` set to `None`.

An `APIStatusError` also has `correlation_id`, the ID of the request, or `None` when the response did not carry
one. Include it when you contact support about the call.

```python
from coresignal import NotFoundError, PaymentRequiredError

try:
    client.company_multi_source.collect(12345)
except NotFoundError:
    print("No such company")
except PaymentRequiredError as error:
    print(error.message)
```

A request is retried automatically only when it cannot have run: a 429 or 503 response, a refused connection, or a
connection timeout. Before each retry the client waits a random time between half and all of a delay that starts at 0.5
seconds and doubles each time, up to 60 seconds, so clients that fail together do not all retry at once. When the API
says how long to wait, the client waits exactly that long instead; when that is more than 60 seconds, the request is not
retried and the error is raised at once, with the wait in `retry_after`. Any other failure is raised at once, so your
code decides whether to send the request again.

By default a request is retried up to 2 times, each step of a request may take up to 60 seconds, and connecting may
take up to 10 seconds. Change the defaults on the client, or for one request:

```python
client = Coresignal(timeout=30, max_retries=5)
client.company_multi_source.collect(12345, timeout=120, max_retries=0)
```

## Your own HTTP client

Pass an `httpx.Client` as `http_client` to send the requests through it, for example through a proxy. The client still
sends its own URL, API key, identifying headers and timeout with every request, and never follows a redirect, so the
API key never goes to another host. The defaults set on your `httpx.Client`, such as its headers, query parameters,
cookies and auth, are sent too. Where both set the same header or query parameter, the Coresignal client's value is
sent. Closing the Coresignal client leaves your `httpx.Client` open:

```python
import httpx

with httpx.Client(proxy="http://proxy.example.com:8080") as http_client:
    client = Coresignal(http_client=http_client)
    client.company_multi_source.collect(12345)
```

## Debug log

The client writes one line for each attempt at a request to the `coresignal` logger, at the `DEBUG` level. The SDK adds
no handler, so nothing is shown until your app shows `DEBUG` lines from that logger:

```python
import logging

logging.basicConfig()
logging.getLogger("coresignal").setLevel(logging.DEBUG)

client.company_multi_source.collect(12345)
# DEBUG:coresignal:GET /cdapi/v2/company_multi_source/collect/12345: 429 in 0.084 s, attempt 1, retrying in 0.371847 s
# DEBUG:coresignal:GET /cdapi/v2/company_multi_source/collect/12345: 200 in 0.212 s, attempt 2
```

When the attempt's answer carries a correlation ID, the line names it after the attempt number, such as
`attempt 1, correlation ID 8f14e45fceea167a5a36dedd4bea2543`, so the ID of every attempt is in the log, not only the
last one's.

Each log record also carries the parts of its line as attributes, for a formatter or a structured log: `method`, `path`,
`attempt`, `status_code`, `duration` and `retry_in` in seconds, `error`, the text of a failure that got no response, and
`correlation_id`. A part that does not apply is `None`. The path is written without its query string, and a collect by
profile URL or shorthand name shows `<profile>` in its place, so a line never holds what you searched or collected by,
the API key, or a request or response body. A download's line is written once the whole file has arrived, or with the
failure that stopped the download; when the destination fails, for example on a full disk, the line has the response's
status and the destination's error reaches your code. When your log records already have an attribute with one of these
names, the line is written without its attributes, so logging never stops a request.

## Versioning

The SDK follows [Semantic Versioning](https://semver.org/):

- While the version is 0.x, a release that breaks the SDK's interface raises the minor version. From 1.0.0 on, it
  raises the major version.
- The interface is the client, its endpoint groups (`CompanyMultiSource`, `EmployeeMultiSource`, `JobMultiSource`,
  `CompanyPost`, `EmployeePost`, `DataRequests` and `AgenticSearch`), their functions and parameters, `ApiResponse`,
  `Paginator`, `CollectManyResult`, `SearchAndCollectResult`, `SearchAndCollectResume`, `NlQueryResult`, the types in
  `coresignal.types` and the error classes.
- What the SDK generates from the API's specification follows the API: the fields in responses, the filter keyword
  arguments, the `bundle` values and the type names in `coresignal.types.company_multi_source`,
  `coresignal.types.employee_multi_source`, `coresignal.types.job_multi_source`, `coresignal.types.company_post` and
  `coresignal.types.employee_post`. When the API adds, removes or renames one of these, the SDK changes with it without
  a major release.
- A function or parameter is removed only after it has emitted a `DeprecationWarning` that names its replacement for
  at least one minor release.
- A Python version is dropped only in a minor release, after its end of life.

Every release is listed in the
[changelog](https://github.com/Coresignal-com/coresignal-sdk-python/blob/main/CHANGELOG.md).

## Support

Do you have questions about setting the SDK up or about our pricing?
[Contact us](https://coresignal.com/contact-us/?utm_source=sdk_readme&utm_medium=referral&utm_campaign=sdk_launch_python&utm_content=contact_us).

## About Coresignal

[Coresignal](https://coresignal.com/?utm_source=sdk_readme&utm_medium=referral&utm_campaign=sdk_launch_python&utm_content=homepage)
is a public web data provider that offers multi-source data on companies, jobs, and employees for organizations
worldwide in investment, sales tech, HR tech, market research, and beyond.

## License

MIT. See [LICENSE](https://github.com/Coresignal-com/coresignal-sdk-python/blob/main/LICENSE).
