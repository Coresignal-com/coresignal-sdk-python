import io
import logging
import time
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from pytest_httpx import HTTPXMock

from coresignal import Coresignal, NotFoundError, TransportError

BASE_URL = "https://api.example.com"
COLLECT_PATH = "/cdapi/v2/company_multi_source/collect/1"
COLLECT_URL = f"{BASE_URL}{COLLECT_PATH}"
SEARCH_URL = f"{BASE_URL}/cdapi/v2/company_multi_source/search/es_dsl"
DATA_REQUEST_ID = "0e8f3a52-3b8f-4d2c-9a51-6f0c2d7e4b19"
FILES_PATH = f"/cdapi/v2/data_requests/{DATA_REQUEST_ID}/files/part-1.json.gz"
FILES_URL = f"{BASE_URL}{FILES_PATH}"
API_KEY = "test-key-7f3a9c"
CONNECTION_LOST = "Connection lost"
FULL_DISK = "No space left on device"


class Recorder(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


class BrokenStream(httpx.SyncByteStream):
    def __iter__(self) -> Iterator[bytes]:
        yield b"gzip bytes"
        raise httpx.ReadError(CONNECTION_LOST)


class FullDisk:
    def write(self, data: bytes) -> int:
        raise OSError(FULL_DISK, len(data))


def fields(record: logging.LogRecord, *names: str) -> tuple[object, ...]:
    return tuple(vars(record)[name] for name in names)


@pytest.fixture(name="recorder")
def fixture_recorder() -> Iterator[Recorder]:
    recorder = Recorder()
    logger = logging.getLogger("coresignal")
    logger.addHandler(recorder)
    yield recorder
    logger.removeHandler(recorder)


@pytest.fixture(name="debug")
def fixture_debug(recorder: Recorder) -> Iterator[Recorder]:
    logger = logging.getLogger("coresignal")
    level = logger.level
    logger.setLevel(logging.DEBUG)
    yield recorder
    logger.setLevel(level)


@pytest.fixture(name="clock")
def fixture_clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    readings = [100.0]

    def monotonic() -> float:
        if len(readings) > 1:
            return readings.pop(0)
        return readings[0]

    monkeypatch.setattr(time, "monotonic", monotonic)
    monkeypatch.setattr(time, "sleep", lambda _: None)
    return readings


class TestDebugLog:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, httpx_mock: HTTPXMock) -> Iterator[None]:
        self.httpx_mock = httpx_mock
        with Coresignal(api_key=API_KEY, base_url=BASE_URL) as client:
            self.client = client
            yield

    def test_the_sdk_adds_no_handler_to_its_logger(self) -> None:
        logger = logging.getLogger("coresignal")

        assert logger.handlers == []
        assert logger.propagate

    def test_nothing_is_written_until_debug_is_turned_on(self, recorder: Recorder) -> None:
        self.httpx_mock.add_response(url=COLLECT_URL, json={"id": 1})

        self.client.company_multi_source.collect(1)

        assert recorder.records == []

    def test_an_attempt_is_one_debug_line_with_its_facts(self, debug: Recorder, clock: list[float]) -> None:
        clock[:] = [100.0, 100.25]
        self.httpx_mock.add_response(url=COLLECT_URL, json={"id": 1}, headers={"x-correlation-id": "correlation-1"})

        self.client.company_multi_source.collect(1)

        [record] = debug.records
        assert record.name == "coresignal"
        assert record.levelno == logging.DEBUG
        assert record.getMessage() == f"GET {COLLECT_PATH}: 200 in 0.250 s, attempt 1, correlation ID correlation-1"
        assert (
            vars(record).items()
            >= {
                "method": "GET",
                "path": COLLECT_PATH,
                "attempt": 1,
                "status_code": 200,
                "duration": 0.25,
                "retry_in": None,
                "error": None,
                "correlation_id": "correlation-1",
            }.items()
        )

    @pytest.mark.usefixtures("clock")
    def test_a_retried_attempt_names_the_wait(self, debug: Recorder) -> None:
        self.httpx_mock.add_response(
            url=COLLECT_URL, status_code=429, headers={"Retry-After": "2", "x-correlation-id": "correlation-1"}
        )
        self.httpx_mock.add_response(url=COLLECT_URL, json={"id": 1})

        self.client.company_multi_source.collect(1)

        assert [record.getMessage() for record in debug.records] == [
            f"GET {COLLECT_PATH}: 429 in 0.000 s, attempt 1, correlation ID correlation-1, retrying in 2 s",
            f"GET {COLLECT_PATH}: 200 in 0.000 s, attempt 2",
        ]
        assert [vars(record)["retry_in"] for record in debug.records] == [2.0, None]
        assert [vars(record)["correlation_id"] for record in debug.records] == ["correlation-1", None]

    @pytest.mark.usefixtures("clock")
    def test_a_failure_without_a_response_carries_its_text(self, debug: Recorder) -> None:
        self.httpx_mock.add_exception(httpx.ConnectError("Connection refused"), url=COLLECT_URL)
        self.httpx_mock.add_exception(httpx.ReadTimeout("Timed out while waiting for the response"), url=COLLECT_URL)

        with pytest.raises(TransportError) as raised:
            self.client.company_multi_source.collect(1)

        assert [record.getMessage() for record in debug.records] == [
            f"GET {COLLECT_PATH}: Connection refused in 0.000 s, attempt 1, retrying in 0.5 s",
            f"GET {COLLECT_PATH}: Timed out while waiting for the response in 0.000 s, attempt 2",
        ]
        assert [vars(record)["correlation_id"] for record in debug.records] == [None, None]
        assert [vars(record)["status_code"] for record in debug.records] == [None, None]
        assert vars(debug.records[-1])["error"] == str(raised.value)

    def test_the_line_of_an_error_status_comes_before_the_error(self, debug: Recorder) -> None:
        self.httpx_mock.add_response(url=COLLECT_URL, status_code=404, json={"detail": "Not found"})

        with pytest.raises(NotFoundError):
            self.client.company_multi_source.collect(1)

        [record] = debug.records
        assert fields(record, "status_code", "retry_in", "error") == (404, None, None)

    @pytest.mark.usefixtures("clock")
    def test_a_download_is_logged_once_its_file_has_arrived(self, debug: Recorder) -> None:
        self.httpx_mock.add_response(url=FILES_URL, content=b"gzip bytes")

        self.client.data_requests.download(DATA_REQUEST_ID, "part-1.json.gz", io.BytesIO())

        [record] = debug.records
        assert fields(record, "method", "path", "status_code", "error") == ("GET", FILES_PATH, 200, None)

    @pytest.mark.usefixtures("clock")
    def test_a_download_that_breaks_off_is_logged_as_a_failure(self, debug: Recorder) -> None:
        self.httpx_mock.add_callback(lambda _: httpx.Response(200, stream=BrokenStream()), url=FILES_URL)

        with pytest.raises(TransportError) as raised:
            self.client.data_requests.download(DATA_REQUEST_ID, "part-1.json.gz", io.BytesIO())

        [record] = debug.records
        assert record.getMessage() == f"GET {FILES_PATH}: {CONNECTION_LOST} in 0.000 s, attempt 1"
        assert fields(record, "status_code", "error") == (None, str(raised.value))

    def test_a_download_whose_destination_fails_is_logged_with_its_status(self, debug: Recorder) -> None:
        self.httpx_mock.add_response(url=FILES_URL, content=b"gzip bytes")

        with pytest.raises(OSError, match=FULL_DISK):
            self.client.data_requests.download(DATA_REQUEST_ID, "part-1.json.gz", FullDisk())

        [record] = debug.records
        assert fields(record, "status_code", "error") == (200, None)

    def test_a_line_whose_attributes_the_app_already_uses_is_written_without_them(self, debug: Recorder) -> None:
        make_record = logging.getLogRecordFactory()

        def stamped(*args: Any, **kwargs: Any) -> logging.LogRecord:
            record = make_record(*args, **kwargs)
            vars(record)["path"] = "set by the app"
            return record

        self.httpx_mock.add_response(url=COLLECT_URL, json={"id": 1})
        logging.setLogRecordFactory(stamped)
        try:
            response = self.client.company_multi_source.collect(1)
        finally:
            logging.setLogRecordFactory(make_record)

        assert response.data == {"id": 1}
        [record] = debug.records
        assert record.getMessage().startswith(f"GET {COLLECT_PATH}: 200 in ")
        assert vars(record)["path"] == "set by the app"
        assert "status_code" not in vars(record)

    @pytest.mark.parametrize(
        ("record", "sent"),
        [
            ("example-inc", "example-inc"),
            (
                "https://www.professional-network.com/company/example-inc",
                "https%3A//www.professional-network.com/company/example-inc",
            ),
        ],
    )
    def test_a_collect_by_profile_logs_profile_in_its_place(self, debug: Recorder, record: str, sent: str) -> None:
        self.httpx_mock.add_response(url=f"{BASE_URL}/cdapi/v2/company_multi_source/collect/{sent}", json={"id": 1})

        self.client.company_multi_source.collect(record)

        [line] = debug.records
        assert vars(line)["path"] == "/cdapi/v2/company_multi_source/collect/<profile>"
        assert "example-inc" not in line.getMessage()

    def test_the_api_key_the_query_and_the_bodies_are_never_logged(self, debug: Recorder) -> None:
        self.httpx_mock.add_response(url=f"{SEARCH_URL}?items_per_page=5", json=["Response body marker"])

        self.client.company_multi_source.search_es_dsl(
            {"match": {"company_name": "Request body marker"}}, items_per_page=5
        )

        [record] = debug.records
        written = f"{record.getMessage()} {vars(record)}"
        for secret in (API_KEY, "items_per_page", "Request body marker", "Response body marker"):
            assert secret not in written
