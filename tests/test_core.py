import collections
import pickle
import random
import sys
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest

from coresignal import (
    APIStatusError,
    AuthenticationError,
    CoresignalError,
    NoRecordsError,
    NotFoundError,
    PaymentRequiredError,
    RateLimitError,
    RequestValidationError,
    ServerError,
    TransportError,
    __version__,
    _core,
)
from coresignal._core import (
    ERRORS_BY_STATUS,
    backoff_delay,
    build_error,
    build_response,
    checked_api_key,
    checked_max_retries,
    cursor_header,
    es_dsl_body,
    file_name_segment,
    int_header,
    is_retryable_transport_error,
    json_object,
    parse_body,
    path_segment,
    positive_whole_number,
    query_params,
    request_headers,
    request_id_segment,
    retry_after_seconds,
    retry_delay,
    server_message,
    text_or_none,
    timeout_config,
    user_agent,
)

NOW = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)
DATA_REQUEST = "/cdapi/v2/data_requests/433869ec-0a98-4dcd-9b13-db4df58260f5"


class TestSettings:
    @pytest.mark.parametrize(
        ("seconds", "connect", "rest"),
        [(60.0, 10.0, 60.0), (90.0, 10.0, 90.0), (10.0, 10.0, 10.0), (5.0, 5.0, 5.0)],
    )
    def test_timeout_config_caps_only_the_connection(self, seconds: float, connect: float, rest: float) -> None:
        timeout = timeout_config(seconds)

        assert timeout.as_dict() == {"connect": connect, "read": rest, "write": rest, "pool": rest}

    @pytest.mark.parametrize("seconds", [0, -1.0])
    def test_timeout_config_rejects_non_positive_values(self, seconds: float) -> None:
        with pytest.raises(ValueError, match="timeout"):
            timeout_config(seconds)

    @pytest.mark.parametrize("max_retries", [0, 2, 10])
    def test_checked_max_retries_accepts_zero_and_more(self, max_retries: int) -> None:
        assert checked_max_retries(max_retries) == max_retries

    def test_checked_max_retries_rejects_negative_values(self) -> None:
        with pytest.raises(ValueError, match="max_retries"):
            checked_max_retries(-1)


class TestApiKey:
    @pytest.mark.parametrize(
        ("api_key", "expected"),
        [
            ("test-key", "test-key"),
            ("test-key\n", "test-key"),
            ("  test-key\r\n", "test-key"),
            ("a.b-c_d=", "a.b-c_d="),
        ],
    )
    def test_checked_api_key_strips_surrounding_whitespace(self, api_key: str, expected: str) -> None:
        assert checked_api_key(api_key) == expected

    @pytest.mark.parametrize("api_key", [None, "", "   ", "\n"])
    def test_checked_api_key_requires_a_key(self, api_key: str | None) -> None:
        with pytest.raises(CoresignalError, match="CORESIGNAL_API_KEY"):
            checked_api_key(api_key)

    @pytest.mark.parametrize("api_key", ["secret key", "secret\nkey", "secret\x00key", "secret\tkey", "s\u00e9cretkey"])
    def test_checked_api_key_rejects_what_a_header_cannot_carry_without_quoting_it(self, api_key: str) -> None:
        with pytest.raises(CoresignalError, match="characters an HTTP header cannot carry") as raised:
            checked_api_key(api_key)

        assert "secret" not in str(raised.value)
        assert "secret" not in repr(raised.value)


class TestRequestBuilding:
    def test_query_params_send_any_sequence_as_repeated_values(self) -> None:
        params = query_params(fields=collections.deque(["id", "company_name"]), bundle=range(0))

        assert params == {"fields": ["id", "company_name"], "bundle": []}

    def test_query_params_drop_none_and_keep_everything_else(self) -> None:
        params = query_params(
            fields=("id", "company_name"),
            bundle=["core_company_data"],
            website="example.com",
            page=2,
            snapshot=True,
            after=None,
        )

        assert params == {
            "fields": ["id", "company_name"],
            "bundle": ["core_company_data"],
            "website": ["example.com"],
            "page": 2,
            "snapshot": True,
        }

    def test_query_params_with_nothing_set_send_nothing(self) -> None:
        assert not query_params(fields=None, bundle=None)

    def test_json_object_drops_none_and_keeps_everything_else(self) -> None:
        values = {"es_dsl_query": {"query": {"match_all": {}}}, "limit": 0, "webhook_url": None}

        assert json_object(values) == {"es_dsl_query": {"query": {"match_all": {}}}, "limit": 0}

    @pytest.mark.parametrize(
        ("value", "expected"), [(None, None), ("", None), ("  ", None), (" example.com ", "example.com")]
    )
    def test_text_or_none_treats_a_blank_value_as_not_given(self, value: str | None, expected: str | None) -> None:
        assert text_or_none(value) == expected

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (12345, "12345"),
            (" example-inc ", "example-inc"),
            ("café inc", "caf%C3%A9%20inc"),
            ("a?b", "a%3Fb"),
            ("https://www.example.com/company/example-inc", "https%3A//www.example.com/company/example-inc"),
        ],
    )
    def test_path_segment_escapes_everything_but_slashes(self, value: int | str, expected: str) -> None:
        assert path_segment(value) == expected

    @pytest.mark.parametrize("value", ["..", "../enrich", "a/../b", "./x", "https://www.example.com/in/../enrich"])
    def test_path_segment_rejects_dot_segments(self, value: str) -> None:
        with pytest.raises(ValueError, match="path segment"):
            path_segment(value)

    def test_path_segment_keeps_dots_inside_a_name(self) -> None:
        assert path_segment("jane..doe.") == "jane..doe."

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("https://www.example.com/in/jane-doe#section", "https%3A//www.example.com/in/jane-doe"),
            ("https://www.example.com/in/jane-doe/#experience", "https%3A//www.example.com/in/jane-doe/"),
            (" jane-doe #a#b", "jane-doe"),
        ],
    )
    def test_path_segment_cuts_the_fragment(self, value: str, expected: str) -> None:
        assert path_segment(value) == expected

    @pytest.mark.parametrize("value", ["#section", " # x"])
    def test_path_segment_rejects_a_value_that_is_only_a_fragment(self, value: str) -> None:
        with pytest.raises(ValueError, match="fragment"):
            path_segment(value)

    @pytest.mark.parametrize(("value", "expected"), [(7, 7), (" 12 ", 12), ("0", None), (0, None), (True, None)])
    def test_positive_whole_number_takes_ints_and_digit_strings_only(
        self, value: int | str, expected: int | None
    ) -> None:
        assert positive_whole_number(value) == expected

    def test_request_id_segment_sends_the_uuid_in_its_usual_form(self) -> None:
        assert request_id_segment(" 433869EC-0A98-4DCD-9B13-DB4DF58260F5 ") == "433869ec-0a98-4dcd-9b13-db4df58260f5"

    @pytest.mark.parametrize("value", ["", " ", "..", "../files", "433869ec", "not-a-request-id"])
    def test_request_id_segment_rejects_anything_but_a_uuid(self, value: str) -> None:
        with pytest.raises(ValueError, match="request_id"):
            request_id_segment(value)

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("json/part-1234-example.json.gz", "json/part-1234-example.json.gz"),
            (" json/part 1#a.json.gz ", "json/part%201%23a.json.gz"),
        ],
    )
    def test_file_name_segment_keeps_folders_and_escapes_the_rest(self, value: str, expected: str) -> None:
        assert file_name_segment(value) == expected

    @pytest.mark.parametrize("value", ["", " ", "..", "json/../x", "./x", "/json/x", "json//x", "json/"])
    def test_file_name_segment_rejects_empty_and_dot_segments(self, value: str) -> None:
        with pytest.raises(ValueError, match="file_name"):
            file_name_segment(value)

    def test_es_dsl_body_sends_only_the_query_without_a_sort(self) -> None:
        assert es_dsl_body({"match_all": {}}, None) == {"query": {"match_all": {}}}

    def test_es_dsl_body_refuses_a_query_wrapped_in_a_query_key(self) -> None:
        with pytest.raises(ValueError, match='query\\["query"\\]'):
            es_dsl_body({"query": {"match_all": {}}}, None)

    @pytest.mark.parametrize(("sort", "expected"), [("id", ["id"]), (("_score", "id"), ["_score", "id"]), ([], [])])
    def test_es_dsl_body_sends_the_sort_as_a_list(
        self, sort: str | tuple[str, ...] | list[str], expected: list[str]
    ) -> None:
        assert es_dsl_body({"match_all": {}}, sort) == {"query": {"match_all": {}}, "sort": expected}

    def test_user_agent_names_the_sdk_and_python_versions(self) -> None:
        python = f"{sys.version_info.major}.{sys.version_info.minor}"

        assert user_agent() == f"coresignal-sdk-python/{__version__} python/{python}"

    def test_request_headers_identify_the_sdk_and_carry_the_key(self) -> None:
        headers = request_headers("test-key")

        assert headers == {
            "apikey": "test-key",
            "x-request-source": "sdk_python",
            "User-Agent": user_agent(),
            "Accept": "application/json",
        }


class TestErrorTable:
    def test_error_table_is_read_only(self) -> None:
        with pytest.raises(TypeError):
            ERRORS_BY_STATUS[418] = APIStatusError  # type: ignore[index]


class TestResponseParsing:
    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            (b"", None),
            (b'{"id": 1, "name": "Example Inc"}', {"id": 1, "name": "Example Inc"}),
            (b"[1, 2]", [1, 2]),
            (b"Service is unavailable", "Service is unavailable"),
            (b"caf\xe9", "caf�"),
        ],
    )
    def test_parse_body_returns_json_text_or_none(self, content: bytes, expected: object) -> None:
        assert parse_body(content) == expected

    @pytest.mark.parametrize(
        ("value", "expected"),
        [("42", 42), (" 7 ", 7), ("not a number", None), ("1.5", None)],
    )
    def test_int_header_parses_integers_only(self, value: str, expected: int | None) -> None:
        assert int_header({"x-total-results": value}, "x-total-results") == expected

    def test_int_header_is_none_when_missing(self) -> None:
        assert int_header({}, "x-total-results") is None

    def test_build_response_keeps_data_and_reads_header_facts(self) -> None:
        response = httpx.Response(
            200,
            json={"id": 1},
            headers={
                "X-Credits-Remaining": "990",
                "X-Credits-Charged": "10",
                "x-total-results": "1",
                "x-total-pages": "1",
                "x-next-page-after": "cursor-1",
                "x-snapshot-token": "snapshot-1",
                "X-Correlation-Id": "correlation-1",
            },
        )

        result = build_response(response, attempts=2)

        assert result.data == {"id": 1}
        assert result.status_code == 200
        assert result.attempts == 2
        assert result.credits_remaining == 990
        assert result.credits_charged == 10
        assert result.total_results == 1
        assert result.total_pages == 1
        assert result.next_page_after == "cursor-1"
        assert result.snapshot_token == "snapshot-1"  # noqa: S105
        assert result.correlation_id == "correlation-1"
        assert result.headers["x-credits-remaining"] == "990"

    @pytest.mark.parametrize(
        ("value", "expected"),
        [("cursor-1", "cursor-1"), (" cursor-1 ", "cursor-1"), ("None", None), ("", None), ("  ", None)],
    )
    def test_cursor_header_treats_none_and_empty_as_no_next_page(self, value: str, expected: str | None) -> None:
        assert cursor_header({"x-next-page-after": value}, "x-next-page-after") == expected

    def test_cursor_header_is_none_when_missing(self) -> None:
        assert cursor_header({}, "x-next-page-after") is None

    def test_build_response_ends_paging_on_the_last_page(self) -> None:
        response = httpx.Response(200, json=[1, 2], headers={"x-next-page-after": "None"})

        assert build_response(response, attempts=1).next_page_after is None

    def test_build_response_gives_none_for_missing_headers(self) -> None:
        result = build_response(httpx.Response(200, json=[]), attempts=1)

        assert result.data == []
        assert result.credits_remaining is None
        assert result.credits_charged is None
        assert result.total_results is None
        assert result.total_pages is None
        assert result.next_page_after is None
        assert result.snapshot_token is None
        assert result.correlation_id is None


class TestServerMessage:
    @pytest.mark.parametrize(
        ("body", "expected"),
        [
            ({"detail": "Insufficient credits"}, "Insufficient credits"),
            ({"message": "Not found"}, "Not found"),
            ({"Error": "Service is unavailable"}, "Service is unavailable"),
            ({"detail": "First", "message": "Second"}, "First"),
            (
                {"detail": [{"loc": ["query", "id"], "msg": "field required"}]},
                '[{"loc": ["query", "id"], "msg": "field required"}]',
            ),
            ({"detail": "", "message": "Fallback"}, "Fallback"),
            (
                {
                    "error": "Fields outside the selected bundles",
                    "fields_not_in_bundles": {"x": None},
                    "selected_bundles": [],
                },
                "Fields outside the selected bundles",
            ),
            ({"message": "First", "error": "Second"}, "First"),
            ({"Error": "First", "error": "Second"}, "First"),
            ("Plain text error", "Plain text error"),
        ],
    )
    def test_server_message_is_taken_unchanged_from_the_body(self, body: object, expected: str) -> None:
        assert server_message(body, "Reason", 400) == expected

    @pytest.mark.parametrize("body", [None, {}, {"other": "value"}, "   ", []])
    def test_server_message_falls_back_to_the_reason_phrase(self, body: object) -> None:
        assert server_message(body, "Payment Required", 402) == "Payment Required"

    def test_server_message_names_the_status_when_there_is_no_reason(self) -> None:
        assert server_message(None, "", 599) == "HTTP 599"


class TestRetryDecisions:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("2", 2.0),
            ("1.5", 1.5),
            (" 3 ", 3.0),
            ("-5", 0.0),
            (format_datetime(NOW + timedelta(seconds=10), usegmt=True), 10.0),
            (format_datetime(NOW - timedelta(seconds=10), usegmt=True), 0.0),
            ("Thu, 15 Jan 2026 12:00:10 -0000", 10.0),
            ("soon", None),
            ("inf", None),
            ("nan", None),
        ],
    )
    def test_retry_after_reads_seconds_or_a_date(self, value: str, expected: float | None) -> None:
        assert retry_after_seconds({"Retry-After": value}, NOW) == expected

    def test_retry_after_is_none_without_the_header(self) -> None:
        assert retry_after_seconds({}, NOW) is None

    @pytest.mark.parametrize(
        ("attempts", "expected"),
        [(1, 0.5), (2, 1.0), (3, 2.0), (4, 4.0), (5, 8.0), (6, 16.0), (7, 32.0)],
    )
    def test_backoff_starts_at_half_a_second_and_doubles(self, attempts: int, expected: float) -> None:
        assert backoff_delay(attempts) == expected

    @pytest.mark.parametrize("attempts", [8, 11, 12, 10_000])
    def test_backoff_never_exceeds_a_minute(self, attempts: int) -> None:
        assert backoff_delay(attempts) == 60.0

    @pytest.mark.parametrize(("attempts", "low", "high"), [(1, 0.25, 0.5), (2, 0.5, 1.0), (12, 30.0, 60.0)])
    def test_backoff_picks_between_half_and_all_of_the_delay(
        self, monkeypatch: pytest.MonkeyPatch, attempts: int, low: float, high: float
    ) -> None:
        ranges: list[tuple[float, float]] = []

        def lowest(first: float, last: float) -> float:
            ranges.append((first, last))
            return first

        monkeypatch.setattr(_core.JITTER, "uniform", lowest)

        assert backoff_delay(attempts) == low
        assert ranges == [(low, high)]

    def test_backoff_waits_are_random_within_the_range(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.undo()

        waits = {backoff_delay(2) for _ in range(200)}

        assert all(0.5 <= wait <= 1.0 for wait in waits)
        assert len(waits) > 1

    def test_backoff_draws_from_the_operating_system_so_forked_workers_wait_differently(self) -> None:
        assert isinstance(_core.JITTER, random.SystemRandom)

    def test_retry_after_is_waited_exactly(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(_core.JITTER, "uniform", lambda first, _last: first)

        assert retry_delay(httpx.Response(429, headers={"Retry-After": "2"}), attempts=1, now=NOW) == 2.0

    @pytest.mark.parametrize("status_code", [429, 503])
    def test_retry_delay_backs_off_on_retryable_statuses(self, status_code: int) -> None:
        assert retry_delay(httpx.Response(status_code), attempts=2, now=NOW) == 1.0

    def test_retry_delay_follows_retry_after(self) -> None:
        response = httpx.Response(429, headers={"Retry-After": "3"})

        assert retry_delay(response, attempts=1, now=NOW) == 3.0

    def test_retry_delay_refuses_a_wait_longer_than_a_minute(self) -> None:
        response = httpx.Response(429, headers={"Retry-After": "61"})

        assert retry_delay(response, attempts=1, now=NOW) is None

    @pytest.mark.parametrize("status_code", [400, 401, 402, 403, 404, 409, 422, 500, 502, 504])
    def test_retry_delay_never_retries_other_statuses(self, status_code: int) -> None:
        assert retry_delay(httpx.Response(status_code), attempts=1, now=NOW) is None

    @pytest.mark.parametrize(
        ("error", "expected"),
        [
            (httpx.ConnectError("Connection refused"), True),
            (httpx.ConnectTimeout("Timed out connecting"), True),
            (httpx.ReadTimeout("Timed out reading"), False),
            (httpx.WriteTimeout("Timed out writing"), False),
            (httpx.RemoteProtocolError("Server disconnected without sending a response"), False),
            (httpx.ReadError("Connection reset"), False),
            (httpx.DecodingError("Error -3 while decompressing data"), False),
        ],
    )
    def test_only_failures_before_sending_are_retryable(self, error: httpx.RequestError, expected: bool) -> None:  # noqa: FBT001
        assert is_retryable_transport_error(error) is expected


class TestBuildError:
    @pytest.mark.parametrize(
        ("status_code", "error_class"),
        [
            (400, RequestValidationError),
            (401, AuthenticationError),
            (402, PaymentRequiredError),
            (403, AuthenticationError),
            (404, NotFoundError),
            (422, RequestValidationError),
            (429, RateLimitError),
            (500, ServerError),
            (502, ServerError),
            (503, ServerError),
            (504, ServerError),
            (599, ServerError),
            (409, APIStatusError),
            (418, APIStatusError),
        ],
    )
    def test_build_error_picks_the_class_for_the_status(
        self, status_code: int, error_class: type[APIStatusError]
    ) -> None:
        error = build_error(httpx.Response(status_code), attempts=1, now=NOW)

        assert error.__class__ is error_class
        assert error.status_code == status_code

    def test_build_error_keeps_every_fact_of_the_response(self) -> None:
        response = httpx.Response(
            402,
            json={"detail": "Insufficient credits"},
            headers={"X-Credits-Remaining": "0", "X-Correlation-Id": "correlation-1"},
        )

        error = build_error(response, attempts=3, now=NOW)

        assert error.message == "Insufficient credits"
        assert str(error) == (
            "402 Insufficient credits. Hint: Discuss your credit needs with your account manager or explore available "
            "plans in the self-service platform."
        )
        assert error.body == {"detail": "Insufficient credits"}
        assert error.headers["x-credits-remaining"] == "0"
        assert error.attempts == 3
        assert error.correlation_id == "correlation-1"

    def test_an_error_without_a_correlation_id_header_has_none(self) -> None:
        error = build_error(httpx.Response(401, json={"message": "Unauthorized"}), attempts=1, now=NOW)

        assert error.correlation_id is None

    def test_build_error_reports_how_long_a_rate_limit_asks_to_wait(self) -> None:
        response = httpx.Response(429, json={"message": "API rate limit exceeded"}, headers={"Retry-After": "120"})

        error = build_error(response, attempts=1, now=NOW)

        assert isinstance(error, RateLimitError)
        assert error.retry_after == 120.0
        assert error.message == "API rate limit exceeded"

    def test_rate_limit_without_retry_after_reports_none(self) -> None:
        error = build_error(httpx.Response(429), attempts=3, now=NOW)

        assert isinstance(error, RateLimitError)
        assert error.retry_after is None

    def test_any_error_reports_how_long_the_api_asked_to_wait(self) -> None:
        error = build_error(httpx.Response(503, headers={"Retry-After": "120"}), attempts=1, now=NOW)

        assert isinstance(error, ServerError)
        assert error.retry_after == 120.0

    def test_error_without_retry_after_reports_none(self) -> None:
        assert build_error(httpx.Response(404), attempts=1, now=NOW).retry_after is None

    @pytest.mark.parametrize(
        ("retry_after", "wait"),
        [("1.5", "Wait 2 seconds and retry."), ("0.2", "Wait 1 second and retry."), ("0", "Wait and retry later.")],
    )
    def test_a_rate_limit_hint_rounds_the_wait_up_to_whole_seconds(self, retry_after: str, wait: str) -> None:
        error = build_error(httpx.Response(429, headers={"Retry-After": retry_after}), attempts=1, now=NOW)

        assert error.hint == f"The API limits requests per second per API key. {wait}"

    @pytest.mark.parametrize("path", ["/cdapi/v2/data_requests/company_multi_source/es_dsl", f"{DATA_REQUEST}/files"])
    def test_a_bulk_collect_payment_required_hints_to_collect_fewer_records(self, path: str) -> None:
        request = httpx.Request("GET", f"https://api.example.com{path}")

        error = build_error(httpx.Response(402, request=request), attempts=1, now=NOW)

        assert error.hint == (
            "Collect fewer records, with limit or fewer IDs, or discuss your credit needs with your account manager or "
            "explore available plans in the self-service platform."
        )

    def test_an_agentic_search_payment_required_hints_to_add_credits(self) -> None:
        request = httpx.Request("POST", "https://api.example.com/asapi/v1/fast")

        error = build_error(httpx.Response(402, request=request), attempts=1, now=NOW)

        assert error.hint == "Add more credits to continue."

    @pytest.mark.parametrize(
        ("message", "printed"),
        [
            ("Invalid API key", "401 Invalid API key. Hint: "),
            ("No valid API Key was provided.", "401 No valid API Key was provided. Hint: "),
            ("Check the key!", "401 Check the key! Hint: "),
        ],
    )
    def test_the_hint_is_printed_after_the_server_message(self, message: str, printed: str) -> None:
        error = build_error(httpx.Response(401, json={"detail": message}), attempts=1, now=NOW)

        assert error.message == message
        assert str(error) == f"{printed}{error.hint}"

    def test_an_error_without_a_hint_prints_the_status_and_message(self) -> None:
        error = build_error(httpx.Response(404, json={"detail": "Company not found"}), attempts=1, now=NOW)

        assert error.hint is None
        assert str(error) == "404 Company not found"


class TestPickling:
    @pytest.mark.parametrize(
        "error",
        [
            CoresignalError("No API key"),
            NotFoundError(
                "Company not found", status_code=404, body={"detail": "Company not found"}, headers={}, attempts=1
            ),
            NoRecordsError(
                "No records found", status_code=404, body={"detail": "No records found"}, headers={}, attempts=1
            ),
            build_error(httpx.Response(429, headers={"Retry-After": "2"}), attempts=3, now=NOW),
            build_error(httpx.Response(503, json={"Error": "Service is unavailable"}), attempts=3, now=NOW),
            TransportError("Connection refused", attempts=3),
        ],
    )
    def test_errors_survive_a_pickle_round_trip(self, error: CoresignalError) -> None:
        copy = pickle.loads(pickle.dumps(error))  # noqa: S301

        assert type(copy) is type(error)
        assert str(copy) == str(error)
        assert copy.args == error.args
        assert vars(copy) == vars(error)
