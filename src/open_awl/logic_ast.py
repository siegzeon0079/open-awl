"""Shared zero-dependency AWL-to-Logic-AST parser for LAD/FBD views (A5.1).

Converts decompiled STEP 7 V5.x AWL networks into structured boolean/coil/timer
AST nodes while flagging non-graphical STL-only networks honestly instead of
guessing or dropping instructions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Union

__all__ = [
    "Contact",
    "And",
    "Or",
    "Xor",
    "Not",
    "LogicNode",
    "Coil",
    "TimerBox",
    "OutputNode",
    "Rung",
    "ParsedNetwork",
    "parse_awl_networks",
]


@dataclass(frozen=True)
class Contact:
    operand: str
    negated: bool = False


@dataclass(frozen=True)
class And:
    children: tuple[LogicNode, ...]


@dataclass(frozen=True)
class Or:
    children: tuple[LogicNode, ...]


@dataclass(frozen=True)
class Xor:
    children: tuple[LogicNode, ...]


@dataclass(frozen=True)
class Not:
    child: LogicNode


LogicNode = Union[Contact, And, Or, Xor, Not]


@dataclass(frozen=True)
class Coil:
    kind: str  # "=", "S", "R"
    operand: str


@dataclass(frozen=True)
class TimerBox:
    kind: str  # "SD", "SE", "SF", "SS", "SP"
    timer: str
    preset: str


OutputNode = Union[Coil, TimerBox]


@dataclass(frozen=True)
class Rung:
    condition: LogicNode | None
    outputs: tuple[OutputNode, ...] = ()


@dataclass(frozen=True)
class ParsedNetwork:
    index: int
    title: str
    rungs: list[Rung] = field(default_factory=list)
    raw_awl: str = ""
    is_graphical: bool = True
    unsupported_reason: str = ""


_BENIGN_OPS = frozenset({"BLD", "NOP", "BE", "BEU"})
_BIT_OPS = frozenset({"A", "AN", "O", "ON", "X", "XN"})
_PAREN_OPEN_OPS = frozenset({"A(", "AN(", "O(", "ON(", "X(", "XN("})
_COIL_OPS = frozenset({"=", "S", "R"})
_TIMER_OPS = frozenset({"SD", "SE", "SF", "SS", "SP"})
_END_BLOCK_PREFIXES = ("END_FUNCTION", "END_ORGANIZATION_BLOCK", "END_DATA_BLOCK")
_S5T_RE = re.compile(r"^S5T#", re.IGNORECASE)


def _combine_and(left: LogicNode | None, right: LogicNode) -> LogicNode:
    if left is None:
        return right
    items: list[LogicNode] = []
    if isinstance(left, And):
        items.extend(left.children)
    else:
        items.append(left)
    if isinstance(right, And):
        items.extend(right.children)
    else:
        items.append(right)
    return And(tuple(items))


def _combine_or(left: LogicNode | None, right: LogicNode) -> LogicNode:
    if left is None:
        return right
    items: list[LogicNode] = []
    if isinstance(left, Or):
        items.extend(left.children)
    else:
        items.append(left)
    if isinstance(right, Or):
        items.extend(right.children)
    else:
        items.append(right)
    return Or(tuple(items))


def _combine_xor(left: LogicNode | None, right: LogicNode) -> LogicNode:
    if left is None:
        return right
    items: list[LogicNode] = []
    if isinstance(left, Xor):
        items.extend(left.children)
    else:
        items.append(left)
    if isinstance(right, Xor):
        items.extend(right.children)
    else:
        items.append(right)
    return Xor(tuple(items))


def _combine(op_base: str, left: LogicNode | None, right: LogicNode) -> LogicNode:
    if op_base == "A":
        return _combine_and(left, right)
    if op_base == "O":
        return _combine_or(left, right)
    return _combine_xor(left, right)


def _negate(node: LogicNode) -> LogicNode:
    if isinstance(node, Contact):
        return Contact(node.operand, not node.negated)
    if isinstance(node, Not):
        return node.child
    return Not(node)


def _fold_frame(or_terms: list[LogicNode], current: LogicNode | None) -> LogicNode | None:
    if not or_terms:
        return current
    all_terms = list(or_terms)
    if current is not None:
        all_terms.append(current)
    result: LogicNode | None = None
    for term in all_terms:
        result = _combine_or(result, term)
    return result


def _split_raw_networks(awl_text: str) -> list[tuple[str, list[str]]]:
    """Split AWL source into (title, body_lines) pairs starting after BEGIN / NETWORK."""
    networks: list[tuple[str, list[str]]] = []
    lines = awl_text.splitlines()
    saw_begin = False
    saw_network = False
    cur_title = ""
    cur_lines: list[str] | None = None

    for line in lines:
        stripped = line.strip()
        upper = stripped.upper()

        if any(upper.startswith(pfx) for pfx in _END_BLOCK_PREFIXES):
            if cur_lines is not None:
                networks.append((cur_title, cur_lines))
                cur_lines = None
            break

        if upper == "NETWORK" or upper.startswith("NETWORK "):
            if cur_lines is not None and (saw_network or any(ln.split("//", 1)[0].strip() for ln in cur_lines)):
                networks.append((cur_title, cur_lines))
            saw_network = True
            cur_title = ""
            cur_lines = []
            continue

        if upper == "BEGIN":
            saw_begin = True
            if not saw_network and cur_lines is None:
                cur_lines = []
            continue

        if cur_lines is None:
            if not saw_begin:
                continue
            cur_lines = []

        if not cur_title and upper.startswith("TITLE") and "=" in stripped and not cur_lines:
            cur_title = stripped.split("=", 1)[1].strip()
            continue

        cur_lines.append(line)

    if cur_lines is not None:
        # Avoid emitting a trailing empty implicit pre-NETWORK segment
        if saw_network or any(ln.split("//", 1)[0].strip() for ln in cur_lines):
            networks.append((cur_title, cur_lines))

    return networks


def _parse_single_network(index: int, title: str, body_lines: list[str]) -> ParsedNetwork:
    raw_awl = "\n".join(body_lines).strip("\n")
    rungs: list[Rung] = []

    # Stack frames for nested parentheses: (group_op, saved_or_terms, saved_current)
    stack: list[tuple[str, list[LogicNode], LogicNode | None]] = []
    or_terms: list[LogicNode] = []
    current: LogicNode | None = None
    outputs: list[OutputNode] = []
    in_outputs = False
    pending_preset: str | None = None

    def _flush_rung() -> None:
        nonlocal or_terms, current, outputs, in_outputs
        cond = _fold_frame(or_terms, current)
        if cond is not None or outputs:
            rungs.append(Rung(condition=cond, outputs=tuple(outputs)))
        or_terms = []
        current = None
        outputs = []
        in_outputs = False

    def _unsupported(reason: str) -> ParsedNetwork:
        return ParsedNetwork(
            index=index,
            title=title,
            rungs=[],
            raw_awl=raw_awl,
            is_graphical=False,
            unsupported_reason=reason,
        )

    for line in body_lines:
        code = line.split("//", 1)[0].strip()
        if not code:
            continue
        code = code.rstrip(";").strip()
        if not code:
            continue

        parts = code.split(None, 1)
        op = parts[0].upper()
        operand = parts[1].strip() if len(parts) > 1 else ""

        # Ignore benign display / unconditional end markers
        if op in _BENIGN_OPS:
            continue

        # Nested group open: A(, AN(, O(, ON(, X(, XN(
        if op in _PAREN_OPEN_OPS:
            if in_outputs and not stack:
                if pending_preset is not None:
                    return _unsupported("Dangling timer preset load: L " + pending_preset)
                _flush_rung()
            stack.append((op[:-1], or_terms, current))
            or_terms = []
            current = None
            continue

        # Nested group close: )
        if op == ")":
            if not stack:
                return _unsupported("Unbalanced closing parenthesis ')'")
            inner = _fold_frame(or_terms, current)
            group_op, saved_or_terms, saved_current = stack.pop()
            or_terms = saved_or_terms
            current = saved_current
            if inner is None:
                return _unsupported(f"Empty parenthesized group '{group_op}('")
            if group_op.endswith("N"):
                inner = _negate(inner)
                base_op = group_op[:-1]
            else:
                base_op = group_op
            current = _combine(base_op, current, inner)
            continue

        # Negate running RLO
        if op == "NOT" and not operand:
            if current is None:
                return _unsupported("NOT instruction with empty logic state")
            current = _negate(current)
            continue

        # Bit logic instructions (and bare O for OR-combining AND terms)
        if op in _BIT_OPS:
            if op == "O" and not operand:
                # Bare O starts a new AND term inside the current frame
                if in_outputs and not stack:
                    return _unsupported("Bare 'O' after outputs without a preceding condition")
                if current is None:
                    return _unsupported("Bare 'O' with no preceding term")
                or_terms.append(current)
                current = None
                continue

            if not operand:
                return _unsupported(f"Missing operand for instruction: {op}")

            if in_outputs and not stack:
                if pending_preset is not None:
                    return _unsupported("Dangling timer preset load: L " + pending_preset)
                _flush_rung()

            negated = op.endswith("N")
            base_op = op[:-1] if negated else op
            node: LogicNode = Contact(operand=operand, negated=negated)
            current = _combine(base_op, current, node)
            continue

        # Coil outputs: =, S, R
        if op in _COIL_OPS:
            if stack:
                return _unsupported(f"Coil instruction '{op}' inside unclosed parenthesis")
            if not operand:
                return _unsupported(f"Missing operand for instruction: {op}")
            if pending_preset is not None:
                return _unsupported("Dangling timer preset load: L " + pending_preset)
            in_outputs = True
            outputs.append(Coil(kind=op, operand=operand))
            continue

        # S5 timer preset load: L S5T#...
        if op == "L":
            if stack:
                return _unsupported("Load instruction 'L' inside unclosed parenthesis")
            if operand and _S5T_RE.match(operand):
                if pending_preset is not None:
                    return _unsupported("Consecutive timer preset loads: L " + operand)
                pending_preset = operand
                in_outputs = True
                continue
            return _unsupported(f"STL-only instruction: L {operand}".strip())

        # S5 timer box: SD, SE, SF, SS, SP
        if op in _TIMER_OPS:
            if stack:
                return _unsupported(f"Timer instruction '{op}' inside unclosed parenthesis")
            if not operand:
                return _unsupported(f"Missing timer operand for instruction: {op}")
            preset = pending_preset or ""
            pending_preset = None
            in_outputs = True
            outputs.append(TimerBox(kind=op, timer=operand, preset=preset))
            continue

        # Anything else (LAR1, LOOP, JC, JU, JL, CALL, T, +I, etc.) is non-graphical STL
        return _unsupported(f"STL-only instruction: {op}")

    if stack:
        return _unsupported("Unclosed parenthesis '(' in network")
    if pending_preset is not None:
        return _unsupported("Dangling timer preset load: L " + pending_preset)

    _flush_rung()
    return ParsedNetwork(
        index=index,
        title=title,
        rungs=rungs,
        raw_awl=raw_awl,
        is_graphical=True,
        unsupported_reason="",
    )


def parse_awl_networks(awl_text: str) -> list[ParsedNetwork]:
    """Parse STEP 7 AWL block text into a list of :class:`ParsedNetwork` objects."""
    raw_networks = _split_raw_networks(awl_text)
    return [
        _parse_single_network(idx, title, body)
        for idx, (title, body) in enumerate(raw_networks, start=1)
    ]
