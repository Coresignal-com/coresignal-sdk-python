"""Enrich a CSV file of company websites: look up each website and write a new CSV file with the company's data.

Set your API key in the ``CORESIGNAL_API_KEY`` environment variable, then run::

    python csv_enrichment.py websites.csv enriched.csv

The input file needs a ``website`` column; a file saved by Excel as CSV UTF-8 works too. The output file keeps every
input column and adds the columns in ``ADDED_COLUMNS``. Each different website is one ``enrich`` request for the Core
Company Data bundle, which holds those columns: a company found costs 10 credits, and a website that matches no company
costs nothing (https://docs.coresignal.com/pricing). A website on several rows is looked up once. When a company is
found, its data fills those columns, replacing any value the input had in them. A row keeps its input values and gets no
company data when it has no website, when its website matches no company or more than one, or when the API does not
accept it.

Any other error, such as running out of credits, stops the lookups: the script still writes every row, prints the row
where it stopped and exits with status 1. From that row on, a row gets company data only when its website was found
before the stop. A rerun pays again for the rows already enriched, so run it on the rows from that one on.
"""

import argparse
import csv
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from coresignal import APIStatusError, Coresignal, CoresignalError, NotFoundError, RequestValidationError

ADDED_COLUMNS = ("company_name", "industry", "hq_country", "employees_count")
MORE_THAN_ONE_COMPANY = 409


def skips_row(error: CoresignalError) -> bool:
    """Tell whether an error concerns only its row, so the script goes on with the next one.

    Args:
        error: The error of an ``enrich`` request.

    Returns:
        Whether the website matched no company or more than one, or the API did not accept it.
    """
    return isinstance(error, NotFoundError | RequestValidationError) or (
        isinstance(error, APIStatusError) and error.status_code == MORE_THAN_ONE_COMPANY
    )


def read_input(path: str) -> tuple[list[dict[str, str]], list[str]]:
    """Read the input CSV file.

    Args:
        path: The input file.

    Returns:
        Its rows, and the names of its columns.
    """
    with Path(path).open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        return list(reader), list(reader.fieldnames or [])


def enrich_rows(
    client: Coresignal, rows: list[dict[str, str]], writer: "csv.DictWriter[str]"
) -> tuple[int, str | None]:
    """Look up the website of each row and write the row with the company's data.

    Args:
        client: The Coresignal client.
        rows: The rows of the input file.
        writer: The writer of the output file.

    Returns:
        How many rows got company data, and why the lookups stopped, or ``None`` when they did not.
    """
    found = 0
    looked_up: dict[str, dict[str, Any]] = {}
    stopped: str | None = None
    for number, row in enumerate(rows, start=1):
        website = (row["website"] or "").strip()
        if website and stopped is None and website not in looked_up:
            try:
                looked_up[website] = dict(
                    client.company_multi_source.enrich(
                        website=website, fields=ADDED_COLUMNS, bundle=["core_company_data"]
                    ).data
                )
            except CoresignalError as error:
                if not skips_row(error):
                    stopped = f"The lookups stopped at row {number} of {len(rows)}, {website}: {error}"
                else:
                    looked_up[website] = {}
        company = looked_up.get(website, {}) if website else {}
        if company:
            found += 1
        writer.writerow(row | {column: company.get(column) for column in ADDED_COLUMNS} if company else row)
    return found, stopped


def main(argv: Sequence[str] | None = None) -> int:
    """Read the input file, enrich each row and write the output file.

    Args:
        argv: The command-line arguments, without the program name. ``sys.argv`` when omitted.

    Returns:
        The exit status: 0 when every row was looked up, 1 when an error stopped the lookups.
    """
    parser = argparse.ArgumentParser(description="Add company data to a CSV file of company websites.")
    parser.add_argument("input", help="the CSV file to read, with a website column")
    parser.add_argument("output", help="the CSV file to write")
    args = parser.parse_args(argv)

    rows, columns = read_input(args.input)
    if "website" not in columns:
        parser.error(f"{args.input} has no website column")
    columns += [column for column in ADDED_COLUMNS if column not in columns]

    with Coresignal() as client, Path(args.output).open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        found, stopped = enrich_rows(client, rows, writer)

    print(f"Found {found} of {len(rows)} companies. Wrote {args.output}.")
    if stopped is not None:
        print(stopped, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
