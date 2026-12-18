"""Export companies with Bulk Collect: run an Elasticsearch DSL query and save every record as one JSON line.

Set your API key in the ``CORESIGNAL_API_KEY`` environment variable, write the query to a file, such as
``{"match": {"company_name": "Example"}}`` in ``query.json``, then run::

    python bulk_export.py query.json companies.jsonl --limit 1000

The script starts a Bulk Collect request, waits until its files are ready, downloads them and writes each record to the
output file as it reads it, so the records never have to fit in memory together. A query that matches no company leaves
the output file empty. Bulk Collect charges each company it delivers like a full ``collect``, 20 credits, so the default
100 companies cost at most 2,000 credits (https://docs.coresignal.com/pricing). A request can deliver up to 10,000
companies.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from coresignal import Coresignal, NoRecordsError


def main(argv: Sequence[str] | None = None) -> int:
    """Start the Bulk Collect request and write its records.

    Args:
        argv: The command-line arguments, without the program name. ``sys.argv`` when omitted.

    Returns:
        The exit status, 0.
    """
    parser = argparse.ArgumentParser(description="Save the records of a Bulk Collect by query as JSON lines.")
    parser.add_argument("query", help="a JSON file with the Elasticsearch DSL query")
    parser.add_argument("output", help="the JSON lines file to write")
    parser.add_argument(
        "--limit",
        type=int,
        default=100,
        help="the most companies to collect, 100 by default and up to 10,000, 20 credits each",
    )
    args = parser.parse_args(argv)

    query = json.loads(Path(args.query).read_text(encoding="utf-8"))
    count = 0
    with Coresignal() as client, Path(args.output).open("w", encoding="utf-8") as target:
        try:
            for company in client.company_multi_source.iter_bulk_collect_es_dsl(query, limit=args.limit):
                target.write(json.dumps(company, ensure_ascii=False) + "\n")
                count += 1
        except NoRecordsError:
            print("The query matched no companies.")
            return 0

    print(f"Wrote {count} companies to {args.output}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
