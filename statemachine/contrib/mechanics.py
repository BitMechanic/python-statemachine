"""Reusable guarded actions for synchronous charts with a SlotWorld domain model."""

from collections.abc import Callable
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import TypeVar
from typing import cast

from statemachine import State
from statemachine.transition_list import TransitionList

_F = TypeVar("_F", bound=Callable)


def _named(callback: _F, label: str) -> _F:
    # The same bound participant names appear in the generated diagram.
    callback.__name__ = label
    return callback


class SlotWorld:
    def __init__(self, parts: Mapping[str, str] | None = None):
        self.parts = dict(parts or {})
        sockets = [place for place in self.parts.values() if place not in {"held", "away"}]
        if len(sockets) != len(set(sockets)):
            raise ValueError("Two parts start in the same socket")
        self._activated: dict[DistinctTargets, set[str]] = {}


@dataclass(frozen=True)
class Socket:
    """Bind one removable or permanent fitting to a room and a persistent part identity."""

    host: State
    part: str
    socket: str
    removable: bool = False

    def __post_init__(self):
        if not self.part or not self.socket or self.socket in {"held", "away"}:
            raise ValueError("A fitting needs a part ID and its own socket ID")

    @property
    def occupied(self) -> Callable[[SlotWorld], bool]:
        def check(model: SlotWorld) -> bool:
            return model.parts.get(self.part) == self.socket

        return _named(check, f"{self.part}_in_{self.socket}")

    def install(self) -> TransitionList:
        def available(model: SlotWorld) -> bool:
            return model.parts.get(self.part) == "held" and self.socket not in model.parts.values()

        def put(model: SlotWorld) -> None:
            model.parts[self.part] = self.socket

        return cast(
            TransitionList,
            self.host.to.itself(
                internal=True,
                cond=_named(available, f"{self.part}_held_and_{self.socket}_free"),
                on=_named(put, f"install_{self.part}_in_{self.socket}"),
            ),
        )

    def remove(self) -> TransitionList:
        if not self.removable:
            raise ValueError(f"{self.socket} is a permanent fitting")

        def take(model: SlotWorld) -> None:
            model.parts[self.part] = "held"

        return cast(
            TransitionList,
            self.host.to.itself(
                internal=True,
                cond=self.occupied,
                on=_named(take, f"remove_{self.part}_from_{self.socket}"),
            ),
        )


class DistinctTargets:
    """A latched control per bound host. Its completion callback fires on the last new target."""

    def __init__(
        self,
        name: str,
        hosts: Mapping[str, State],
        *,
        repeat_event: bool,
        on_complete: Callable[[SlotWorld], None] | None = None,
    ):
        if not name or not hosts or "" in hosts:
            raise ValueError("Supply a group ID and at least one named target")
        self.name = name
        self.hosts = MappingProxyType(dict(hosts))
        self.repeat_event = repeat_event
        self.on_complete = on_complete

    def seen(self, model: SlotWorld) -> frozenset[str]:
        return frozenset(model._activated.get(self, ()))

    @property
    def complete(self) -> Callable[[SlotWorld], bool]:
        def check(model: SlotWorld) -> bool:
            return len(self.seen(model)) == len(self.hosts)

        return _named(check, f"all_{self.name}_actuated")

    def actuate(self, target: str, *, cond=()) -> TransitionList:
        host = self.hosts[target]

        def unused(model: SlotWorld) -> bool:
            return target not in self.seen(model)

        def activate(model: SlotWorld) -> None:
            seen = model._activated.setdefault(self, set())
            if target in seen:
                return
            seen.add(target)
            if len(seen) == len(self.hosts) and self.on_complete is not None:
                self.on_complete(model)

        guards = list(cond) if isinstance(cond, (list, tuple)) else [cond]
        if not self.repeat_event:
            guards.append(_named(unused, f"{target}_not_yet_actuated"))
        return cast(
            TransitionList,
            host.to.itself(
                internal=True, cond=guards, on=_named(activate, f"actuate_{target}_in_{self.name}")
            ),
        )
