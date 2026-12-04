"""Play a sequence of parameterless events on a synchronous, locally defined chart."""

import argparse
import json
import sys
from collections.abc import Iterator
from collections.abc import Sequence
from contextlib import redirect_stdout
from importlib import import_module
from pathlib import Path
from typing import Any

from statemachine import StateChart
from statemachine.exceptions import TransitionNotAllowed

from .expect import difference
from .expect import read_expectations


def _observation(chart: StateChart) -> dict[str, Any]:
    row: dict[str, Any] = {
        "states": [state.id for state in chart.configuration],
        "enabled": sorted(event.id for event in chart.enabled_events()),
    }
    snapshot = getattr(chart, "snapshot", None)
    if snapshot is not None:
        row["world"] = snapshot()
    return row


def _trace(chart: StateChart, events: Sequence[str]) -> Iterator[dict[str, Any]]:
    current = _observation(chart)
    yield {"status": "start", **current}
    for event in events:
        if event not in current["enabled"]:
            yield {"status": "refused", "event": event, **current}
            return
        try:
            chart.send(event)
        except TransitionNotAllowed:
            yield {"status": "refused", "event": event, **_observation(chart)}
            return
        current = _observation(chart)
        yield {"status": "sent", "event": event, **current}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("factory", help="Dotted path to a chart class or zero-argument factory")
    parser.add_argument("events", metavar="event", nargs="*")
    parser.add_argument(
        "--expect", type=Path, help="Check a designer's expected trace (JSON lines)"
    )
    args = parser.parse_args(argv)
    expected = None
    if args.expect is not None:
        if args.events:
            parser.error("--expect supplies the events; omit positional events")
        try:
            expected = read_expectations(args.expect)
        except (ValueError, OSError) as error:
            parser.error(str(error))
        args.events = [row["event"] for row in expected[1:]]
    module_name, factory = args.factory.rsplit(".", 1)
    output = sys.stdout
    # Chart callbacks may print. Keep stdout usable as a JSON-lines trace.
    with redirect_stdout(sys.stderr):
        chart = getattr(import_module(module_name), factory)()
        declared = {event.id for event in chart.events} if expected is not None else set()
        for step, observed in enumerate(_trace(chart, args.events)):
            if expected is None:
                print(json.dumps(observed), file=output)
                if observed["status"] == "refused":
                    return 1
            else:
                if step and observed["event"] not in declared:
                    print(
                        json.dumps(
                            {
                                "status": "mismatch",
                                "step": step,
                                "undeclared_event": observed["event"],
                                "history": args.events[:step],
                                "observation": observed,
                            }
                        ),
                        file=output,
                    )
                    return 1
                mismatch = difference(expected[step], observed)
                if mismatch is not None:
                    print(
                        json.dumps(
                            {
                                "status": "mismatch",
                                "step": step,
                                **mismatch,
                                "history": args.events[:step],
                                "observation": observed,
                            }
                        ),
                        file=output,
                    )
                    return 1
        if expected is not None:
            print(json.dumps({"status": "matched", "events": len(args.events)}), file=output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
