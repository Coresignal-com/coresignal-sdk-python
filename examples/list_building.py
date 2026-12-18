"""Build a list of companies: search by filters, collect each match and write the list to a CSV file.

Set your API key in the ``CORESIGNAL_API_KEY`` environment variable, then run::

    python list_building.py companies.csv --country US --industry "Software Development" --max-records 100

The file gets one row per company, with the columns in ``COLUMNS``. The search is free. Each company is one ``collect``
request for the Core Company Data bundle, which holds every column of the file and costs 10 credits a company, so the
default 100 companies cost 1,000 credits (https://docs.coresignal.com/pricing). When the run stops early, such as when
the account runs out of credits, the file keeps the companies collected so far and the script exits with status 1.

A plain rerun searches again and pays again for the companies already written. With ``--resume-file``, the script saves
where the run ended to that JSON file, and the next run given the same file carries on from there and adds the next
companies to the output file. The script removes the file once every match was collected.
"""

import argparse
import csv
import dataclasses
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from coresignal import Coresignal, SearchAndCollectResume
from coresignal.types.company_multi_source import MultiSourceCompanyFilters

COLUMNS = ("id", "company_name", "website", "industry", "hq_country", "employees_count")


def read_resume(path: Path | None) -> SearchAndCollectResume | None:
    """Read where an earlier run ended, saved with ``--resume-file``.

    Args:
        path: The resume file, or ``None`` when the run was given none.

    Returns:
        The saved resume, or ``None`` when there is no file to carry on from.
    """
    if path is None or not path.exists():
        return None
    saved = json.loads(path.read_text(encoding="utf-8"))
    return SearchAndCollectResume(**saved | {"pending": tuple(saved["pending"])})


def main(argv: Sequence[str] | None = None) -> int:
    """Search, collect and write the CSV file.

    Args:
        argv: The command-line arguments, without the program name. ``sys.argv`` when omitted.

    Returns:
        The exit status: 0 when the run was not stopped, 1 when an error stopped it.
    """
    parser = argparse.ArgumentParser(description="Build a CSV list of companies from a search by filters.")
    parser.add_argument("output", help="the CSV file to write")
    parser.add_argument("--country", required=True, help="the two-letter code of the headquarters country, such as US")
    parser.add_argument("--industry", help="the industry, such as Software Development")
    parser.add_argument(
        "--max-records", type=int, default=100, help="how many companies to collect, 100 by default, 10 credits each"
    )
    parser.add_argument("--resume-file", help="a JSON file that saves where the run ended, so the next run carries on")
    args = parser.parse_args(argv)

    filters: MultiSourceCompanyFilters = {"hq_country_iso2": args.country}
    if args.industry:
        filters["industry"] = args.industry
    resume_file = Path(args.resume_file) if args.resume_file else None
    resume = read_resume(resume_file)

    with Coresignal() as client:
        result = client.company_multi_source.search_filter_and_collect(
            sort="id",
            max_records=args.max_records,
            fields=list(COLUMNS),
            bundle=["core_company_data"],
            resume=resume,
            **filters,
        )

    output = Path(args.output)
    adding = resume is not None and output.exists()
    with output.open("a" if adding else "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS, extrasaction="ignore")
        if not adding:
            writer.writeheader()
        for company in result.records.values():
            writer.writerow(company)

    if resume_file is not None:
        if result.resume is None:
            resume_file.unlink(missing_ok=True)
        else:
            resume_file.write_text(json.dumps(dataclasses.asdict(result.resume)), encoding="utf-8")

    matched = "" if result.total_results is None else f" The search matched {result.total_results}."
    print(f"Wrote {len(result.records)} companies to {args.output}.{matched}")
    if result.stopped_by is not None:
        print(f"The run stopped early: {result.stopped_by}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
