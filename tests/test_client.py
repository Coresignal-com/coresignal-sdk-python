import io
import json
import sys
import time
from collections.abc import Iterator, Mapping
from typing import Any

import httpx
import pytest
from pytest_httpx import HTTPXMock

from coresignal import (
    ApiResponse,
    APIStatusError,
    AuthenticationError,
    Coresignal,
    CoresignalError,
    NotFoundError,
    PaymentRequiredError,
    RateLimitError,
    RequestValidationError,
    ServerError,
    TransportError,
    __version__,
)
from coresignal._core import RequestOptions

BASE_URL = "https://api.example.com"
PATH = "/cdapi/v2/company_multi_source/collect/1"
URL = f"{BASE_URL}{PATH}"


def send(
    client: Coresignal,
    *,
    params: Mapping[str, Any] | None = None,
    json_body: object = None,
    timeout: float | None = None,
    max_retries: int | None = None,
) -> ApiResponse[Any]:
    return client._request(  # noqa: SLF001  # pylint: disable=protected-access
        "GET",
        PATH,
        params=params,
        json_body=json_body,
        options=RequestOptions(timeout=timeout, max_retries=max_retries),
    )


@pytest.fixture(name="client")
def fixture_client() -> Iterator[Coresignal]:
    with Coresignal(api_key="test-key", base_url=BASE_URL) as client:
        yield client


@pytest.fixture(name="sleeps")
def fixture_sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    delays: list[float] = []
    monkeypatch.setattr(time, "sleep", delays.append)
    return delays


class TestRequests:
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, httpx_mock: HTTPXMock) -> None:
        self.httpx_mock = httpx_mock

    def test_every_request_identifies_the_sdk(self, client: Coresignal) -> None:
        self.httpx_mock.add_response(url=URL, json={"id": 1})

        send(client)

        request = self.httpx_mock.get_request()
        assert request is not None
        python = f"{sys.version_info.major}.{sys.version_info.minor}"
        assert request.headers["apikey"] == "test-key"
        assert request.headers["x-request-source"] == "sdk_python"
        assert request.headers["user-agent"] == f"coresignal-sdk-python/{__version__} python/{python}"

    def test_default_base_url_is_the_coresignal_api(self) -> None:
        self.httpx_mock.add_response(url=f"https://api.coresignal.com{PATH}", json={})

        with Coresignal(api_key="test-key") as client:
            result = send(client)

        assert result.data == {}

    def test_query_parameters_and_json_body_are_sent(self, client: Coresignal) -> None:
        self.httpx_mock.add_response(json={})

        send(client, params={"fields": "name"}, json_body={"query": {"match_all": {}}})

        request = self.httpx_mock.get_request()
        assert request is not None
        assert request.url.params["fields"] == "name"
        assert json.loads(request.content) == {"query": {"match_all": {}}}


class TestResponses:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_success_returns_the_data_unchanged_with_header_facts(self) -> None:
        self.httpx_mock.add_response(
            url=URL,
            json={"id": 1, "company_name": "Example Inc", "unknown_new_field": [1, 2]},
            headers={"x-credits-remaining": "990", "x-total-results": "1", "x-total-pages": "1"},
        )

        result = send(self.client)

        assert result.data == {"id": 1, "company_name": "Example Inc", "unknown_new_field": [1, 2]}
        assert result.attempts == 1
        assert result.credits_remaining == 990
        assert result.total_results == 1
        assert result.total_pages == 1

    def test_last_page_has_no_next_page_cursor(self) -> None:
        self.httpx_mock.add_response(url=URL, json=[1, 2], headers={"x-next-page-after": "None"})

        assert send(self.client).next_page_after is None


class TestRetries:
    httpx_mock: HTTPXMock
    sleeps: list[float]

    @pytest.fixture(autouse=True)
    def setup(self, httpx_mock: HTTPXMock, sleeps: list[float]) -> None:
        self.httpx_mock = httpx_mock
        self.sleeps = sleeps

    @pytest.mark.parametrize("status_code", [429, 503])
    def test_retryable_status_is_retried_after_a_backoff(self, client: Coresignal, status_code: int) -> None:
        self.httpx_mock.add_response(url=URL, status_code=status_code)
        self.httpx_mock.add_response(url=URL, json={"id": 1})

        result = send(client)

        assert result.data == {"id": 1}
        assert result.attempts == 2
        assert self.sleeps == [0.5]

    def test_retry_after_wins_over_the_backoff(self, client: Coresignal) -> None:
        self.httpx_mock.add_response(url=URL, status_code=429, headers={"Retry-After": "2"})
        self.httpx_mock.add_response(url=URL, json={})

        send(client)

        assert self.sleeps == [2.0]

    def test_gives_up_after_three_attempts(self, client: Coresignal) -> None:
        for _ in range(3):
            self.httpx_mock.add_response(url=URL, status_code=503, json={"Error": "Service is unavailable"})

        with pytest.raises(ServerError) as raised:
            send(client)

        assert raised.value.attempts == 3
        assert raised.value.message == "Service is unavailable"
        assert self.sleeps == [0.5, 1.0]
        assert len(self.httpx_mock.get_requests()) == 3

    def test_unavailable_asking_for_a_long_wait_is_raised_at_once(self, client: Coresignal) -> None:
        self.httpx_mock.add_response(url=URL, status_code=503, headers={"Retry-After": "120"})

        with pytest.raises(ServerError) as raised:
            send(client)

        assert raised.value.retry_after == 120.0
        assert raised.value.attempts == 1
        assert not self.sleeps

    def test_rate_limit_asking_for_a_long_wait_is_raised_at_once(self, client: Coresignal) -> None:
        self.httpx_mock.add_response(url=URL, status_code=429, headers={"Retry-After": "120"})

        with pytest.raises(RateLimitError) as raised:
            send(client)

        assert raised.value.retry_after == 120.0
        assert raised.value.attempts == 1
        assert not self.sleeps

    @pytest.mark.parametrize(
        ("status_code", "error_class"),
        [
            (400, RequestValidationError),
            (401, AuthenticationError),
            (402, PaymentRequiredError),
            (403, AuthenticationError),
            (404, NotFoundError),
            (409, APIStatusError),
            (422, RequestValidationError),
            (500, ServerError),
            (502, ServerError),
            (504, ServerError),
        ],
    )
    def test_other_statuses_are_never_retried(
        self, client: Coresignal, status_code: int, error_class: type[APIStatusError]
    ) -> None:
        self.httpx_mock.add_response(url=URL, status_code=status_code)

        with pytest.raises(error_class) as raised:
            send(client)

        assert raised.value.status_code == status_code
        assert raised.value.attempts == 1
        assert not self.sleeps

    def test_zero_max_retries_turns_retries_off(self) -> None:
        self.httpx_mock.add_response(url=URL, status_code=503)

        with (
            Coresignal(api_key="test-key", base_url=BASE_URL, max_retries=0) as client,
            pytest.raises(ServerError) as raised,
        ):
            send(client)

        assert raised.value.attempts == 1
        assert not self.sleeps


class TestErrors:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_error_keeps_the_server_facts(self) -> None:
        self.httpx_mock.add_response(
            url=URL,
            status_code=402,
            json={"detail": "Insufficient credits"},
            headers={"x-credits-remaining": "0"},
        )

        with pytest.raises(PaymentRequiredError) as raised:
            send(self.client)

        assert raised.value.message == "Insufficient credits"
        assert raised.value.body == {"detail": "Insufficient credits"}
        assert raised.value.headers["x-credits-remaining"] == "0"
        assert str(raised.value) == (
            "402 Insufficient credits. Hint: Discuss your credit needs with your account manager or explore available "
            "plans in the self-service platform."
        )


class TestTransportFailures:
    client: Coresignal
    httpx_mock: HTTPXMock
    sleeps: list[float]

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock, sleeps: list[float]) -> None:
        self.client = client
        self.httpx_mock = httpx_mock
        self.sleeps = sleeps

    @pytest.mark.parametrize(
        "failure",
        [httpx.ConnectError("Connection refused"), httpx.ConnectTimeout("Timed out connecting")],
    )
    def test_failure_before_sending_is_retried(self, failure: httpx.TransportError) -> None:
        self.httpx_mock.add_exception(failure, url=URL)
        self.httpx_mock.add_response(url=URL, json={"id": 1})

        result = send(self.client)

        assert result.attempts == 2
        assert self.sleeps == [0.5]

    def test_failure_before_sending_gives_up_after_three_attempts(self) -> None:
        for _ in range(3):
            self.httpx_mock.add_exception(httpx.ConnectError("Connection refused"), url=URL)

        with pytest.raises(TransportError) as raised:
            send(self.client)

        assert raised.value.attempts == 3
        assert isinstance(raised.value.__cause__, httpx.ConnectError)
        assert self.sleeps == [0.5, 1.0]

    @pytest.mark.parametrize(
        "failure",
        [
            httpx.ReadTimeout("Timed out reading"),
            httpx.RemoteProtocolError("Server disconnected without sending a response"),
            httpx.ReadError("Connection reset"),
            httpx.DecodingError("Error -3 while decompressing data"),
        ],
    )
    def test_failure_after_sending_is_never_retried(self, failure: httpx.RequestError) -> None:
        self.httpx_mock.add_exception(failure, url=URL)

        with pytest.raises(TransportError) as raised:
            send(self.client)

        assert raised.value.attempts == 1
        assert raised.value.__cause__ is failure
        assert not self.sleeps


class TestApiKey:
    def test_api_key_comes_from_the_environment(self, monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock) -> None:
        monkeypatch.setenv("CORESIGNAL_API_KEY", "env-key")
        httpx_mock.add_response(url=URL, json={})

        with Coresignal(base_url=BASE_URL) as client:
            send(client)

        request = httpx_mock.get_request()
        assert request is not None
        assert request.headers["apikey"] == "env-key"

    def test_api_key_argument_wins_over_the_environment(
        self, monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock
    ) -> None:
        monkeypatch.setenv("CORESIGNAL_API_KEY", "env-key")
        httpx_mock.add_response(url=URL, json={})

        with Coresignal(api_key="argument-key", base_url=BASE_URL) as client:
            send(client)

        request = httpx_mock.get_request()
        assert request is not None
        assert request.headers["apikey"] == "argument-key"

    def test_api_key_whitespace_is_removed_before_sending(
        self, monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock
    ) -> None:
        monkeypatch.setenv("CORESIGNAL_API_KEY", "env-key\n")
        httpx_mock.add_response(url=URL, json={})

        with Coresignal(base_url=BASE_URL) as client:
            send(client)

        request = httpx_mock.get_request()
        assert request is not None
        assert request.headers["apikey"] == "env-key"

    def test_api_key_a_header_cannot_carry_is_rejected_without_quoting_it(self) -> None:
        with pytest.raises(CoresignalError) as raised:
            Coresignal(api_key="secret\nkey", base_url=BASE_URL)

        assert "secret" not in str(raised.value)

    @pytest.mark.parametrize("api_key", [None, ""])
    def test_missing_api_key_is_an_error(self, monkeypatch: pytest.MonkeyPatch, api_key: str | None) -> None:
        monkeypatch.delenv("CORESIGNAL_API_KEY", raising=False)

        with pytest.raises(CoresignalError, match="CORESIGNAL_API_KEY"):
            Coresignal(api_key=api_key)


class TestSettings:
    @pytest.mark.parametrize("timeout", [0, -1.0])
    def test_timeout_must_be_positive(self, timeout: float) -> None:
        with pytest.raises(ValueError, match="timeout"):
            Coresignal(api_key="test-key", timeout=timeout)

    def test_max_retries_cannot_be_negative(self) -> None:
        with pytest.raises(ValueError, match="max_retries"):
            Coresignal(api_key="test-key", max_retries=-1)

    def test_connecting_is_limited_to_ten_seconds_of_the_timeout(
        self, client: Coresignal, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(url=URL, json={})

        send(client)

        request = httpx_mock.get_request()
        assert request is not None
        assert request.extensions["timeout"] == {"connect": 10.0, "read": 60.0, "write": 60.0, "pool": 60.0}

    @pytest.mark.parametrize(
        ("timeout", "expected"),
        [
            (90.0, {"connect": 10.0, "read": 90.0, "write": 90.0, "pool": 90.0}),
            (5.0, {"connect": 5.0, "read": 5.0, "write": 5.0, "pool": 5.0}),
        ],
    )
    def test_timeout_can_be_set_per_request(
        self, client: Coresignal, httpx_mock: HTTPXMock, timeout: float, expected: dict[str, float]
    ) -> None:
        httpx_mock.add_response(url=URL, json={})

        send(client, timeout=timeout)

        request = httpx_mock.get_request()
        assert request is not None
        assert request.extensions["timeout"] == expected

    def test_max_retries_can_be_lowered_per_request(
        self, client: Coresignal, httpx_mock: HTTPXMock, sleeps: list[float]
    ) -> None:
        for _ in range(2):
            httpx_mock.add_response(url=URL, status_code=503)

        with pytest.raises(ServerError) as raised:
            send(client, max_retries=1)

        assert raised.value.attempts == 2
        assert sleeps == [0.5]

    def test_max_retries_can_be_raised_per_request(self, httpx_mock: HTTPXMock, sleeps: list[float]) -> None:
        httpx_mock.add_response(url=URL, status_code=503)
        httpx_mock.add_response(url=URL, json={})

        with Coresignal(api_key="test-key", base_url=BASE_URL, max_retries=0) as client:
            result = send(client, max_retries=1)

        assert result.attempts == 2
        assert sleeps == [0.5]

    def test_per_request_settings_are_checked(self, client: Coresignal) -> None:
        with pytest.raises(ValueError, match="timeout"):
            send(client, timeout=0)
        with pytest.raises(ValueError, match="max_retries"):
            send(client, max_retries=-1)


class TestClose:
    def test_closed_client_sends_nothing(self) -> None:
        client = Coresignal(api_key="test-key", base_url=BASE_URL)
        client.close()

        with pytest.raises(RuntimeError):
            send(client)


class TestHttpClient:
    requests: list[httpx.Request]

    @pytest.fixture(autouse=True)
    def setup(self) -> None:
        self.requests = []

    def http_client(self, response: httpx.Response, **settings: Any) -> httpx.Client:
        def answer(request: httpx.Request) -> httpx.Response:
            self.requests.append(request)
            return response

        return httpx.Client(transport=httpx.MockTransport(answer), **settings)

    def test_requests_go_through_the_given_client_with_the_sdks_url_headers_and_timeout(self) -> None:
        with (
            self.http_client(
                httpx.Response(200, json={"id": 1}),
                base_url="https://other.example.com",
                headers={"apikey": "other-key", "x-trace": "abc"},
                timeout=1.0,
            ) as http_client,
            Coresignal(api_key="test-key", base_url=BASE_URL, http_client=http_client) as client,
        ):
            send(client)

        assert len(self.requests) == 1
        request = self.requests[0]
        assert str(request.url) == URL
        assert request.headers["apikey"] == "test-key"
        assert request.headers["x-request-source"] == "sdk_python"
        assert request.headers["user-agent"].startswith("coresignal-sdk-python/")
        assert request.headers["x-trace"] == "abc"
        assert request.extensions["timeout"] == httpx.Timeout(60.0, connect=10.0).as_dict()

    def test_the_query_parameters_of_the_given_client_are_added_and_the_sdks_win_on_a_clash(self) -> None:
        with (
            self.http_client(
                httpx.Response(200, json={"id": 1}), params={"trace": "abc", "items_per_page": "99"}
            ) as http_client,
            Coresignal(api_key="test-key", base_url=BASE_URL, http_client=http_client) as client,
        ):
            send(client, params={"items_per_page": 5, "after": "c1", "fields": ["a", "b"]})

        assert sorted(self.requests[0].url.params.multi_items()) == [
            ("after", "c1"),
            ("fields", "a"),
            ("fields", "b"),
            ("items_per_page", "5"),
            ("trace", "abc"),
        ]

    def test_a_download_goes_through_the_given_client(self) -> None:
        destination = io.BytesIO()
        with (
            self.http_client(httpx.Response(200, content=b"file bytes")) as http_client,
            Coresignal(api_key="test-key", base_url=BASE_URL, http_client=http_client) as client,
        ):
            client.data_requests.download(
                "433869ec-0a98-4dcd-9b13-db4df58260f5", "json/part-1234-example.json.gz", destination
            )

        assert destination.getvalue() == b"file bytes"
        assert len(self.requests) == 1
        assert self.requests[0].url.path.endswith("/files/json/part-1234-example.json.gz")
        assert self.requests[0].headers["apikey"] == "test-key"

    def test_a_timeout_for_one_request_still_applies(self) -> None:
        with (
            self.http_client(httpx.Response(200, json={"id": 1}), timeout=1.0) as http_client,
            Coresignal(api_key="test-key", base_url=BASE_URL, http_client=http_client) as client,
        ):
            send(client, timeout=5.0)

        assert self.requests[0].extensions["timeout"] == httpx.Timeout(5.0).as_dict()

    def test_a_redirect_is_not_followed_even_when_the_given_client_follows_them(self) -> None:
        with (
            self.http_client(
                httpx.Response(302, headers={"location": "https://elsewhere.example.com/"}), follow_redirects=True
            ) as http_client,
            Coresignal(api_key="test-key", base_url=BASE_URL, http_client=http_client) as client,
            pytest.raises(APIStatusError) as raised,
        ):
            send(client)

        assert raised.value.status_code == 302
        assert len(self.requests) == 1

    def test_closing_the_sdk_client_leaves_the_given_client_open(self) -> None:
        with self.http_client(httpx.Response(200, json={"id": 1})) as http_client:
            Coresignal(api_key="test-key", base_url=BASE_URL, http_client=http_client).close()

            assert not http_client.is_closed

    def test_a_closed_sdk_client_sends_nothing_through_the_given_client(self) -> None:
        with self.http_client(httpx.Response(200, json={"id": 1})) as http_client:
            client = Coresignal(api_key="test-key", base_url=BASE_URL, http_client=http_client)
            client.close()

            with pytest.raises(RuntimeError):
                send(client)

        assert not self.requests
