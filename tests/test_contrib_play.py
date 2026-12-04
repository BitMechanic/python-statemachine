import json

from statemachine.contrib.play import main
from statemachine.exceptions import TransitionNotAllowed

from statemachine import State
from statemachine import StateChart


class Gate(StateChart):
    closed = State(initial=True)
    open = State(final=True)
    set_switch = closed.to.itself()
    unlock = closed.to(open, cond="switch_on")

    def __init__(self):
        self.switch_on = False
        super().__init__()

    def on_set_switch(self):
        self.switch_on = True

    def snapshot(self):
        return {"switch_on": self.switch_on}


def make_gate():
    print("Starting gate")
    return Gate()


def test_factory_exposes_guard_and_self_transition(capsys):
    assert main([f"{__name__}.make_gate", "set_switch", "unlock"]) == 0
    captured = capsys.readouterr()
    assert captured.err.strip() == "Starting gate"
    rows = [json.loads(line) for line in captured.out.splitlines()]
    assert rows == [
        {
            "status": "start",
            "states": ["closed"],
            "enabled": ["set_switch"],
            "world": {"switch_on": False},
        },
        {
            "status": "sent",
            "event": "set_switch",
            "states": ["closed"],
            "enabled": ["set_switch", "unlock"],
            "world": {"switch_on": True},
        },
        {
            "status": "sent",
            "event": "unlock",
            "states": ["open"],
            "enabled": [],
            "world": {"switch_on": True},
        },
    ]


def test_refusal_stops_before_remaining_events(capsys):
    assert main([f"{__name__}.Gate", "unlock", "set_switch"]) == 1
    start, refused = (json.loads(line) for line in capsys.readouterr().out.splitlines())
    assert refused == {**start, "event": "unlock", "status": "refused"}


def test_dispatch_refusal_is_observed(monkeypatch, capsys):
    def refuse(chart, event):
        raise TransitionNotAllowed(getattr(chart, event), chart.configuration)

    monkeypatch.setattr(Gate, "send", refuse)
    monkeypatch.delattr(Gate, "snapshot")
    assert main([f"{__name__}.Gate", "set_switch"]) == 1
    assert json.loads(capsys.readouterr().out.splitlines()[-1]) == {
        "status": "refused",
        "event": "set_switch",
        "states": ["closed"],
        "enabled": ["set_switch"],
    }
