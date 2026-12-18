import gzip
import json
import tempfile
import time
from collections.abc import Iterable, Iterator

import pytest
from pytest_httpx import HTTPXMock

from coresignal import Coresignal, CoresignalError, NoRecordsError, NotFoundError, PaymentRequiredError, WaitProgress
from coresignal._errors import no_records

BASE_URL = "https://api.example.com"
API = f"{BASE_URL}/cdapi/v2/data_requests"
FIRST = "433869ec-0a98-4dcd-9b13-db4df58260f5"
SECOND = "9a1f2b3c-4d5e-4f60-8a7b-1c2d3e4f5a6b"
THIRD = "5c6d7e8f-9a0b-4c1d-8e2f-3a4b5c6d7e8f"
FILE_NAME = "json/part-1234-example.json.gz"
OTHER_FILE = "json/part-5678-example.json.gz"
QUERY = {"match": {"company_name": "Example"}}
DATASETS = ["company_multi_source", "employee_multi_source", "job_multi_source"]
PER_REQUEST = 10_000
DISK_FULL = "No space left on device"
STOP_WAITING = "stop waiting"


def jsonl(*records: dict[str, object]) -> bytes:
    lines = [json.dumps(record, ensure_ascii=False) for record in records]
    return gzip.compress(("\n".join(lines) + "\n\n").encode())


@pytest.fixture(name="client")
def fixture_client() -> Iterator[Coresignal]:
    with Coresignal(api_key="test-key", base_url=BASE_URL, max_retries=0) as client:
        yield client


class BulkCollectCase:
    client: Coresignal
    httpx_mock: HTTPXMock

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal, httpx_mock: HTTPXMock) -> None:
        self.client = client
        self.httpx_mock = httpx_mock

    def started(self, dataset: str, kind: str, request_id: str, body: dict[str, object] | None = None) -> None:
        self.httpx_mock.add_response(
            method="POST",
            url=f"{API}/{dataset}/{kind}",
            status_code=201,
            json={"request_id": request_id},
            match_json=body,
        )

    def ready(self, request_id: str, files: dict[str, bytes]) -> None:
        self.httpx_mock.add_response(
            method="GET", url=f"{API}/{request_id}/files", json={"data_request_files": list(files)}
        )
        for name, content in files.items():
            self.httpx_mock.add_response(method="GET", url=f"{API}/{request_id}/files/{name}", content=content)

    def sent(self) -> list[str]:
        return [f"{request.method} {request.url.path}" for request in self.httpx_mock.get_requests()]

    def nothing_matched(self, request_id: str) -> None:
        self.httpx_mock.add_response(
            method="GET", url=f"{API}/{request_id}/files", status_code=404, json={"detail": "No records found"}
        )


class TestIterBulkCollect(BulkCollectCase):
    @pytest.mark.parametrize("dataset", DATASETS)
    def test_ids_are_collected_with_one_call(self, dataset: str) -> None:
        self.started(dataset, "ids", FIRST, {"ids": [1, 2]})
        self.ready(FIRST, {FILE_NAME: jsonl({"id": 1}, {"id": 2})})

        records = list(getattr(self.client, dataset).iter_bulk_collect_ids([1, 2]))

        assert records == [{"id": 1}, {"id": 2}]
        assert self.sent() == [
            f"POST /cdapi/v2/data_requests/{dataset}/ids",
            f"GET /cdapi/v2/data_requests/{FIRST}/files",
            f"GET /cdapi/v2/data_requests/{FIRST}/files/{FILE_NAME}",
        ]

    def test_the_records_of_every_file_come_in_order(self) -> None:
        self.started("company_multi_source", "ids", FIRST)
        self.ready(FIRST, {FILE_NAME: jsonl({"id": 1}), OTHER_FILE: jsonl({"id": 2}, {"id": 3})})

        records = list(self.client.company_multi_source.iter_bulk_collect_ids([1, 2, 3]))

        assert records == [{"id": 1}, {"id": 2}, {"id": 3}]

    def test_more_than_10000_ids_are_sent_as_requests_one_after_another(self) -> None:
        ids = list(range(1, PER_REQUEST + 2))
        self.started("job_multi_source", "ids", FIRST, {"ids": ids[:PER_REQUEST]})
        self.ready(FIRST, {FILE_NAME: jsonl({"id": 1})})
        self.started("job_multi_source", "ids", SECOND, {"ids": ids[PER_REQUEST:]})
        self.ready(SECOND, {FILE_NAME: jsonl({"id": PER_REQUEST + 1})})

        records = list(self.client.job_multi_source.iter_bulk_collect_ids(ids))

        assert records == [{"id": 1}, {"id": PER_REQUEST + 1}]
        assert self.sent()[2:4] == [
            f"GET /cdapi/v2/data_requests/{FIRST}/files/{FILE_NAME}",
            "POST /cdapi/v2/data_requests/job_multi_source/ids",
        ]

    def test_leaving_the_loop_early_starts_no_further_request(self) -> None:
        self.started("company_multi_source", "ids", FIRST)
        self.ready(FIRST, {FILE_NAME: jsonl({"id": 1}, {"id": 2})})

        records = self.client.company_multi_source.iter_bulk_collect_ids(range(1, PER_REQUEST + 2))
        first = next(iter(records))

        assert first == {"id": 1}
        assert self.sent().count("POST /cdapi/v2/data_requests/company_multi_source/ids") == 1

    def test_an_id_given_more_than_once_is_collected_once(self) -> None:
        self.started("employee_multi_source", "ids", FIRST, {"ids": [7, 8]})
        self.ready(FIRST, {FILE_NAME: jsonl({"id": 7}, {"id": 8})})

        records = list(self.client.employee_multi_source.iter_bulk_collect_ids([7, 8, 7, "8"]))

        assert records == [{"id": 7}, {"id": 8}]

    def test_no_ids_send_no_request(self) -> None:
        assert not list(self.client.company_multi_source.iter_bulk_collect_ids([]))
        assert not self.httpx_mock.get_requests()

    @pytest.mark.parametrize("dataset", DATASETS)
    def test_a_query_is_collected_with_one_call(self, dataset: str) -> None:
        self.started(dataset, "es_dsl", FIRST, {"es_dsl_query": {"query": QUERY}, "limit": 2})
        self.ready(FIRST, {FILE_NAME: jsonl({"id": 1}, {"id": 2})})

        records = list(getattr(self.client, dataset).iter_bulk_collect_es_dsl(QUERY, limit=2))

        assert records == [{"id": 1}, {"id": 2}]

    def test_a_record_with_a_line_separator_in_its_text_is_one_record(self) -> None:
        self.started("job_multi_source", "ids", FIRST)
        self.ready(FIRST, {FILE_NAME: jsonl({"id": 1, "description": "a\u2028b\u2029c"}, {"id": 2})})

        records = list(self.client.job_multi_source.iter_bulk_collect_ids([1, 2]))

        assert records == [{"id": 1, "description": "a\u2028b\u2029c"}, {"id": 2}]

    def test_a_split_request_that_matched_no_records_is_skipped(self) -> None:
        self.started("company_multi_source", "ids", FIRST)
        self.ready(FIRST, {FILE_NAME: jsonl({"id": 1})})
        self.started("company_multi_source", "ids", SECOND)
        self.nothing_matched(SECOND)
        self.started("company_multi_source", "ids", THIRD)
        self.ready(THIRD, {FILE_NAME: jsonl({"id": 2 * PER_REQUEST + 1})})

        records = list(self.client.company_multi_source.iter_bulk_collect_ids(range(1, 2 * PER_REQUEST + 2)))

        assert records == [{"id": 1}, {"id": 2 * PER_REQUEST + 1}]

    @pytest.mark.parametrize("dataset", DATASETS)
    @pytest.mark.parametrize("kind", ["ids", "es_dsl"])
    def test_on_progress_hears_of_each_check_that_finds_no_files(
        self, dataset: str, kind: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(time, "sleep", lambda _seconds: None)
        self.started(dataset, kind, FIRST)
        self.httpx_mock.add_response(
            method="GET", url=f"{API}/{FIRST}/files", status_code=202, json={"message": "still being prepared"}
        )
        self.ready(FIRST, {FILE_NAME: jsonl({"id": 1})})
        heard: list[WaitProgress] = []
        group = getattr(self.client, dataset)

        if kind == "ids":
            records = list(group.iter_bulk_collect_ids([1], on_progress=heard.append))
        else:
            records = list(group.iter_bulk_collect_es_dsl(QUERY, on_progress=heard.append))

        assert records == [{"id": 1}]
        assert [(progress.request_id, progress.polls) for progress in heard] == [(FIRST, 1)]


class TestIterBulkCollectFailures(BulkCollectCase):
    @pytest.mark.parametrize(
        ("ids", "poll_interval", "max_wait", "refusal"),
        [
            (["x"], 10.0, 1800.0, "Every ID must be"),
            ([1], 0.0, 1800.0, "poll_interval must be"),
            ([1], 10.0, 0.0, "max_wait must be"),
        ],
    )
    def test_what_it_cannot_use_is_refused_before_any_request(
        self, ids: list[int | str], poll_interval: float, max_wait: float, refusal: str
    ) -> None:
        with pytest.raises(ValueError, match=refusal):
            list(
                self.client.company_multi_source.iter_bulk_collect_ids(
                    ids, poll_interval=poll_interval, max_wait=max_wait
                )
            )

        assert not self.httpx_mock.get_requests()

    def test_a_wrapped_query_is_refused_before_any_request(self) -> None:
        with pytest.raises(ValueError, match='top-level "query" key'):
            list(self.client.company_multi_source.iter_bulk_collect_es_dsl({"query": QUERY}))

        assert not self.httpx_mock.get_requests()

    def test_a_later_request_that_fails_raises_after_the_records_before_it(self) -> None:
        self.started("company_multi_source", "ids", FIRST)
        self.ready(FIRST, {FILE_NAME: jsonl({"id": 1})})
        self.httpx_mock.add_response(
            method="POST",
            url=f"{API}/company_multi_source/ids",
            status_code=402,
            json={"detail": "Insufficient credits"},
        )
        records: list[object] = []

        with pytest.raises(PaymentRequiredError):
            records.extend(self.client.company_multi_source.iter_bulk_collect_ids(range(1, PER_REQUEST + 2)))

        assert records == [{"id": 1}]

    def test_a_start_without_a_request_id_is_an_error(self) -> None:
        self.httpx_mock.add_response(method="POST", url=f"{API}/company_multi_source/ids", status_code=201, json={})

        with pytest.raises(CoresignalError, match="request_id"):
            list(self.client.company_multi_source.iter_bulk_collect_ids([1]))

    def test_a_damaged_file_is_an_error(self) -> None:
        self.started("company_multi_source", "ids", FIRST)
        self.ready(FIRST, {FILE_NAME: b"not gzip"})

        with pytest.raises(OSError, match="gzip"):
            list(self.client.company_multi_source.iter_bulk_collect_ids([1]))

    def test_a_404_on_the_first_file_is_a_plain_not_found_error_that_names_the_request(self) -> None:
        self.started("company_multi_source", "ids", FIRST)
        self.httpx_mock.add_response(method="GET", url=f"{API}/{FIRST}/files", json={"data_request_files": [FILE_NAME]})
        self.httpx_mock.add_response(
            method="GET", url=f"{API}/{FIRST}/files/{FILE_NAME}", status_code=404, json={"detail": "Not found"}
        )

        with pytest.raises(NotFoundError) as failed:
            list(self.client.company_multi_source.iter_bulk_collect_ids([1]))

        assert not isinstance(failed.value, NoRecordsError)
        assert any(FIRST in note for note in failed.value.__notes__)

    def test_a_404_on_a_later_file_is_a_plain_not_found_error_after_the_records_before_it(self) -> None:
        self.started("company_multi_source", "es_dsl", FIRST)
        self.httpx_mock.add_response(
            method="GET", url=f"{API}/{FIRST}/files", json={"data_request_files": [FILE_NAME, OTHER_FILE]}
        )
        self.httpx_mock.add_response(method="GET", url=f"{API}/{FIRST}/files/{FILE_NAME}", content=jsonl({"id": 1}))
        self.httpx_mock.add_response(
            method="GET", url=f"{API}/{FIRST}/files/{OTHER_FILE}", status_code=404, json={"detail": "Not found"}
        )
        records: list[object] = []

        with pytest.raises(NotFoundError) as failed:
            records.extend(self.client.company_multi_source.iter_bulk_collect_es_dsl(QUERY))

        assert not isinstance(failed.value, NoRecordsError)
        assert records == [{"id": 1}]

    def test_a_404_on_a_file_of_a_later_split_request_is_not_skipped(self) -> None:
        self.started("company_multi_source", "ids", FIRST)
        self.ready(FIRST, {FILE_NAME: jsonl({"id": 1})})
        self.started("company_multi_source", "ids", SECOND)
        self.httpx_mock.add_response(
            method="GET", url=f"{API}/{SECOND}/files", json={"data_request_files": [FILE_NAME]}
        )
        self.httpx_mock.add_response(
            method="GET", url=f"{API}/{SECOND}/files/{FILE_NAME}", status_code=404, json={"detail": "Not found"}
        )
        records: list[object] = []

        with pytest.raises(NotFoundError) as failed:
            records.extend(self.client.company_multi_source.iter_bulk_collect_ids(range(1, PER_REQUEST + 2)))

        assert not isinstance(failed.value, NoRecordsError)
        assert any(SECOND in note for note in failed.value.__notes__)
        assert records == [{"id": 1}]

    def test_a_temporary_file_that_cannot_be_made_stops_it_before_any_request(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def no_space() -> None:
            raise OSError(DISK_FULL)

        monkeypatch.setattr(tempfile, "TemporaryFile", no_space)

        with pytest.raises(OSError, match=DISK_FULL):
            list(self.client.company_multi_source.iter_bulk_collect_ids([1]))

        assert not self.httpx_mock.get_requests()

    def test_a_start_whose_body_is_not_an_object_is_an_error(self) -> None:
        self.httpx_mock.add_response(
            method="POST", url=f"{API}/company_multi_source/ids", status_code=201, content=b"null"
        )

        with pytest.raises(CoresignalError, match="request_id"):
            list(self.client.company_multi_source.iter_bulk_collect_ids([1]))

    def test_split_requests_that_all_matched_no_records_raise_no_records_error(self) -> None:
        self.started("company_multi_source", "ids", FIRST)
        self.nothing_matched(FIRST)
        self.started("company_multi_source", "ids", SECOND)
        self.nothing_matched(SECOND)

        with pytest.raises(NoRecordsError):
            list(self.client.company_multi_source.iter_bulk_collect_ids(range(1, PER_REQUEST + 2)))

    @pytest.mark.parametrize("dataset", DATASETS)
    @pytest.mark.parametrize("kind", ["ids", "es_dsl"])
    def test_a_request_that_matched_no_records_raises_no_records_error(self, dataset: str, kind: str) -> None:
        self.started(dataset, kind, FIRST)
        self.nothing_matched(FIRST)
        group = getattr(self.client, dataset)
        records = group.iter_bulk_collect_ids([1]) if kind == "ids" else group.iter_bulk_collect_es_dsl(QUERY)

        with pytest.raises(NotFoundError) as failed:
            list(records)

        assert isinstance(failed.value, NoRecordsError)
        assert (failed.value.status_code, failed.value.message, failed.value.attempts) == (404, "No records found", 1)
        assert failed.value.body == {"detail": "No records found"}
        assert not getattr(failed.value, "__notes__", [])
        assert isinstance(failed.value.__cause__, NotFoundError)
        assert not isinstance(failed.value.__cause__, NoRecordsError)
        assert vars(failed.value) == vars(failed.value.__cause__)

    def test_an_error_in_on_progress_is_raised_and_names_the_request(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(time, "sleep", lambda _seconds: None)
        self.started("company_multi_source", "ids", FIRST)
        self.httpx_mock.add_response(
            method="GET", url=f"{API}/{FIRST}/files", status_code=202, json={"message": "still being prepared"}
        )

        def stop(_progress: WaitProgress) -> None:
            raise RuntimeError(STOP_WAITING)

        with pytest.raises(RuntimeError, match=STOP_WAITING) as stopped:
            list(self.client.company_multi_source.iter_bulk_collect_ids([1], on_progress=stop))

        assert any(FIRST in note for note in stopped.value.__notes__)

    @pytest.mark.parametrize("ids", [[1], range(1, PER_REQUEST + 2)], ids=["one request", "split requests"])
    def test_a_not_found_error_from_on_progress_ends_the_collect_instead_of_meaning_no_records(
        self, ids: Iterable[int], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(time, "sleep", lambda _seconds: None)
        self.started("company_multi_source", "ids", FIRST)
        self.httpx_mock.add_response(
            method="GET", url=f"{API}/{FIRST}/files", status_code=202, json={"message": "still being prepared"}
        )
        self.nothing_matched(SECOND)

        def look_up(_progress: WaitProgress) -> None:
            self.client.data_requests.files(SECOND)

        with pytest.raises(NotFoundError) as stopped:
            list(self.client.company_multi_source.iter_bulk_collect_ids(ids, on_progress=look_up))

        assert not isinstance(stopped.value, NoRecordsError)
        assert any(FIRST in note for note in stopped.value.__notes__)
        assert self.sent() == [
            "POST /cdapi/v2/data_requests/company_multi_source/ids",
            f"GET /cdapi/v2/data_requests/{FIRST}/files",
            f"GET /cdapi/v2/data_requests/{SECOND}/files",
        ]

    def test_stopping_with_ctrl_c_while_waiting_names_the_request(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def interrupted(_seconds: float) -> None:
            raise KeyboardInterrupt

        monkeypatch.setattr(time, "sleep", interrupted)
        self.started("company_multi_source", "ids", FIRST)
        self.httpx_mock.add_response(
            method="GET", url=f"{API}/{FIRST}/files", status_code=202, json={"message": "still being prepared"}
        )

        with pytest.raises(KeyboardInterrupt) as stopped:
            list(self.client.company_multi_source.iter_bulk_collect_ids([1]))

        assert any(FIRST in note for note in stopped.value.__notes__)


class TestNoRecordsError:
    def test_it_keeps_every_fact_of_the_404_it_replaces(self) -> None:
        error = NotFoundError(
            "No records found",
            status_code=404,
            body={"detail": "No records found"},
            headers={"content-type": "application/json"},
            attempts=2,
        )
        vars(error)["added_later"] = "kept"

        found = no_records(error)

        assert isinstance(found, NoRecordsError)
        assert found.args == error.args
        assert vars(found) == vars(error)
