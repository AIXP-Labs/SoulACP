"""Explicit, request-bound one-shot ACP permission decisions.

These objects carry untrusted provider data to a trusted asynchronous application
policy. They do not establish that a tool is safe or override a provider decision
that was not delegated to the client.
"""

from __future__ import annotations

import inspect
import math
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from functools import partial
from types import CodeType, FunctionType, MappingProxyType, MethodType
from typing import Any, Literal, cast

PermissionKind = Literal["allow_once", "allow_always", "reject_once", "reject_always"]
PermissionOutcome = Literal["allow_once", "reject_once", "cancelled"]
_MAX_DEPTH = 32
_MAX_NODES = 4096
_MAX_BYTES = 256 * 1024


@dataclass(frozen=True, repr=False)
class PermissionOption:
    option_id: str
    name: str
    kind: PermissionKind
    metadata: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __repr__(self) -> str:
        return "PermissionOption()"


@dataclass(frozen=True, repr=False)
class PermissionDecision:
    """Construct through the current request's one-shot decision factories."""

    outcome: PermissionOutcome
    option_id: str | None = None
    _request_token: object | None = field(default=None, compare=False)

    def __repr__(self) -> str:
        return "PermissionDecision()"


@dataclass(frozen=True, repr=False)
class PermissionContext:
    """Read-only live activity evidence, never a business authorization.

    Only the owning client's validate_permission_context(request) can establish
    that this value was minted for the current request and is still current.
    """

    provider: str
    session_id: str
    tool_call_id: str
    server_name: str
    tool_name: str
    arguments: Mapping[str, Any]

    def __repr__(self) -> str:
        return "PermissionContext()"


@dataclass(frozen=True, repr=False)
class PermissionRequest:
    session_id: str
    tool_call: Mapping[str, Any]
    options: tuple[PermissionOption, ...]
    metadata: Mapping[str, Any]
    _request_token: object = field(default_factory=object, init=False, compare=False)
    context: PermissionContext | None = field(default=None, kw_only=True)

    def allow_once(self, option_id: str) -> PermissionDecision:
        return PermissionDecision("allow_once", option_id, self._request_token)

    def reject_once(self, option_id: str) -> PermissionDecision:
        return PermissionDecision("reject_once", option_id, self._request_token)

    def cancelled(self) -> PermissionDecision:
        return PermissionDecision("cancelled", None, self._request_token)

    def __repr__(self) -> str:
        return "PermissionRequest()"


PermissionHandler = Callable[[PermissionRequest], Awaitable[PermissionDecision]]


def _is_async_permission_handler(value: object) -> bool:
    """Only actual async functions/callables may run on the protocol loop."""

    def async_function(candidate: object) -> bool:
        if type(candidate) is MethodType:
            candidate = candidate.__func__
        return (
            type(candidate) is FunctionType
            and type(candidate.__code__) is CodeType
            and bool(candidate.__code__.co_flags & inspect.CO_COROUTINE)
        )

    while type(value) is partial:
        value = cast("partial[Any]", value).func
    if async_function(value):
        return True
    return callable(value) and async_function(inspect.getattr_static(type(value), "__call__", None))


def _freeze_permission_params(params: dict[str, Any]) -> Mapping[str, Any]:
    nodes = 0
    size = 0
    active: set[int] = set()

    def visit(value: Any, depth: int) -> Any:
        nonlocal nodes, size
        nodes += 1
        if nodes > _MAX_NODES or depth > _MAX_DEPTH:
            raise ValueError("Permission payload exceeds its resource budget")
        kind = type(value)
        if kind is str:
            if len(value) > _MAX_BYTES - size:
                raise ValueError("Permission payload exceeds its resource budget")
            size += len(value.encode("utf-8"))
        elif kind in (int, float, bool) or value is None:
            if kind is float and not math.isfinite(cast(float, value)):
                raise ValueError("Permission payload is not finite JSON")
            size += len(str(value))
        elif kind in (dict, list):
            ident = id(value)
            if ident in active:
                raise ValueError("Permission payload is not finite JSON")
            active.add(ident)
            try:
                if kind is dict:
                    if not all(type(key) is str for key in value):
                        raise ValueError("Permission payload is not finite JSON")
                    result = MappingProxyType(
                        {visit(key, depth + 1): visit(item, depth + 1) for key, item in value.items()}
                    )
                else:
                    result = tuple(visit(item, depth + 1) for item in value)
            finally:
                active.remove(ident)
            return result
        else:
            raise ValueError("Permission payload is not finite JSON")
        if size > _MAX_BYTES:
            raise ValueError("Permission payload exceeds its resource budget")
        return value

    return visit(params, 0)


def _same_frozen_permission_value(left: Any, right: Any) -> bool:
    """Compare bounded, frozen JSON without coercing scalar types."""
    kind = type(left)
    if kind is not type(right):
        return False
    if kind is MappingProxyType:
        return left.keys() == right.keys() and all(_same_frozen_permission_value(left[key], right[key]) for key in left)
    if kind is tuple:
        return len(left) == len(right) and all(
            _same_frozen_permission_value(item, other) for item, other in zip(left, right, strict=True)
        )
    if kind is float:
        return bool(left.hex() == right.hex())
    return bool(left == right)


def _permission_request(params: dict[str, Any], *, context: PermissionContext | None = None) -> PermissionRequest:
    value = _freeze_permission_params(params)
    empty: Mapping[str, Any] = MappingProxyType({})
    return PermissionRequest(
        session_id=value["sessionId"],
        tool_call=value["toolCall"],
        options=tuple(
            PermissionOption(row["optionId"], row["name"], row["kind"], row.get("_meta") or empty)
            for row in value["options"]
        ),
        metadata=value.get("_meta") or empty,
        context=context,
    )


def _permission_result(request: PermissionRequest, decision: object) -> dict[str, Any]:
    cancelled = {"outcome": {"outcome": "cancelled"}}
    if type(decision) is not PermissionDecision or decision._request_token is not request._request_token:
        return cancelled
    if type(decision.outcome) is not str:
        return cancelled
    if decision.outcome == "cancelled" and decision.option_id is None:
        return cancelled
    if decision.outcome not in {"allow_once", "reject_once"} or type(decision.option_id) is not str:
        return cancelled
    if not any(
        option.option_id == decision.option_id and option.kind == decision.outcome for option in request.options
    ):
        return cancelled
    return {"outcome": {"outcome": "selected", "optionId": decision.option_id}}


__all__ = [
    "PermissionContext",
    "PermissionDecision",
    "PermissionHandler",
    "PermissionKind",
    "PermissionOption",
    "PermissionOutcome",
    "PermissionRequest",
]
