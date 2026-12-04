import pytest
from statemachine.contrib.mechanics import DistinctTargets
from statemachine.contrib.mechanics import SlotWorld
from statemachine.contrib.mechanics import Socket

from statemachine import State
from statemachine import StateChart


def enabled(chart):
    return {event.id for event in chart.enabled_events()}


def test_one_part_across_two_sockets_and_two_parts_at_one_socket():
    class Workshop(StateChart):
        bench = State(initial=True)
        hall = State()
        exit = State(final=True)
        first = Socket(bench, "pin", "clamp", removable=True)
        spare = Socket(bench, "spare", "clamp", removable=True)
        second = Socket(hall, "pin", "console")
        insert = first.install()
        release = first.remove()
        insert_spare = spare.install()
        move = bench.to(hall)
        back = hall.to(bench)
        finish_install = second.install()
        leave = hall.to(exit, cond=second.occupied)

    initial = {"pin": "held", "spare": "held"}
    machine = Workshop(model=SlotWorld(initial))
    assert enabled(machine) == {"insert", "insert_spare", "move"}
    machine.insert()
    assert enabled(machine) == {"release", "move"}
    machine.move()
    assert enabled(machine) == {"back"}
    machine.back()
    machine.release()
    machine.insert_spare()
    machine.move()
    machine.finish_install()
    assert enabled(machine) == {"back", "leave"}
    assert machine.model.parts == {"pin": "console", "spare": "clamp"}
    assert initial == {"pin": "held", "spare": "held"}
    assert enabled(Workshop(model=SlotWorld())) == {"move"}
    assert enabled(Workshop(model=SlotWorld({"pin": "away"}))) == {"move"}

    with pytest.raises(ValueError, match="same socket"):
        SlotWorld({"pin": "clamp", "spare": "clamp"})
    with pytest.raises(ValueError, match="permanent"):
        Workshop.second.remove()
    for part, socket in [("", "clamp"), ("pin", ""), ("pin", "held"), ("pin", "away")]:
        with pytest.raises(ValueError, match="socket ID"):
            Socket(State(), part, socket)


@pytest.mark.parametrize("repeat", [False, True])
@pytest.mark.parametrize("order", [("first", "second"), ("second", "first")])
def test_latches_in_both_orders_and_repeats(repeat, order):
    visits = []

    class Controls(StateChart):
        left = State(initial=True)
        right = State()
        exit = State(final=True)
        group = DistinctTargets(
            "switches",
            {"a": left, "b": right},
            repeat_event=repeat,
            on_complete=lambda model: visits.append(model),
        )
        first = group.actuate("a")
        second = group.actuate("b", cond="can_reach")
        across = left.to(right)
        back = right.to(left)
        finish = left.to(exit, cond=group.complete) | right.to(exit, cond=group.complete)
        can_reach = True

    chart = Controls(model=SlotWorld())
    for i, event in enumerate(order):
        at_left = chart.current_state_value == "left"
        if at_left != (event == "first"):
            chart.send("across" if at_left else "back")
        if event == "second":
            chart.can_reach = False
            assert event not in enabled(chart)
            chart.can_reach = True
        assert event in enabled(chart)
        chart.send(event)
        assert (event in enabled(chart)) == repeat
        if repeat:
            chart.send(event)
        assert ("finish" in enabled(chart)) == (i == 1)
    assert Controls.group.seen(chart.model) == {"a", "b"}
    assert visits == [chart.model]
    assert not Controls.group.seen(SlotWorld())


def test_single_target_without_completion_callback_and_invalid_bindings():
    class Panel(StateChart):
        run = State(initial=True)
        done = State(final=True)
        group = DistinctTargets("button", {"one": run}, repeat_event=True)
        push = group.actuate("one", cond=[lambda: True])
        finish = run.to(done, cond=group.complete)

    chart = Panel(model=SlotWorld())
    chart.push()
    assert Panel.group.complete(chart.model)
    with pytest.raises(KeyError):
        Panel.group.actuate("absent")
    for name, hosts in [("", {"a": Panel.run}), ("group", {}), ("group", {"": Panel.run})]:
        with pytest.raises(ValueError, match="named target"):
            DistinctTargets(name, hosts, repeat_event=False)
