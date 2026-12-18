import csv
import gzip
import json
import runpy
import sys
from pathlib import Path

import pytest
from pytest_httpx import HTTPXMock

from coresignal import NotFoundError

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
API = "https://api.coresignal.com/cdapi/v2"
REQUEST_ID = "433869ec-0a98-4dcd-9b13-db4df58260f5"
FILE_NAME = "json/part-0001-example.json.gz"
OTHER_FILE = "json/part-0002-example.json.gz"
LIST_FIELDS = (
    "fields=id&fields=company_name&fields=website&fields=industry&fields=hq_country&fields=employees_count"
    "&bundle=core_company_data"
)
ENRICH_FIELDS = "fields=company_name&fields=industry&fields=hq_country&fields=employees_count&bundle=core_company_data"
COMPANIES = [
    {
        "id": 12345,
        "company_name": "Example Inc",
        "website": "https://www.example.com",
        "industry": "Software Development",
        "hq_country": "United States",
        "employees_count": 120,
    },
    {
        "id": 12346,
        "company_name": "Example Labs",
        "website": "https://www.example.org",
        "industry": "Software Development",
        "hq_country": "United States",
        "employees_count": None,
    },
]
EMPTY_COMPANY = {"company_name": "", "industry": "", "hq_country": "", "employees_count": ""}
BULK_QUERY = {"match": {"industry": "Software Development"}}
ACME = {"company_name": "Example Inc", "industry": "Software Development", "hq_country": "United States"}


def run_example(name: str, *args: str) -> object:
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("CORESIGNAL_API_KEY", "test-key")
        patch.setattr(sys, "argv", [name, *args])
        with pytest.raises(SystemExit) as exit_info:
            runpy.run_path(str(EXAMPLES / name), run_name="__main__")
    return exit_info.value.code


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


class ExampleCase:
    httpx_mock: HTTPXMock
    tmp_path: Path

    @pytest.fixture(autouse=True)
    def setup(self, httpx_mock: HTTPXMock, tmp_path: Path) -> None:
        self.httpx_mock = httpx_mock
        self.tmp_path = tmp_path


class TestListBuilding(ExampleCase):
    def test_writes_the_collected_companies_to_a_csv_file(self) -> None:
        self.httpx_mock.add_response(
            method="POST",
            url=f"{API}/company_multi_source/search/filter?items_per_page=2&sort=id",
            match_json={"hq_country_iso2": "US", "industry": "Software Development"},
            json=[12345, 12346],
            headers={"x-total-results": "2"},
        )
        for company in COMPANIES:
            self.httpx_mock.add_response(
                url=f"{API}/company_multi_source/collect/{company['id']}?{LIST_FIELDS}", json=company
            )
        output = self.tmp_path / "companies.csv"

        status = run_example(
            "list_building.py",
            str(output),
            "--country",
            "US",
            "--industry",
            "Software Development",
            "--max-records",
            "2",
        )

        assert status == 0
        assert read_csv(output) == [
            {
                "id": "12345",
                "company_name": "Example Inc",
                "website": "https://www.example.com",
                "industry": "Software Development",
                "hq_country": "United States",
                "employees_count": "120",
            },
            {
                "id": "12346",
                "company_name": "Example Labs",
                "website": "https://www.example.org",
                "industry": "Software Development",
                "hq_country": "United States",
                "employees_count": "",
            },
        ]

    def test_a_run_stopped_by_an_error_keeps_what_it_collected_and_exits_with_1(self) -> None:
        self.httpx_mock.add_response(
            method="POST", url=f"{API}/company_multi_source/search/filter?items_per_page=2&sort=id", json=[12345, 12346]
        )
        self.httpx_mock.add_response(url=f"{API}/company_multi_source/collect/12345?{LIST_FIELDS}", json=COMPANIES[0])
        self.httpx_mock.add_response(
            url=f"{API}/company_multi_source/collect/12346?{LIST_FIELDS}",
            status_code=402,
            json={"detail": "Insufficient credits"},
        )
        output = self.tmp_path / "companies.csv"

        status = run_example("list_building.py", str(output), "--country", "US", "--max-records", "2")

        assert status == 1
        assert [row["id"] for row in read_csv(output)] == ["12345"]

    def test_a_resume_file_lets_the_next_run_carry_on_where_the_last_one_stopped(self) -> None:
        self.httpx_mock.add_response(
            method="POST", url=f"{API}/company_multi_source/search/filter?items_per_page=2&sort=id", json=[12345, 12346]
        )
        self.httpx_mock.add_response(url=f"{API}/company_multi_source/collect/12345?{LIST_FIELDS}", json=COMPANIES[0])
        self.httpx_mock.add_response(
            url=f"{API}/company_multi_source/collect/12346?{LIST_FIELDS}",
            status_code=402,
            json={"detail": "Insufficient credits"},
        )
        self.httpx_mock.add_response(url=f"{API}/company_multi_source/collect/12346?{LIST_FIELDS}", json=COMPANIES[1])
        output = self.tmp_path / "companies.csv"
        resume_file = self.tmp_path / "resume.json"
        args = (str(output), "--country", "US", "--max-records", "2", "--resume-file", str(resume_file))

        first = run_example("list_building.py", *args)
        saved = json.loads(resume_file.read_text(encoding="utf-8"))
        second = run_example("list_building.py", *args)

        assert (first, second) == (1, 0)
        assert saved["pending"] == [12346]
        assert [row["id"] for row in read_csv(output)] == ["12345", "12346"]
        assert not resume_file.exists()
        assert len(self.httpx_mock.get_requests()) == 4


class TestCsvEnrichment(ExampleCase):
    def enriches(self, website: str, status_code: int = 200, body: object = None) -> None:
        self.httpx_mock.add_response(
            url=f"{API}/company_multi_source/enrich?website={website}&{ENRICH_FIELDS}",
            status_code=status_code,
            json=COMPANIES[0] if body is None else body,
        )

    def test_adds_the_company_data_to_each_row_and_keeps_its_columns(self) -> None:
        source = self.tmp_path / "websites.csv"
        source.write_text("account,website\nAcme,example.com\nNobody,example.net\nBlank,\n", encoding="utf-8")
        self.enriches("example.com")
        self.enriches("example.net", 404, {"detail": "Company not found"})
        output = self.tmp_path / "enriched.csv"

        status = run_example("csv_enrichment.py", str(source), str(output))

        assert status == 0
        assert read_csv(output) == [
            {"account": "Acme", "website": "example.com", **ACME, "employees_count": "120"},
            {"account": "Nobody", "website": "example.net", **EMPTY_COMPANY},
            {"account": "Blank", "website": "", **EMPTY_COMPANY},
        ]

    def test_a_row_without_a_match_keeps_its_own_value_in_a_column_the_recipe_adds(self) -> None:
        source = self.tmp_path / "websites.csv"
        source.write_text("website,industry\nexample.com,Retail\nexample.net,Retail\n", encoding="utf-8")
        self.enriches("example.com")
        self.enriches("example.net", 404, {"detail": "Company not found"})
        output = self.tmp_path / "enriched.csv"

        status = run_example("csv_enrichment.py", str(source), str(output))

        assert status == 0
        assert read_csv(output) == [
            {"website": "example.com", **ACME, "employees_count": "120"},
            {"website": "example.net", **EMPTY_COMPANY, "industry": "Retail"},
        ]

    @pytest.mark.parametrize(
        ("status_code", "detail"), [(409, "More than one company has been found"), (422, "Invalid website")]
    )
    def test_a_website_the_api_cannot_match_to_one_company_leaves_its_row_empty_and_the_run_goes_on(
        self, status_code: int, detail: str
    ) -> None:
        source = self.tmp_path / "websites.csv"
        source.write_text("website\nN/A\nexample.com\n", encoding="utf-8")
        self.enriches("N%2FA", status_code, {"detail": detail})
        self.enriches("example.com")
        output = self.tmp_path / "enriched.csv"

        status = run_example("csv_enrichment.py", str(source), str(output))

        assert status == 0
        assert read_csv(output) == [
            {"website": "N/A", **EMPTY_COMPANY},
            {"website": "example.com", **ACME, "employees_count": "120"},
        ]

    def test_an_error_about_the_account_stops_the_lookups_and_still_writes_every_row(self) -> None:
        source = self.tmp_path / "websites.csv"
        source.write_text("account,website\nAcme,example.com\nOther,example.org\n", encoding="utf-8")
        self.enriches("example.com", 402, {"detail": "Insufficient credits"})
        output = self.tmp_path / "enriched.csv"

        status = run_example("csv_enrichment.py", str(source), str(output))

        assert status == 1
        assert len(self.httpx_mock.get_requests()) == 1
        assert read_csv(output) == [
            {"account": "Acme", "website": "example.com", **EMPTY_COMPANY},
            {"account": "Other", "website": "example.org", **EMPTY_COMPANY},
        ]

    def test_a_website_on_several_rows_is_looked_up_once(self) -> None:
        source = self.tmp_path / "websites.csv"
        source.write_text("website\nexample.com\n example.com\nexample.net\nexample.net\n", encoding="utf-8")
        self.enriches("example.com")
        self.enriches("example.net", 404, {"detail": "Company not found"})
        output = self.tmp_path / "enriched.csv"

        status = run_example("csv_enrichment.py", str(source), str(output))

        assert status == 0
        assert len(self.httpx_mock.get_requests()) == 2
        assert [row["company_name"] for row in read_csv(output)] == ["Example Inc", "Example Inc", "", ""]

    def test_reads_a_file_saved_by_excel_and_keeps_rows_with_more_or_fewer_cells(self) -> None:
        source = self.tmp_path / "websites.csv"
        source.write_bytes("\ufeffwebsite,account\nexample.com,Acme,extra\nexample.org\n".encode())
        self.enriches("example.com")
        self.enriches("example.org", 404, {"detail": "Company not found"})
        output = self.tmp_path / "enriched.csv"

        status = run_example("csv_enrichment.py", str(source), str(output))

        assert status == 0
        assert read_csv(output) == [
            {"website": "example.com", "account": "Acme", **ACME, "employees_count": "120"},
            {"website": "example.org", "account": "", **EMPTY_COMPANY},
        ]

    def test_a_file_without_a_website_column_is_refused_before_any_request(self) -> None:
        source = self.tmp_path / "accounts.csv"
        source.write_text("account,domain\nAcme,example.com\n", encoding="utf-8")

        status = run_example("csv_enrichment.py", str(source), str(self.tmp_path / "enriched.csv"))

        assert status == 2
        assert not self.httpx_mock.get_requests()


class TestBulkExport(ExampleCase):
    def started(self, limit: int = 2) -> Path:
        query_file = self.tmp_path / "query.json"
        query_file.write_text(json.dumps(BULK_QUERY), encoding="utf-8")
        self.httpx_mock.add_response(
            method="POST",
            url=f"{API}/data_requests/company_multi_source/es_dsl",
            status_code=201,
            match_json={"es_dsl_query": {"query": BULK_QUERY}, "limit": limit},
            json={"request_id": REQUEST_ID},
        )
        return query_file

    def test_saves_every_record_as_one_json_line(self) -> None:
        query_file = self.started()
        self.httpx_mock.add_response(
            url=f"{API}/data_requests/{REQUEST_ID}/files", json={"data_request_files": [FILE_NAME]}
        )
        lines = "".join(json.dumps(company) + "\n" for company in COMPANIES)
        self.httpx_mock.add_response(
            url=f"{API}/data_requests/{REQUEST_ID}/files/{FILE_NAME}", content=gzip.compress(lines.encode())
        )
        output = self.tmp_path / "companies.jsonl"

        status = run_example("bulk_export.py", str(query_file), str(output), "--limit", "2")

        assert status == 0
        assert [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()] == COMPANIES

    def test_a_file_missing_after_some_records_were_written_stops_the_run(self) -> None:
        query_file = self.started()
        self.httpx_mock.add_response(
            url=f"{API}/data_requests/{REQUEST_ID}/files", json={"data_request_files": [FILE_NAME, OTHER_FILE]}
        )
        first = json.dumps(COMPANIES[0]) + "\n"
        self.httpx_mock.add_response(
            url=f"{API}/data_requests/{REQUEST_ID}/files/{FILE_NAME}", content=gzip.compress(first.encode())
        )
        self.httpx_mock.add_response(
            url=f"{API}/data_requests/{REQUEST_ID}/files/{OTHER_FILE}", status_code=404, json={"detail": "Not found"}
        )
        output = self.tmp_path / "companies.jsonl"

        with pytest.raises(NotFoundError):
            run_example("bulk_export.py", str(query_file), str(output), "--limit", "2")

        assert [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()] == [COMPANIES[0]]

    def test_a_file_missing_before_any_record_was_written_stops_the_run(self) -> None:
        query_file = self.started()
        self.httpx_mock.add_response(
            url=f"{API}/data_requests/{REQUEST_ID}/files", json={"data_request_files": [FILE_NAME]}
        )
        self.httpx_mock.add_response(
            url=f"{API}/data_requests/{REQUEST_ID}/files/{FILE_NAME}", status_code=404, json={"detail": "Not found"}
        )

        with pytest.raises(NotFoundError):
            run_example("bulk_export.py", str(query_file), str(self.tmp_path / "companies.jsonl"), "--limit", "2")

    def test_collects_at_most_100_companies_by_default(self) -> None:
        query_file = self.started(limit=100)
        self.httpx_mock.add_response(
            url=f"{API}/data_requests/{REQUEST_ID}/files", status_code=404, json={"detail": "No records found"}
        )

        status = run_example("bulk_export.py", str(query_file), str(self.tmp_path / "companies.jsonl"))

        assert status == 0

    def test_a_query_that_matches_nothing_leaves_an_empty_file(self) -> None:
        query_file = self.started()
        self.httpx_mock.add_response(
            url=f"{API}/data_requests/{REQUEST_ID}/files", status_code=404, json={"detail": "No records found"}
        )
        output = self.tmp_path / "companies.jsonl"

        status = run_example("bulk_export.py", str(query_file), str(output), "--limit", "2")

        assert status == 0
        assert not output.read_text(encoding="utf-8")
