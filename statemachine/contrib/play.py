"""Play a sequence of parameterless events on a synchronous, locally defined chart."""

import argparse
import json
import sys
from collections.abc import Sequence
from contextlib import redirect_stdout
from importlib import import_module
from typing import Any

from statemachine import StateChart
from statemachine.exceptions import TransitionNotAllowed


def _observation(chart: StateChart) -> dict[str, Any]:
    row: dict[str, Any] = {
        "states": [state.id for state in chart.configuration],
        "enabled": sorted(event.id for event in chart.enabled_events()),
    }
    snapshot = getattr(chart, "snapshot", None)
    if snapshot is not None:
        row["world"] = snapshot()
    return row


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("factory", help="Dotted path to a chart class or zero-argument factory")
    parser.add_argument("events", metavar="event", nargs="*")
    args = parser.parse_args(argv)
    module_name, factory = args.factory.rsplit(".", 1)
    output = sys.stdout
    # Chart callbacks may print. Keep stdout usable as a JSON-lines trace.
    with redirect_stdout(sys.stderr):
        chart = getattr(import_module(module_name), factory)()
        current = _observation(chart)
        print(json.dumps({"status": "start", **current}), file=output)
        for event in args.events:
            if event not in current["enabled"]:
                print(json.dumps({"status": "refused", "event": event, **current}), file=output)
                return 1
            try:
                chart.send(event)
            except TransitionNotAllowed:
                row = {"status": "refused", "event": event, **_observation(chart)}
                print(json.dumps(row), file=output)
                return 1
            current = _observation(chart)
            print(json.dumps({"status": "sent", "event": event, **current}), file=output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
