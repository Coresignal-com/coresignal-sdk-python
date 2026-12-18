import errno
import io
import re
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Self

import httpx
import pytest
from pytest_httpx import HTTPXMock

from coresignal import (
    APIStatusError,
    CompanyMultiSource,
    Coresignal,
    EmployeeMultiSource,
    JobMultiSource,
    NotFoundError,
    PaymentRequiredError,
    RequestValidationError,
    TransportError,
    WaitProgress,
)

BASE_URL = "https://api.example.com"
API = f"{BASE_URL}/cdapi/v2/data_requests"
REQUEST_ID = "433869ec-0a98-4dcd-9b13-db4df58260f5"
FILES_URL = f"{API}/{REQUEST_ID}/files"
FILE_NAME = "json/part-1234-example.json.gz"
FILE_URL = f"{FILES_URL}/{FILE_NAME}"
CONTENT = b"\x1f\x8b made-up gzip bytes"
QUERY = {"match": {"company_name": "Example"}}
WEBHOOK = "https://hooks.example.com/coresignal"
CREATED = {"request_id": REQUEST_ID}
READY = {"data_request_files": [FILE_NAME]}
PREPARING = {"message": "still being prepared"}
DATASETS = ["company_multi_source", "employee_multi_source", "job_multi_source"]
CONNECTION_RESET = "connection reset"
RENAME_REFUSED = "rename refused"
REMOVE_REFUSED = "remove refused"
DISK_FULL = "No space left on device"
STOP_WAITING = "stop waiting"


class Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class WholeNumber:
    def __init__(self, value: int) -> None:
        self.value = value

    def __index__(self) -> int:
        return self.value


class BrokenStream(httpx.SyncByteStream):
    def __iter__(self) -> Iterator[bytes]:
        yield b"half of the file"
        raise httpx.ReadError(CONNECTION_RESET)


def refusing_removal(removed: list[Path]) -> Callable[..., None]:
    def refuse(path: Path, *_: object, **__: object) -> None:
        removed.append(path)
        raise PermissionError(REMOVE_REFUSED)

    return refuse


class FileOnAFullDisk:
    def __init__(self, path: Path) -> None:
        self.file = io.FileIO(path, "x")
        self.closed = False

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def write(self, data: bytes) -> int:
        return self.file.write(data)

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self.file.close()
            raise OSError(errno.ENOSPC, DISK_FULL)


def open_on_a_full_disk(path: Path, *_: object, **__: object) -> FileOnAFullDisk:
    return FileOnAFullDisk(path)


class TwoHalves(httpx.SyncByteStream):
    def __init__(self, between: Callable[[], None]) -> None:
        self.between = between

    def __iter__(self) -> Iterator[bytes]:
        yield b"first half, "
        self.between()
        yield b"second half"


@pytest.fixture(name="client")
def fixture_client() -> Iterator[Coresignal]:
    with Coresignal(api_key="test-key", base_url=BASE_URL, max_retries=0) as client:
        yield client


@pytest.fixture(name="clock")
def fixture_clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(time, "monotonic", clock.monotonic)
    monkeypatch.setattr(time, "sleep", clock.sleep)
    return clock


def dataset(client: Coresignal, name: str) -> CompanyMultiSource | EmployeeMultiSource | JobMultiSource:
    datasets: dict[str, CompanyMultiSource | EmployeeMultiSource | JobMultiSource] = {
        "company_multi_source": client.company_multi_source,
        "employee_multi_source": client.employee_multi_source,
        "job_multi_source": client.job_multi_source,
    }
    return datasets[name]


class TestBulkCollect:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    @pytest.mark.parametrize("name", DATASETS)
    def test_bulk_collect_ids_posts_only_the_ids_without_a_webhook(self, name: str) -> None:
        self.httpx_mock.add_response(
            method="POST", url=f"{API}/{name}/ids", status_code=201, json=CREATED, match_json={"ids": [1, 2, 3]}
        )

        result = dataset(self.client, name).bulk_collect_ids([1, 2, 3])

        assert result.status_code == 201
        assert result.data == CREATED

    @pytest.mark.parametrize("name", DATASETS)
    def test_bulk_collect_ids_sends_the_webhook_url(self, name: str) -> None:
        self.httpx_mock.add_response(
            method="POST",
            url=f"{API}/{name}/ids",
            status_code=201,
            json=CREATED,
            match_json={"ids": [1], "webhook_url": WEBHOOK},
        )

        assert dataset(self.client, name).bulk_collect_ids([1], webhook_url=WEBHOOK).data == CREATED

    def test_bulk_collect_ids_takes_any_iterable_of_ids(self) -> None:
        self.httpx_mock.add_response(
            method="POST",
            url=f"{API}/company_multi_source/ids",
            status_code=201,
            json=CREATED,
            match_json={"ids": [4, 5]},
        )

        assert self.client.company_multi_source.bulk_collect_ids(iter([4, 5])).data == CREATED

    @pytest.mark.parametrize("name", DATASETS)
    def test_bulk_collect_ids_sends_integer_types_and_digit_strings_as_ints(self, name: str) -> None:
        self.httpx_mock.add_response(
            method="POST", url=f"{API}/{name}/ids", status_code=201, json=CREATED, match_json={"ids": [1, 2, 3]}
        )

        assert dataset(self.client, name).bulk_collect_ids([WholeNumber(1), " 2 ", 3]).data == CREATED

    @pytest.mark.parametrize("ids", ["12345", b"12345", {"metadata": {}, "results": [12345]}])
    def test_bulk_collect_ids_refuses_one_string_or_a_mapping_without_a_request(self, ids: object) -> None:
        with pytest.raises(TypeError, match="not as"):
            self.client.company_multi_source.bulk_collect_ids(ids)  # type: ignore[arg-type]

        assert not self.httpx_mock.get_requests()

    @pytest.mark.parametrize("value", [0, -1, True, "abc", "1.5", 1.5, None, "٤٢", "\uff17\uff15"])
    def test_bulk_collect_ids_refuses_a_value_that_is_not_an_id_without_a_request(self, value: object) -> None:
        with pytest.raises(ValueError, match="positive whole number"):
            self.client.job_multi_source.bulk_collect_ids([1, value])  # type: ignore[list-item]

        assert not self.httpx_mock.get_requests()

    @pytest.mark.parametrize("name", DATASETS)
    def test_bulk_collect_es_dsl_wraps_the_query_as_search_does(self, name: str) -> None:
        self.httpx_mock.add_response(
            method="POST",
            url=f"{API}/{name}/es_dsl",
            status_code=201,
            json=CREATED,
            match_json={"es_dsl_query": {"query": QUERY}},
        )

        assert dataset(self.client, name).bulk_collect_es_dsl(QUERY).data == CREATED

    @pytest.mark.parametrize("name", DATASETS)
    def test_bulk_collect_es_dsl_sends_the_limit_and_the_webhook_url(self, name: str) -> None:
        self.httpx_mock.add_response(
            method="POST",
            url=f"{API}/{name}/es_dsl",
            status_code=201,
            json=CREATED,
            match_json={"es_dsl_query": {"query": QUERY}, "limit": 50, "webhook_url": WEBHOOK},
        )

        assert dataset(self.client, name).bulk_collect_es_dsl(QUERY, limit=50, webhook_url=WEBHOOK).data == CREATED

    def test_not_enough_credits_raises_a_payment_required_error(self) -> None:
        self.httpx_mock.add_response(
            method="POST",
            url=f"{API}/employee_multi_source/ids",
            status_code=402,
            json={"detail": "Insufficient credits"},
        )

        with pytest.raises(PaymentRequiredError, match="Insufficient credits"):
            self.client.employee_multi_source.bulk_collect_ids([1])

    def test_the_same_request_sent_twice_raises_a_409(self) -> None:
        self.httpx_mock.add_response(
            method="POST",
            url=f"{API}/job_multi_source/es_dsl",
            status_code=409,
            json={"detail": "Identical data request is already in progress."},
        )

        with pytest.raises(APIStatusError) as raised:
            self.client.job_multi_source.bulk_collect_es_dsl(QUERY)

        assert raised.value.status_code == 409


class TestFiles:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_ready_data_lists_the_file_names(self) -> None:
        self.httpx_mock.add_response(method="GET", url=FILES_URL, json=READY)

        result = self.client.data_requests.files(REQUEST_ID)

        assert result.status_code == 200
        assert result.data == READY

    def test_data_being_prepared_answers_202_without_file_names(self) -> None:
        self.httpx_mock.add_response(method="GET", url=FILES_URL, status_code=202, json=PREPARING)

        result = self.client.data_requests.files(REQUEST_ID)

        assert result.status_code == 202
        assert "data_request_files" not in result.data

    def test_the_request_id_is_sent_in_its_usual_form(self) -> None:
        self.httpx_mock.add_response(method="GET", url=FILES_URL, json=READY)

        self.client.data_requests.files(f" {REQUEST_ID.upper()} ")

        request = self.httpx_mock.get_request()
        assert request is not None
        assert request.url == FILES_URL

    @pytest.mark.parametrize("request_id", ["", "..", "../company_multi_source", "433869ec"])
    def test_a_value_that_is_not_a_request_id_fails_without_a_request(self, request_id: str) -> None:
        with pytest.raises(ValueError, match="request_id"):
            self.client.data_requests.files(request_id)

        assert not self.httpx_mock.get_requests()

    @pytest.mark.parametrize(
        ("status_code", "error_class"),
        [(402, PaymentRequiredError), (404, NotFoundError), (422, RequestValidationError)],
    )
    def test_a_failed_request_raises_its_typed_error(self, status_code: int, error_class: type[APIStatusError]) -> None:
        self.httpx_mock.add_response(method="GET", url=FILES_URL, status_code=status_code, json={"detail": "failed"})

        with pytest.raises(error_class):
            self.client.data_requests.files(REQUEST_ID)

    def test_a_request_short_of_credits_hints_to_collect_fewer_records(self) -> None:
        self.httpx_mock.add_response(
            method="GET", url=FILES_URL, status_code=402, json={"detail": "Not enough credits"}
        )

        with pytest.raises(PaymentRequiredError) as raised:
            self.client.data_requests.files(REQUEST_ID)

        assert raised.value.hint == (
            "Collect fewer records, with limit or fewer IDs, or discuss your credit needs with your account manager or "
            "explore available plans in the self-service platform."
        )


class TestWaitForFiles:
    client: Coresignal
    httpx_mock: HTTPXMock
    clock: Clock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock, clock: Clock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock
        self.clock = clock

    def test_ready_data_returns_the_names_without_waiting(self) -> None:
        self.httpx_mock.add_response(url=FILES_URL, json=READY)

        assert self.client.data_requests.wait_for_files(REQUEST_ID) == [FILE_NAME]
        assert not self.clock.sleeps

    def test_waits_every_10_seconds_until_the_files_are_listed(self) -> None:
        self.httpx_mock.add_response(url=FILES_URL, status_code=202, json=PREPARING)
        self.httpx_mock.add_response(url=FILES_URL, status_code=202, json=PREPARING)
        self.httpx_mock.add_response(url=FILES_URL, json=READY)

        assert self.client.data_requests.wait_for_files(REQUEST_ID) == [FILE_NAME]
        assert self.clock.sleeps == [10.0, 10.0]

    def test_an_empty_file_list_counts_as_not_ready(self) -> None:
        self.httpx_mock.add_response(url=FILES_URL, json={"data_request_files": []})
        self.httpx_mock.add_response(url=FILES_URL, json=READY)

        assert self.client.data_requests.wait_for_files(REQUEST_ID, poll_interval=2.5) == [FILE_NAME]
        assert self.clock.sleeps == [2.5]

    def test_gives_up_after_max_wait_with_a_timeout_error(self) -> None:
        self.httpx_mock.add_response(url=FILES_URL, status_code=202, json=PREPARING, is_reusable=True)

        with pytest.raises(TimeoutError, match=REQUEST_ID):
            self.client.data_requests.wait_for_files(REQUEST_ID, max_wait=25)

        assert self.clock.sleeps == [10.0, 10.0, 5.0]
        assert len(self.httpx_mock.get_requests()) == 4

    def test_an_error_from_files_is_raised_at_once(self) -> None:
        self.httpx_mock.add_response(url=FILES_URL, status_code=202, json=PREPARING)
        self.httpx_mock.add_response(url=FILES_URL, status_code=402, json={"detail": "Insufficient credits"})

        with pytest.raises(PaymentRequiredError):
            self.client.data_requests.wait_for_files(REQUEST_ID)

        assert self.clock.sleeps == [10.0]

    def test_on_progress_hears_of_each_check_that_finds_no_files(self) -> None:
        self.httpx_mock.add_response(url=FILES_URL, status_code=202, json=PREPARING)
        self.httpx_mock.add_response(url=FILES_URL, status_code=202, json=PREPARING)
        self.httpx_mock.add_response(url=FILES_URL, json=READY)
        heard: list[WaitProgress] = []

        assert self.client.data_requests.wait_for_files(REQUEST_ID, on_progress=heard.append) == [FILE_NAME]
        assert heard == [
            WaitProgress(request_id=REQUEST_ID, polls=1, waited=0.0),
            WaitProgress(request_id=REQUEST_ID, polls=2, waited=10.0),
        ]

    def test_on_progress_is_not_called_when_the_files_are_ready_at_once(self) -> None:
        self.httpx_mock.add_response(url=FILES_URL, json=READY)
        heard: list[WaitProgress] = []

        self.client.data_requests.wait_for_files(REQUEST_ID, on_progress=heard.append)

        assert not heard

    def test_on_progress_hears_of_the_last_check_before_the_timeout(self) -> None:
        self.httpx_mock.add_response(url=FILES_URL, status_code=202, json=PREPARING, is_reusable=True)
        heard: list[WaitProgress] = []

        with pytest.raises(TimeoutError):
            self.client.data_requests.wait_for_files(REQUEST_ID, max_wait=15, on_progress=heard.append)

        assert [(progress.polls, progress.waited) for progress in heard] == [(1, 0.0), (2, 10.0), (3, 15.0)]

    def test_on_progress_gets_the_request_id_without_surrounding_spaces(self) -> None:
        self.httpx_mock.add_response(url=FILES_URL, status_code=202, json=PREPARING)
        self.httpx_mock.add_response(url=FILES_URL, json=READY)
        heard: list[WaitProgress] = []

        self.client.data_requests.wait_for_files(f" {REQUEST_ID}\n", on_progress=heard.append)

        assert [progress.request_id for progress in heard] == [REQUEST_ID]

    def test_an_error_in_on_progress_ends_the_wait_and_is_raised(self) -> None:
        self.httpx_mock.add_response(url=FILES_URL, status_code=202, json=PREPARING)
        heard: list[WaitProgress] = []

        def stop(progress: WaitProgress) -> None:
            heard.append(progress)
            raise RuntimeError(STOP_WAITING)

        with pytest.raises(RuntimeError, match=STOP_WAITING):
            self.client.data_requests.wait_for_files(REQUEST_ID, on_progress=stop)

        assert [progress.polls for progress in heard] == [1]
        assert not self.clock.sleeps
        assert len(self.httpx_mock.get_requests()) == 1

    @pytest.mark.parametrize(("poll_interval", "max_wait"), [(0, 60), (-1, 60), (10, 0), (10, -5)])
    def test_a_wait_that_is_not_positive_fails_without_a_request(self, poll_interval: float, max_wait: float) -> None:
        with pytest.raises(ValueError, match="greater than 0"):
            self.client.data_requests.wait_for_files(REQUEST_ID, poll_interval=poll_interval, max_wait=max_wait)

        assert not self.httpx_mock.get_requests()


class TestDownload:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def test_saves_the_file_as_the_api_sent_it(self, tmp_path: Path) -> None:
        self.httpx_mock.add_response(method="GET", url=FILE_URL, content=CONTENT)
        destination = tmp_path / "part-1234-example.json.gz"

        self.client.data_requests.download(REQUEST_ID, FILE_NAME, destination)

        assert destination.read_bytes() == CONTENT
        assert [path.name for path in tmp_path.iterdir()] == [destination.name]

    def test_takes_the_path_as_a_string(self, tmp_path: Path) -> None:
        self.httpx_mock.add_response(method="GET", url=FILE_URL, content=CONTENT)

        self.client.data_requests.download(REQUEST_ID, FILE_NAME, str(tmp_path / "file.json.gz"))

        assert (tmp_path / "file.json.gz").read_bytes() == CONTENT

    def test_replaces_a_file_already_at_the_path(self, tmp_path: Path) -> None:
        self.httpx_mock.add_response(method="GET", url=FILE_URL, content=CONTENT)
        destination = tmp_path / "file.json.gz"
        destination.write_bytes(b"an older download")

        self.client.data_requests.download(REQUEST_ID, FILE_NAME, destination)

        assert destination.read_bytes() == CONTENT

    def test_writes_into_an_open_binary_file_and_leaves_it_open(self) -> None:
        self.httpx_mock.add_response(method="GET", url=FILE_URL, content=CONTENT)
        buffer = io.BytesIO()

        self.client.data_requests.download(REQUEST_ID, FILE_NAME, buffer)

        assert buffer.getvalue() == CONTENT
        assert not buffer.closed

    def test_writes_into_a_file_the_caller_opened(self, tmp_path: Path) -> None:
        self.httpx_mock.add_response(method="GET", url=FILE_URL, content=CONTENT)

        with (tmp_path / "file.json.gz").open("wb") as file:
            self.client.data_requests.download(REQUEST_ID, FILE_NAME, file)

        assert (tmp_path / "file.json.gz").read_bytes() == CONTENT

    def test_a_connection_lost_mid_file_leaves_what_arrived_in_an_open_file(self) -> None:
        self.httpx_mock.add_callback(lambda _: httpx.Response(200, stream=BrokenStream()), url=FILE_URL)
        buffer = io.BytesIO()

        with pytest.raises(TransportError, match=CONNECTION_RESET):
            self.client.data_requests.download(REQUEST_ID, FILE_NAME, buffer)

        assert buffer.getvalue() == b"half of the file"

    @pytest.mark.parametrize("destination", [123, None, b"file.json.gz"])
    def test_a_destination_that_is_neither_a_path_nor_a_file_fails_without_a_request(self, destination: object) -> None:
        with pytest.raises(TypeError, match="destination"):
            self.client.data_requests.download(REQUEST_ID, FILE_NAME, destination)  # type: ignore[arg-type]

        assert not self.httpx_mock.get_requests()

    def test_a_missing_file_raises_not_found_and_saves_nothing(self, tmp_path: Path) -> None:
        self.httpx_mock.add_response(
            method="GET", url=FILE_URL, status_code=404, json={"detail": "File does not exist"}
        )

        with pytest.raises(NotFoundError, match="File does not exist"):
            self.client.data_requests.download(REQUEST_ID, FILE_NAME, tmp_path / "file.json.gz")

        assert not list(tmp_path.iterdir())

    def test_a_connection_lost_mid_file_raises_a_transport_error_and_saves_nothing(self, tmp_path: Path) -> None:
        self.httpx_mock.add_callback(lambda _: httpx.Response(200, stream=BrokenStream()), url=FILE_URL)

        with pytest.raises(TransportError, match=CONNECTION_RESET):
            self.client.data_requests.download(REQUEST_ID, FILE_NAME, tmp_path / "file.json.gz")

        assert not list(tmp_path.iterdir())

    def test_a_connection_lost_while_reading_an_error_raises_a_transport_error(self, tmp_path: Path) -> None:
        self.httpx_mock.add_callback(lambda _: httpx.Response(500, stream=BrokenStream()), url=FILE_URL)

        with pytest.raises(TransportError, match=CONNECTION_RESET):
            self.client.data_requests.download(REQUEST_ID, FILE_NAME, tmp_path / "file.json.gz")

        assert not list(tmp_path.iterdir())

    def test_a_folder_as_the_destination_fails_without_a_request(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="folder"):
            self.client.data_requests.download(REQUEST_ID, FILE_NAME, tmp_path)

        assert not self.httpx_mock.get_requests()

    def test_a_rename_that_fails_leaves_no_part_file(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.httpx_mock.add_response(method="GET", url=FILE_URL, content=CONTENT)

        def fail_to_rename(_: Path, __: Path) -> Path:
            raise PermissionError(RENAME_REFUSED)

        monkeypatch.setattr(Path, "replace", fail_to_rename)

        with pytest.raises(PermissionError, match=RENAME_REFUSED):
            self.client.data_requests.download(REQUEST_ID, FILE_NAME, tmp_path / "file.json.gz")

        assert not list(tmp_path.iterdir())

    def test_the_file_is_written_to_a_part_file_of_its_own_while_it_arrives(self, tmp_path: Path) -> None:
        seen: list[str] = []

        def look() -> None:
            seen.extend(path.name for path in tmp_path.iterdir())

        self.httpx_mock.add_callback(lambda _: httpx.Response(200, stream=TwoHalves(look)), url=FILE_URL)

        self.client.data_requests.download(REQUEST_ID, FILE_NAME, tmp_path / "file.json.gz")

        assert len(seen) == 1
        assert re.fullmatch(r"file\.json\.gz\.[0-9a-f]{32}\.part", seen[0])
        assert [path.name for path in tmp_path.iterdir()] == ["file.json.gz"]

    def test_a_download_that_fails_does_not_touch_another_download_to_the_same_path(self, tmp_path: Path) -> None:
        destination = tmp_path / "file.json.gz"
        failures: list[TransportError] = []

        def download_again() -> None:
            try:
                self.client.data_requests.download(REQUEST_ID, FILE_NAME, destination)
            except TransportError as error:
                failures.append(error)

        self.httpx_mock.add_callback(lambda _: httpx.Response(200, stream=TwoHalves(download_again)), url=FILE_URL)
        self.httpx_mock.add_callback(lambda _: httpx.Response(200, stream=BrokenStream()), url=FILE_URL)

        self.client.data_requests.download(REQUEST_ID, FILE_NAME, destination)

        assert len(failures) == 1
        assert destination.read_bytes() == b"first half, second half"
        assert [path.name for path in tmp_path.iterdir()] == ["file.json.gz"]

    def test_a_successful_download_leaves_alone_a_part_file_it_did_not_create(self, tmp_path: Path) -> None:
        self.httpx_mock.add_response(method="GET", url=FILE_URL, content=CONTENT)
        destination = tmp_path / "file.json.gz"
        foreign = tmp_path / "file.json.gz.part"
        foreign.write_bytes(b"someone else's part file")

        self.client.data_requests.download(REQUEST_ID, FILE_NAME, destination)

        assert destination.read_bytes() == CONTENT
        assert foreign.read_bytes() == b"someone else's part file"

    def test_a_path_whose_folder_is_missing_raises_and_leaves_nothing(self, tmp_path: Path) -> None:
        self.httpx_mock.add_response(method="GET", url=FILE_URL, content=CONTENT)

        with pytest.raises(FileNotFoundError):
            self.client.data_requests.download(REQUEST_ID, FILE_NAME, tmp_path / "missing" / "file.json.gz")

        assert not list(tmp_path.iterdir())

    def test_an_unavailable_api_is_retried_before_the_download(self, tmp_path: Path, clock: Clock) -> None:
        self.httpx_mock.add_response(method="GET", url=FILE_URL, status_code=503)
        self.httpx_mock.add_response(method="GET", url=FILE_URL, content=CONTENT)

        self.client.data_requests.download(REQUEST_ID, FILE_NAME, tmp_path / "file.json.gz", max_retries=1)

        assert (tmp_path / "file.json.gz").read_bytes() == CONTENT
        assert clock.sleeps == [0.5]

    def test_the_file_name_keeps_its_folder_and_is_escaped(self, tmp_path: Path) -> None:
        self.httpx_mock.add_response(method="GET", url=f"{FILES_URL}/json/part%201%23a.json.gz", content=CONTENT)

        self.client.data_requests.download(REQUEST_ID, "json/part 1#a.json.gz", tmp_path / "file.json.gz")

        assert (tmp_path / "file.json.gz").read_bytes() == CONTENT

    @pytest.mark.parametrize("file_name", ["", "..", "json/../x", "./x", "/json/x", "json//x"])
    def test_a_file_name_with_an_empty_or_dot_segment_fails_without_a_request(
        self, tmp_path: Path, file_name: str
    ) -> None:
        with pytest.raises(ValueError, match="file_name"):
            self.client.data_requests.download(REQUEST_ID, file_name, tmp_path / "file.json.gz")

        assert not self.httpx_mock.get_requests()


class TestPartFileCleanup:
    client: Coresignal
    httpx_mock: HTTPXMock
    tmp_path: Path
    monkeypatch: pytest.MonkeyPatch

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.client = client
        self.httpx_mock = httpx_mock
        self.tmp_path = tmp_path
        self.monkeypatch = monkeypatch

    def test_a_part_file_that_cannot_be_removed_does_not_hide_the_error_of_the_download(self) -> None:
        self.httpx_mock.add_callback(lambda _: httpx.Response(200, stream=BrokenStream()), url=FILE_URL)
        removed: list[Path] = []
        self.monkeypatch.setattr(Path, "unlink", refusing_removal(removed))

        with pytest.raises(TransportError, match=CONNECTION_RESET):
            self.client.data_requests.download(REQUEST_ID, FILE_NAME, self.tmp_path / "file.json.gz")

        assert [path.suffix for path in removed] == [".part"]
        assert list(self.tmp_path.iterdir()) == removed

    def test_a_rename_that_fails_keeps_its_error_when_the_part_file_cannot_be_removed(self) -> None:
        self.httpx_mock.add_response(method="GET", url=FILE_URL, content=CONTENT)

        def fail_to_rename(_: Path, __: Path) -> Path:
            raise PermissionError(RENAME_REFUSED)

        removed: list[Path] = []
        self.monkeypatch.setattr(Path, "replace", fail_to_rename)
        self.monkeypatch.setattr(Path, "unlink", refusing_removal(removed))

        with pytest.raises(PermissionError, match=RENAME_REFUSED):
            self.client.data_requests.download(REQUEST_ID, FILE_NAME, self.tmp_path / "file.json.gz")

        assert [path.suffix for path in removed] == [".part"]
        assert list(self.tmp_path.iterdir()) == removed

    def test_a_part_file_that_cannot_be_closed_does_not_hide_the_error_of_the_download(self) -> None:
        self.httpx_mock.add_callback(lambda _: httpx.Response(200, stream=BrokenStream()), url=FILE_URL)
        self.monkeypatch.setattr(Path, "open", open_on_a_full_disk)

        with pytest.raises(TransportError, match=CONNECTION_RESET):
            self.client.data_requests.download(REQUEST_ID, FILE_NAME, self.tmp_path / "file.json.gz")

        assert not list(self.tmp_path.iterdir())

    def test_a_part_file_that_cannot_be_closed_after_a_full_download_raises_its_error(self) -> None:
        self.httpx_mock.add_response(method="GET", url=FILE_URL, content=CONTENT)
        self.monkeypatch.setattr(Path, "open", open_on_a_full_disk)

        with pytest.raises(OSError, match=DISK_FULL):
            self.client.data_requests.download(REQUEST_ID, FILE_NAME, self.tmp_path / "file.json.gz")

        assert not list(self.tmp_path.iterdir())
