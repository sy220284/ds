"""Offline source index for the refined visual reference atlas."""

from __future__ import annotations

import argparse
from collections import Counter
from importlib import resources
import json


STATES = ("indexed", "related_rules", "reusable_card")
KINDS = ("single", "diagram", "practice")


def atlas_coverage(
    *, state: str | None = None, kind: str | None = None, page: int | None = None,
    include_entries: bool = True,
) -> dict:
    """Return atlas provenance, whole-index totals, and optional filtered rows."""
    if state is not None and state not in STATES:
        raise ValueError(f"unknown coverage state: {state}")
    if kind is not None and kind not in KINDS:
        raise ValueError(f"unknown entry kind: {kind}")
    data = json.loads(
        resources.files("ds.asset_data").joinpath("atlas_coverage.json").read_text(encoding="utf-8")
    )
    source, rows = data["source"], data["entries"]
    if page is not None and (type(page) is not int or not 1 <= page <= source["pages"]):
        raise ValueError(f"PDF page must be between 1 and {source['pages']}")
    states = Counter(row["state"] for row in rows)
    kinds = Counter(row["kind"] for row in rows)
    filtered = [
        row for row in rows
        if (state is None or row["state"] == state)
        and (kind is None or row["kind"] == kind)
        and (page is None or row["page"] == page)
    ]
    result = {
        "source": source,
        "total": len(rows),
        "by_kind": {key: kinds[key] for key in KINDS},
        "by_state": {key: states[key] for key in STATES},
        "matched": len(filtered),
    }
    if include_entries:
        result["entries"] = filtered
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", choices=STATES)
    parser.add_argument("--kind", choices=KINDS)
    parser.add_argument("--page", type=int)
    parser.add_argument("--summary", action="store_true", help="omit entry rows")
    args = parser.parse_args()
    try:
        out = atlas_coverage(
            state=args.state, kind=args.kind, page=args.page, include_entries=not args.summary
        )
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
