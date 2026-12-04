"""Check complete or partial expectations in the play command's JSON-lines format."""

import json
from pathlib import Path
from typing import Any


def read_expectations(path: Path) -> list[dict[str, Any]]:
    rows = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]
    if not rows:
        raise ValueError("Empty expectation file")
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or set(row) - {
            "status",
            "event",
            "states",
            "enabled",
            "world",
        }:
            raise ValueError(f"Invalid expectation fields at step {index}")
        if index == 0:
            if row.get("status") != "start" or "event" in row:
                raise ValueError("Step 0 must describe the start")
        elif (
            row.get("status") not in ("sent", "refused")
            or not isinstance(row.get("event"), str)
            or not row["event"]
        ):
            raise ValueError(f"Expected an event and sent/refused status at step {index}")
        if row["status"] == "refused" and index != len(rows) - 1:
            raise ValueError(f"An expected refusal must end the trace at step {index}")
    return rows


def difference(expected: dict, actual: dict, prefix: tuple[str, ...] = ()) -> dict | None:
    for key, wanted in expected.items():
        path = (*prefix, key)
        if key not in actual:
            return {"path": path, "expected": wanted, "missing": True}
        got = actual[key]
        if isinstance(wanted, dict) and isinstance(got, dict):
            mismatch = difference(wanted, got, path)
            if mismatch is not None:
                return mismatch
        elif (
            type(wanted) is not type(got)
            or wanted != got
            or (
                isinstance(wanted, list)
                and json.dumps(wanted, sort_keys=True) != json.dumps(got, sort_keys=True)
            )
        ):
            return {"path": path, "expected": wanted, "actual": got}
    return None
