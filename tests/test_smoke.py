import gzip
import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from coresignal import Coresignal

CONNECTION = ("CORESIGNAL_SMOKE_BASE_URL", "CORESIGNAL_SMOKE_API_KEY")

pytestmark = pytest.mark.smoke


def needs(record_id: str) -> pytest.MarkDecorator:
    missing = [name for name in (*CONNECTION, record_id) if not os.environ.get(name)]
    return pytest.mark.skipif(bool(missing), reason=f"set {', '.join(missing)} to run")


@pytest.fixture(name="client")
def fixture_client() -> Iterator[Coresignal]:
    with Coresignal(
        api_key=os.environ["CORESIGNAL_SMOKE_API_KEY"], base_url=os.environ["CORESIGNAL_SMOKE_BASE_URL"]
    ) as client:
        yield client


class TestSmoke:
    client: Coresignal

    @pytest.fixture(autouse=True)
    def setup(self, client: Coresignal) -> None:
        self.client = client

    @needs("CORESIGNAL_SMOKE_COMPANY_ID")
    def test_collect_a_known_company(self) -> None:
        company_id = int(os.environ["CORESIGNAL_SMOKE_COMPANY_ID"])

        result = self.client.company_multi_source.collect(company_id, fields=["id", "company_name"])

        assert result.status_code == 200
        assert result.data["id"] == company_id
        assert result.credits_remaining is not None

    @needs("CORESIGNAL_SMOKE_EMPLOYEE_ID")
    def test_collect_a_known_employee(self) -> None:
        employee_id = int(os.environ["CORESIGNAL_SMOKE_EMPLOYEE_ID"])

        result = self.client.employee_multi_source.collect(employee_id, fields=["id", "full_name"])

        assert result.status_code == 200
        assert result.data["id"] == employee_id
        assert result.credits_remaining is not None

    @needs("CORESIGNAL_SMOKE_JOB_ID")
    def test_collect_a_known_job(self) -> None:
        job_id = int(os.environ["CORESIGNAL_SMOKE_JOB_ID"])

        result = self.client.job_multi_source.collect(job_id, fields=["id", "title"])

        assert result.status_code == 200
        assert result.data["id"] == job_id
        assert result.credits_remaining is not None

    @needs("CORESIGNAL_SMOKE_BULK_COMPANY_ID")
    def test_bulk_collect_a_known_company(self, tmp_path: Path) -> None:
        company_id = int(os.environ["CORESIGNAL_SMOKE_BULK_COMPANY_ID"])

        started = self.client.company_multi_source.bulk_collect_ids([company_id])
        request_id = started.data["request_id"]
        file_names = self.client.data_requests.wait_for_files(request_id, max_wait=600)
        destinations = [tmp_path / f"{index}.json.gz" for index in range(len(file_names))]
        for file_name, destination in zip(file_names, destinations, strict=True):
            self.client.data_requests.download(request_id, file_name, destination)

        assert started.status_code == 201
        assert any(str(company_id) in gzip.decompress(path.read_bytes()).decode() for path in destinations)
