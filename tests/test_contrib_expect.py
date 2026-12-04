import json

import pytest
from statemachine.contrib.expect import difference
from statemachine.contrib.play import main
from statemachine.exceptions import TransitionNotAllowed

from .test_contrib_play import Gate


def replay(tmp_path, capsys, rows):
    path = tmp_path / "expect.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
    status = main([f"{Gate.__module__}.Gate", "--expect", str(path)])
    return status, json.loads(capsys.readouterr().out)


def test_partial_expectations_for_success_and_refusal(tmp_path, capsys):
    start = {"status": "start", "world": {"switch_on": False}}
    assert replay(tmp_path, capsys, [start]) == (0, {"status": "matched", "events": 0})
    status, result = replay(
        tmp_path, capsys, [start, {"status": "refused", "event": "unlock", "states": ["closed"]}]
    )
    assert (status, result) == (0, {"status": "matched", "events": 1})
    status, result = replay(
        tmp_path,
        capsys,
        [
            start,
            {"status": "sent", "event": "set_switch", "world": {"switch_on": True}},
            {"status": "sent", "event": "unlock", "enabled": []},
        ],
    )
    assert (status, result) == (0, {"status": "matched", "events": 2})


def test_report_first_real_disagreement_and_observed_choices(tmp_path, capsys):
    status, result = replay(
        tmp_path,
        capsys,
        [
            {"status": "start"},
            {"status": "sent", "event": "unlock"},
            {"status": "refused", "event": "typo"},
        ],
    )
    assert status == 1
    assert result == {
        "status": "mismatch",
        "step": 1,
        "path": ["status"],
        "expected": "sent",
        "actual": "refused",
        "history": ["unlock"],
        "observation": {
            "status": "refused",
            "event": "unlock",
            "states": ["closed"],
            "enabled": ["set_switch"],
            "world": {"switch_on": False},
        },
    }
    status, result = replay(
        tmp_path, capsys, [{"status": "start"}, {"status": "refused", "event": "typo"}]
    )
    assert status == 1
    assert result["undeclared_event"] == "typo"
    status, result = replay(tmp_path, capsys, [{"status": "start", "world": {"switch_on": True}}])
    assert status == 1
    assert result["step"] == 0
    assert result["path"] == ["world", "switch_on"]


def test_expected_dispatch_refusal_uses_post_dispatch_observation(tmp_path, capsys, monkeypatch):
    def refuse(chart, event):
        raise TransitionNotAllowed(getattr(chart, event), chart.configuration)

    monkeypatch.setattr(Gate, "send", refuse)
    status, _ = replay(
        tmp_path,
        capsys,
        [
            {"status": "start"},
            {"status": "refused", "event": "set_switch", "world": {"switch_on": False}},
        ],
    )
    assert status == 0


def test_missing_and_mistyped_world_facts():
    assert difference({"items": [True]}, {"items": [1]}) is not None
    assert (
        difference({"items": [{"id": "a", "count": 1}]}, {"items": [{"count": 1, "id": "a"}]})
        is None
    )
    assert difference({"world": {"slot": "empty"}}, {"world": {}}) == {
        "path": ("world", "slot"),
        "expected": "empty",
        "missing": True,
    }
    assert difference({"world": {"count": 1}}, {"world": {"count": True}}) == {
        "path": ("world", "count"),
        "expected": 1,
        "actual": True,
    }


@pytest.mark.parametrize(
    "contents",
    [
        "",
        "{}",
        "null",
        '{"status":"start","event":"x"}',
        '{"status":"start","extra":0}',
        "{",
        '{"status":"start"}\n{}',
        '{"status":"start"}\n{"status":"sent","event":0}',
        '{"status":"start"}\n{"status":"sent","event":""}',
        '{"status":"start"}\n{"status":"refused","event":"unlock"}\n{"status":"sent","event":"set_switch"}',
    ],
)
def test_bad_expectations_are_input_errors(tmp_path, contents):
    path = tmp_path / "bad.jsonl"
    path.write_text(contents, encoding="utf-8")
    with pytest.raises(SystemExit) as failure:
        main([f"{Gate.__module__}.Gate", "--expect", str(path)])
    assert failure.value.code == 2


def test_conflicting_event_sources_and_missing_file(tmp_path):
    path = str(tmp_path / "absent.jsonl")
    for args in [["--expect", path], ["set_switch", "--expect", path]]:
        with pytest.raises(SystemExit) as failure:
            main([f"{Gate.__module__}.Gate", *args])
        assert failure.value.code == 2
