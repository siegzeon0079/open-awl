"""Clean-room S7-GRAPH SFC reconstructor (topology, names, AWL conditions/actions, Markdown/Mermaid/SVG)."""

from __future__ import annotations

import html
import re
import struct
from dataclasses import dataclass, field
from typing import Any

from .mc7 import disassemble
from .symbols import SymbolTable

_ARRAY_INIT_RE = re.compile(
    r"^\s*([A-Z0-9_]+)\s*:\s*ARRAY\s*\[\s*\d+\s*\.\.\s*(\d+)\s*\]\s*OF\s*BYTE\s*:=\s*([^;]+);",
    re.IGNORECASE | re.MULTILINE,
)
_SCALAR_BYTE_RE = re.compile(
    r"^\s*(S_CNT|T_CNT|SQ_CNT)\s*:\s*BYTE\s*:=\s*([^;]+);",
    re.IGNORECASE | re.MULTILINE,
)
_BYTE_VAL_RE = re.compile(r"B#16#([0-9A-Fa-f]+)|\b(\d+)\b")

_NAME_REC_RE = re.compile(
    rb"[\x00-\xFF]{2}\x00\x01\x00\x80\(\s+([^\x00-\x1F]+?)\s+(\d{4})"
)
_COMMENT_REC_RE = re.compile(
    rb"\x07\x00([\x01-\xFF])\x00\x06\x00([^\x00\x06]{1,250})"
)

_BOILERPLATE_RE = re.compile(r"^(?:NOP(?:\s+\d+)?|SAVE|BE|BEU)$", re.IGNORECASE)
_TRANSITION_DIX_RE = re.compile(r"^(?:=|A|AN|O|ON|S|R)\s+DIX\s+\d+\.\d+$", re.IGNORECASE)
_STEP_DIX_RE = re.compile(r"^(?:A|AN)\s+DIX\s+\d+\.\d+$", re.IGNORECASE)


@dataclass
class GraphStep:
    """A single reconstructed S7-GRAPH step."""

    index: int
    number: int
    name: str
    comment: str = ""
    is_initial: bool = False
    pred_transition: int = 0
    next_transition: int = 0
    chain_index: int = 0
    actions_awl: list[str] = field(default_factory=list)
    actions_summary: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "number": self.number,
            "name": self.name,
            "comment": self.comment,
            "is_initial": self.is_initial,
            "pred_transition": self.pred_transition,
            "next_transition": self.next_transition,
            "chain_index": self.chain_index,
            "actions_awl": self.actions_awl,
            "actions_summary": self.actions_summary,
        }


@dataclass
class GraphTransition:
    """A single reconstructed S7-GRAPH transition."""

    index: int
    number: int
    name: str
    pred_step: int
    next_step: int
    is_loop: bool = False
    is_alt_branch: bool = False
    alt_partner: int = 0
    chain_index: int = 0
    condition_awl: list[str] = field(default_factory=list)
    condition_summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "number": self.number,
            "name": self.name,
            "pred_step": self.pred_step,
            "next_step": self.next_step,
            "is_loop": self.is_loop,
            "is_alt_branch": self.is_alt_branch,
            "alt_partner": self.alt_partner,
            "chain_index": self.chain_index,
            "condition_awl": self.condition_awl,
            "condition_summary": self.condition_summary,
        }


@dataclass
class GraphChain:
    """A sequencer chain seeded from an initial step in SINI."""

    index: int
    initial_step: int
    step_indices: list[int] = field(default_factory=list)
    transition_indices: list[int] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "initial_step": self.initial_step,
            "step_indices": self.step_indices,
            "transition_indices": self.transition_indices,
        }


@dataclass
class S7GraphSequence:
    """Complete reconstructed S7-GRAPH Sequential Function Chart."""

    block_label: str
    title: str = ""
    step_count: int = 0
    transition_count: int = 0
    chain_count: int = 0
    initial_steps: list[int] = field(default_factory=list)
    steps: list[GraphStep] = field(default_factory=list)
    transitions: list[GraphTransition] = field(default_factory=list)
    chains: list[GraphChain] = field(default_factory=list)

    @property
    def conditions_extracted(self) -> int:
        return sum(1 for t in self.transitions if t.condition_summary)

    @property
    def actions_extracted(self) -> int:
        return sum(1 for s in self.steps if s.actions_summary)

    def summary_dict(self) -> dict[str, int]:
        return {
            "steps": len(self.steps),
            "transitions": len(self.transitions),
            "chains": len(self.chains),
            "conditions_extracted": self.conditions_extracted,
            "actions_extracted": self.actions_extracted,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "block_label": self.block_label,
            "title": self.title,
            "step_count": self.step_count,
            "transition_count": self.transition_count,
            "chain_count": self.chain_count,
            "initial_steps": self.initial_steps,
            "steps": [s.to_dict() for s in self.steps],
            "transitions": [t.to_dict() for t in self.transitions],
            "chains": [c.to_dict() for c in self.chains],
        }

    def to_markdown(self) -> str:
        title_str = f" — {self.title}" if self.title else ""
        lines: list[str] = [
            f"# S7-GRAPH: {self.block_label}{title_str}",
            "",
            f"- **Steps:** {len(self.steps)}",
            f"- **Transitions:** {len(self.transitions)}",
            f"- **Chains:** {len(self.chains)}",
            f"- **Initial steps:** {', '.join(f'S{i}' for i in self.initial_steps) or '-'}",
            "",
        ]

        lines.append("## Steps")
        lines.append("")
        lines.append("| # | Name | Chain | Initial | Comment | Actions |")
        lines.append("| ---: | --- | ---: | :---: | --- | --- |")
        for s in self.steps:
            init_mark = "YES" if s.is_initial else "-"
            acts = "; ".join(f"`{a}`" for a in s.actions_summary) if s.actions_summary else "-"
            cmt = s.comment.replace("|", "\\|") if s.comment else "-"
            lines.append(
                f"| {s.index} | `{s.name}` | {s.chain_index} | {init_mark} | {cmt} | {acts} |"
            )
        lines.append("")

        lines.append("## Transitions")
        lines.append("")
        lines.append("| # | Name | From → To | Flags | Condition |")
        lines.append("| ---: | --- | --- | --- | --- |")
        for t in self.transitions:
            flags: list[str] = []
            if t.is_loop:
                flags.append("LOOP")
            if t.is_alt_branch:
                flags.append(f"ALT↔T{t.alt_partner}")
            flag_str = ", ".join(flags) if flags else "-"
            cond = f"`{t.condition_summary}`" if t.condition_summary else "-"
            lines.append(
                f"| {t.index} | `{t.name}` | S{t.pred_step} → S{t.next_step} | {flag_str} | {cond} |"
            )
        lines.append("")

        lines.append("## SFC Flow (Mermaid)")
        lines.append("")
        lines.append("```mermaid")
        lines.append("flowchart TD")
        for s in self.steps:
            label = f"S{s.index}: {s.name}".replace('"', "'")
            if s.is_initial:
                lines.append(f'  S{s.index}[["{label}"]]')
            else:
                lines.append(f'  S{s.index}["{label}"]')
        for t in self.transitions:
            if t.pred_step <= 0 or t.next_step <= 0:
                continue
            tlabel = f"T{t.index}: {t.condition_summary or t.name}".replace('"', "'")
            if len(tlabel) > 48:
                tlabel = tlabel[:45] + "..."
            if t.is_loop:
                lines.append(f'  S{t.pred_step} -.->|"{tlabel}"| S{t.next_step}')
            else:
                lines.append(f'  S{t.pred_step} -->|"{tlabel}"| S{t.next_step}')
        lines.append("```")
        lines.append("")
        return "\n".join(lines)

    def to_svg(self) -> str:
        """Render a self-contained zero-CDN ISA-101 SVG SFC diagram using CSS variables."""
        if not self.steps:
            return '<svg xmlns="http://www.w3.org/2000/svg" width="320" height="64"><text x="12" y="36" fill="currentColor">Empty S7-GRAPH</text></svg>'

        step_by_idx = {s.index: s for s in self.steps}
        chains = self.chains if self.chains else [
            GraphChain(
                index=1,
                initial_step=self.steps[0].index,
                step_indices=[s.index for s in self.steps],
                transition_indices=[t.index for t in self.transitions],
            )
        ]

        step_char_w = 7.2
        trans_char_w = 6.6
        max_step_txt_len = max(
            (len(f"S{s.index}: {s.name if len(s.name) <= 18 else s.name[:16] + '..'}") for s in self.steps),
            default=10,
        )
        row_h = 112
        box_w = max(156, round(max_step_txt_len * step_char_w + 24))
        box_h = 44
        pad_x = 40
        pad_y = 48
        act_gap = 14
        qual_w = 26
        act_name_w = 132
        act_total_w = act_gap + qual_w + act_name_w
        max_trans_lbl_len = 0
        for t in self.transitions:
            cond_txt = t.condition_summary or t.name
            if len(cond_txt) > 22:
                cond_txt = cond_txt[:19] + "..."
            max_trans_lbl_len = max(max_trans_lbl_len, len(f"T{t.index}: {cond_txt}"))
        max_trans_w = round(max_trans_lbl_len * trans_char_w) + 24

        # Precompute step column/row indices to reserve gutter for loop-back rails & labels.
        step_col: dict[int, int] = {}
        step_row: dict[int, int] = {}
        for c_pos, chain in enumerate(chains):
            for r_pos, s_idx in enumerate(chain.step_indices or []):
                step_col[s_idx] = c_pos
                step_row[s_idx] = r_pos
        orphan_col = len(chains)
        for r_pos, s_idx in enumerate([s.index for s in self.steps if s.index not in step_col]):
            step_col[s_idx] = orphan_col
            step_row[s_idx] = r_pos
        loop_counts_per_col: dict[int, int] = {}
        for t in self.transitions:
            if t.pred_step not in step_col or t.next_step not in step_col:
                continue
            if t.is_loop or step_row[t.next_step] <= step_row[t.pred_step]:
                ck = max(step_col[t.pred_step], step_col[t.next_step])
                loop_counts_per_col[ck] = loop_counts_per_col.get(ck, 0) + 1
        if loop_counts_per_col:
            lane_offset = (min(max(loop_counts_per_col.values()), 4) - 1) * 32
            loop_gutter = lane_offset + 8 + max_trans_w + 16
        else:
            loop_gutter = 0
        col_w = max(560, box_w + max(act_total_w + 30 + loop_gutter, 18 + max_trans_w) + 32)

        pos: dict[int, tuple[float, float]] = {}
        max_rows = 1
        for c_pos, chain in enumerate(chains):
            cx = pad_x + c_pos * col_w + box_w / 2
            ordered_steps = chain.step_indices or []
            max_rows = max(max_rows, len(ordered_steps))
            for r_pos, s_idx in enumerate(ordered_steps):
                cy = pad_y + r_pos * row_h + box_h / 2
                pos[s_idx] = (cx, cy)

        # Place any orphan steps in an extra column
        placed = set(pos)
        orphans = [s.index for s in self.steps if s.index not in placed]
        if orphans:
            cx = pad_x + len(chains) * col_w + box_w / 2
            max_rows = max(max_rows, len(orphans))
            for r_pos, s_idx in enumerate(orphans):
                pos[s_idx] = (cx, pad_y + r_pos * row_h + box_h / 2)
            total_cols = len(chains) + 1
        else:
            total_cols = max(1, len(chains))

        svg_w = max(420, pad_x * 2 + total_cols * col_w)
        svg_h = max(180, pad_y * 2 + max_rows * row_h + 24)

        elems: list[str] = [
            (
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_w} {svg_h}" '
                f'width="{svg_w}" height="{svg_h}" style="max-width:100%;height:auto;" '
                'font-family="ui-monospace, &quot;Cascadia Code&quot;, &quot;JetBrains Mono&quot;, Consolas, monospace">'
            )
        ]
        # Arrow marker
        elems.append(
            "<defs>"
            '<marker id="sfc-arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
            '<path d="M 0 1 L 10 5 L 0 9 z" fill="var(--svg-wire,#525D6B)"/>'
            "</marker>"
            '<marker id="sfc-loop" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
            '<path d="M 0 1 L 10 5 L 0 9 z" fill="var(--svg-pin-lbl,#525D6B)"/>'
            "</marker>"
            "</defs>"
        )

        # Chain headers
        for c_pos, chain in enumerate(chains):
            hx = pad_x + c_pos * col_w + box_w / 2
            elems.append(
                f'<text x="{hx:.0f}" y="22" text-anchor="middle" font-size="11.5" font-weight="600" '
                f'fill="var(--svg-pin-lbl,#525D6B)">Chain {chain.index} (S{chain.initial_step})</text>'
            )

        # Draw transitions (lines + horizontal bar + label)
        loop_count_by_col: dict[int, int] = {}
        for t in self.transitions:
            if t.pred_step not in pos or t.next_step not in pos:
                continue
            x1, y1 = pos[t.pred_step]
            x2, y2 = pos[t.next_step]
            start_y = y1 + box_h / 2
            end_y = y2 - box_h / 2
            cond_txt = t.condition_summary or t.name
            if len(cond_txt) > 22:
                cond_txt = cond_txt[:19] + "..."
            label_txt = f"T{t.index}: {cond_txt}"

            if t.is_loop or y2 <= y1:
                # Solid upward loop-back arrow routed cleanly outside attached action blocks
                col_key = int(max(x1, x2))
                l_idx = loop_count_by_col.get(col_key, 0)
                loop_count_by_col[col_key] = l_idx + 1
                rail_x = max(x1, x2) + box_w / 2 + act_total_w + 30 + (l_idx % 4) * 32
                elems.append(
                    f'<path d="M {x1:.0f} {start_y:.0f} L {rail_x:.0f} {start_y:.0f} '
                    f'L {rail_x:.0f} {end_y:.0f} L {x2:.0f} {end_y:.0f}" '
                    f'fill="none" stroke="var(--svg-pin-lbl,#525D6B)" stroke-width="1.5" '
                    f'marker-end="url(#sfc-loop)"/>'
                )
                mid_y = (start_y + end_y) / 2 + ((l_idx % 3) - 1) * 18
                elems.append(
                    f'<text x="{rail_x + 8:.0f}" y="{mid_y:.0f}" text-anchor="start" font-size="10.5" font-weight="500" '
                    f'fill="var(--svg-pin-lbl,#525D6B)">{html.escape(label_txt)}</text>'
                )
            elif abs(x1 - x2) > 5 or t.is_alt_branch:
                # Alternative branch rail (IEC 61131-3 implicit downward flow — no arrowheads)
                mid_y = (start_y + end_y) / 2
                elems.append(
                    f'<path d="M {x1:.0f} {start_y:.0f} L {x1:.0f} {mid_y - 10:.0f} '
                    f'L {x2:.0f} {mid_y - 10:.0f} L {x2:.0f} {end_y:.0f}" '
                    f'fill="none" stroke="var(--svg-wire,#525D6B)" stroke-width="1.5"/>'
                )
                elems.append(
                    f'<line x1="{x2 - 14:.0f}" y1="{mid_y:.0f}" x2="{x2 + 14:.0f}" y2="{mid_y:.0f}" '
                    f'stroke="var(--svg-rail,#1E242B)" stroke-width="3"/>'
                )
                alt_anchor = "start" if x2 >= x1 else "end"
                alt_tx = x2 + 18 if x2 >= x1 else x2 - 18
                elems.append(
                    f'<text x="{alt_tx:.0f}" y="{mid_y - 14:.0f}" text-anchor="{alt_anchor}" font-size="10.5" font-weight="500" '
                    f'fill="var(--svg-pin-lbl,#525D6B)">{html.escape(label_txt)}</text>'
                )
            else:
                # Normal sequential transition (IEC 61131-3 implicit downward flow — no arrowheads)
                mid_y = (start_y + end_y) / 2
                elems.append(
                    f'<line x1="{x1:.0f}" y1="{start_y:.0f}" x2="{x2:.0f}" y2="{end_y:.0f}" '
                    f'stroke="var(--svg-wire,#525D6B)" stroke-width="1.5"/>'
                )
                elems.append(
                    f'<line x1="{x1 - 14:.0f}" y1="{mid_y:.0f}" x2="{x1 + 14:.0f}" y2="{mid_y:.0f}" '
                    f'stroke="var(--svg-rail,#1E242B)" stroke-width="3"/>'
                )
                elems.append(
                    f'<text x="{x1 + 18:.0f}" y="{mid_y + 3:.0f}" font-size="10.5" font-weight="500" '
                    f'fill="var(--svg-pin-lbl,#525D6B)">{html.escape(label_txt)}</text>'
                )

        # Draw steps (sharp rx="0"; reserve #2563EB strictly for initial step double border)
        for s_idx, (cx, cy) in pos.items():
            s = step_by_idx[s_idx]
            rx = cx - box_w / 2
            ry = cy - box_h / 2
            stroke = "#2563EB" if s.is_initial else "var(--svg-box-stroke,#525D6B)"
            elems.append(
                f'<rect x="{rx:.0f}" y="{ry:.0f}" width="{box_w}" height="{box_h}" rx="0" '
                f'fill="var(--svg-box,#FFFFFF)" stroke="{stroke}" stroke-width="1.8"/>'
            )
            if s.is_initial:
                elems.append(
                    f'<rect x="{rx + 4:.0f}" y="{ry + 4:.0f}" width="{box_w - 8}" height="{box_h - 8}" rx="0" '
                    f'fill="none" stroke="#2563EB" stroke-width="1.2"/>'
                )
            display_name = s.name if len(s.name) <= 18 else s.name[:16] + ".."
            step_fw = "700" if s.is_initial else "600"
            elems.append(
                f'<text x="{cx:.0f}" y="{cy + 4:.0f}" text-anchor="middle" font-size="11.5" font-weight="{step_fw}" '
                f'fill="var(--svg-var-lbl,#1E242B)">S{s.index}: {html.escape(display_name)}</text>'
            )
            if s.actions_summary:
                act_x = cx + box_w / 2 + act_gap
                row_ah = 22.0
                max_rows_show = 3
                shown = s.actions_summary[:max_rows_show]
                extra = len(s.actions_summary) - len(shown)
                total_ah = len(shown) * row_ah
                act_top = cy - total_ah / 2.0
                elems.append(
                    f'<line x1="{cx + box_w / 2:.0f}" y1="{cy:.0f}" x2="{act_x:.0f}" y2="{cy:.0f}" '
                    f'stroke="var(--svg-wire,#525D6B)" stroke-width="1.5"/>'
                )
                for ai, raw_act in enumerate(shown):
                    ay = act_top + ai * row_ah
                    parts_act = raw_act.strip().split(None, 1)
                    if len(parts_act) == 2 and parts_act[0].upper() in {"N", "S", "R", "P", "L", "D", "SD", "DS", "SL", "P0", "P1"}:
                        q_txt = parts_act[0].upper()
                        a_txt = parts_act[1].strip()
                    else:
                        q_txt = "N"
                        a_txt = raw_act.strip()
                    if ai == max_rows_show - 1 and extra > 0:
                        a_txt = f"+{extra} more"
                    elif len(a_txt) > 19:
                        a_txt = a_txt[:17] + ".."
                    elems.append(
                        f'<rect x="{act_x:.0f}" y="{ay:.0f}" width="{qual_w}" height="{row_ah:.0f}" '
                        f'rx="0" fill="var(--svg-box-hdr,#E2E8F0)" stroke="var(--svg-box-stroke,#525D6B)" stroke-width="1.2"/>'
                    )
                    elems.append(
                        f'<rect x="{act_x + qual_w:.0f}" y="{ay:.0f}" width="{act_name_w}" height="{row_ah:.0f}" '
                        f'rx="0" fill="var(--svg-box,#FFFFFF)" stroke="var(--svg-box-stroke,#525D6B)" stroke-width="1.2"/>'
                    )
                    elems.append(
                        f'<text x="{act_x + qual_w / 2:.0f}" y="{ay + 14.5:.1f}" text-anchor="middle" '
                        f'font-size="10.5" font-weight="600" fill="var(--svg-var-lbl,#1E242B)">{html.escape(q_txt)}</text>'
                    )
                    elems.append(
                        f'<text x="{act_x + qual_w + 6:.0f}" y="{ay + 14.5:.1f}" '
                        f'font-size="10.5" font-weight="500" fill="var(--svg-var-lbl,#1E242B)">{html.escape(a_txt)}</text>'
                    )

        elems.append("</svg>")
        return "\n".join(elems)


def _parse_byte_value(raw: str) -> int:
    m = _BYTE_VAL_RE.search(raw)
    if not m:
        return 0
    if m.group(1) is not None:
        return int(m.group(1), 16)
    return int(m.group(2))


def _parse_byte_list(raw_values: str) -> list[int]:
    result: list[int] = []
    for m in _BYTE_VAL_RE.finditer(raw_values):
        if m.group(1) is not None:
            result.append(int(m.group(1), 16))
        else:
            result.append(int(m.group(2)))
    return result


def _parse_topology_interface(text: str) -> tuple[dict[str, int], dict[str, list[int]]]:
    scalars: dict[str, int] = {}
    arrays: dict[str, list[int]] = {}
    for m in _SCALAR_BYTE_RE.finditer(text):
        scalars[m.group(1).upper()] = _parse_byte_value(m.group(2))
    for m in _ARRAY_INIT_RE.finditer(text):
        name = m.group(1).upper()
        if name in {"SINI", "PSTT", "NSTT", "LSTT", "ATAJ", "ATAB", "PTTS", "NTTS", "ASSJ", "ASSB"}:
            arrays[name] = _parse_byte_list(m.group(3))
    return scalars, arrays


def _parse_names_00018(
    names_mc5: bytes,
    names_ssb: bytes,
) -> tuple[str, list[tuple[str, int]], list[tuple[str, int, str]]]:
    """Parse SUBBLKTYP=00018 MC5CODE and SSBPART into (title, transitions, steps)."""
    title = ""
    if names_ssb:
        parts = [p.strip() for p in names_ssb.split(b"\x00") if len(p.strip()) >= 2]
        readable = []
        for p in parts:
            s = p.decode("cp1252", errors="ignore").strip()
            s = re.sub(r"^[^\w]+", "", s)
            if s and "S7GRAPH" not in s.upper():
                readable.append(s)
        if readable:
            title = readable[-1]

    if not names_mc5:
        return title, [], []

    # Collect comment records keyed by byte offset (placed immediately before step records)
    comments: list[tuple[int, str]] = []
    for cm in _COMMENT_REC_RE.finditer(names_mc5):
        cstr = cm.group(2).decode("cp1252", errors="ignore").strip()
        if cstr:
            comments.append((cm.start(), cstr))

    transitions: list[tuple[str, int]] = []
    steps: list[tuple[str, int, str]] = []
    in_steps = False
    prev_end = 0

    for nm in _NAME_REC_RE.finditer(names_mc5):
        raw_name = nm.group(1).decode("cp1252", errors="ignore").strip()
        num = int(nm.group(2).decode("ascii"))
        if raw_name.upper().startswith("G7T_0"):
            in_steps = False
            prev_end = nm.end()
            continue
        if raw_name.upper().startswith("G7S_0"):
            in_steps = True
            prev_end = nm.end()
            continue

        if not in_steps:
            transitions.append((raw_name, num))
        else:
            step_comment = ""
            # Check for a comment record lying between previous record end and this step start
            for c_off, c_txt in comments:
                if prev_end <= c_off < nm.start():
                    if "@" in c_txt:
                        _, step_comment = c_txt.split("@", 1)
                    else:
                        step_comment = c_txt
                    step_comment = step_comment.strip()
            steps.append((raw_name, num, step_comment))
        prev_end = nm.end()

    return title, transitions, steps


def _find_jl_targets(raw_mc7: bytes, expected_entries: int, start_pos: int = 0) -> tuple[list[int], int]:
    """Find a 0x7009 <count> JL table matching expected_entries and resolve JU byte targets."""
    length = len(raw_mc7)
    pos = start_pos
    while pos + 4 <= length:
        word = struct.unpack_from(">H", raw_mc7, pos)[0]
        if word == 0x7009:
            count = struct.unpack_from(">H", raw_mc7, pos + 2)[0]
            if count == expected_entries and pos + 4 + count * 4 <= length:
                targets: list[int] = []
                valid = True
                for i in range(count):
                    e_pos = pos + 4 + i * 4
                    jword = struct.unpack_from(">H", raw_mc7, e_pos)[0]
                    if jword != 0x700B:
                        valid = False
                        break
                    rel = struct.unpack_from(">h", raw_mc7, e_pos + 2)[0]
                    targets.append(e_pos + rel * 2)
                if valid:
                    return targets, pos + 4 + count * 4
        pos += 2
    return [], start_pos


def _extract_segment_awl(
    raw_mc7: bytes,
    offset: int,
    symbols: SymbolTable | None,
    *,
    is_step: bool = False,
) -> tuple[list[str], list[str]]:
    """Disassemble bytecode starting at offset until BE; return (full_awl, compact_summary)."""
    if offset < 0 or offset >= len(raw_mc7):
        return [], []
    # Slice a safe window (at most 256 bytes) to disassemble up to BE
    window = raw_mc7[offset : min(len(raw_mc7), offset + 256)]
    dis = disassemble(window)
    full: list[str] = []
    compact: list[str] = []
    dix_re = _STEP_DIX_RE if is_step else _TRANSITION_DIX_RE
    for inst in dis.instructions:
        line = inst.format(symbols)
        if inst.known and inst.mnemonic.upper() in ("BE", "BEU"):
            full.append(line)
            break
        if not inst.known:
            full.append(line)
            continue
        full.append(line)
        norm = " ".join(line.strip().split())
        if _BOILERPLATE_RE.match(norm) or dix_re.match(norm):
            continue
        compact.append(norm)
    return full, compact


def _partition_chains(
    steps: list[GraphStep],
    transitions: list[GraphTransition],
    initial_steps: list[int],
) -> list[GraphChain]:
    """Partition steps and transitions into chains seeded from SINI."""
    if not steps:
        return []
    step_map = {s.index: s for s in steps}
    out_trans: dict[int, list[GraphTransition]] = {s.index: [] for s in steps}
    for t in transitions:
        if t.pred_step in out_trans:
            out_trans[t.pred_step].append(t)

    visited_steps: set[int] = set()
    chains: list[GraphChain] = []
    seeds = [i for i in initial_steps if i in step_map] or [steps[0].index]

    for c_idx, seed in enumerate(seeds, start=1):
        if seed in visited_steps:
            continue
        chain_steps: list[int] = []
        chain_trans: list[int] = []
        queue: list[int] = [seed]
        while queue:
            cur = queue.pop(0)
            if cur in visited_steps or cur not in step_map:
                continue
            visited_steps.add(cur)
            step_map[cur].chain_index = c_idx
            chain_steps.append(cur)
            for t in out_trans.get(cur, []):
                if t.index not in chain_trans:
                    t.chain_index = c_idx
                    chain_trans.append(t.index)
                if not t.is_loop and t.next_step in step_map and t.next_step not in visited_steps and t.next_step not in queue:
                    queue.append(t.next_step)
        chains.append(
            GraphChain(
                index=c_idx,
                initial_step=seed,
                step_indices=chain_steps,
                transition_indices=chain_trans,
            )
        )

    # Assign any remaining unvisited steps to chain 1 (or last chain)
    if chains:
        fallback_chain = chains[-1]
        for s in steps:
            if s.index not in visited_steps:
                s.chain_index = fallback_chain.index
                fallback_chain.step_indices.append(s.index)
    return chains


def parse_s7_graph(
    interface_text: str,
    *,
    names_mc5: bytes = b"",
    names_ssb: bytes = b"",
    raw_mc7: bytes = b"",
    symbols: SymbolTable | None = None,
    block_label: str = "",
) -> S7GraphSequence | None:
    """Reconstruct an S7-GRAPH SFC from SUBBLKTYP=00004, 00018, and 00014 payloads."""
    if not interface_text:
        return None

    scalars, arrays = _parse_topology_interface(interface_text)
    s_cnt = scalars.get("S_CNT", 0)
    t_cnt = scalars.get("T_CNT", 0)
    sq_cnt = scalars.get("SQ_CNT", 0)

    if s_cnt <= 0 or "PSTT" not in arrays or "NSTT" not in arrays:
        return None

    sini_raw = arrays.get("SINI", [])
    if sq_cnt > 0 and len(sini_raw) > 1:
        initial_steps = [i for i in sini_raw[1 : 1 + sq_cnt] if 1 <= i <= s_cnt]
    elif len(sini_raw) > 1:
        initial_steps = [i for i in sini_raw[1:] if 1 <= i <= s_cnt]
    else:
        initial_steps = [1] if s_cnt >= 1 else []
    init_set = set(initial_steps)

    pstt = arrays.get("PSTT", [])
    nstt = arrays.get("NSTT", [])
    lstt = arrays.get("LSTT", [])
    atab = arrays.get("ATAB", [])
    ptts = arrays.get("PTTS", [])
    ntts = arrays.get("NTTS", [])

    title, trans_names, step_names = _parse_names_00018(names_mc5, names_ssb)

    # Extract JL (0x7009) tables from MC5CODE
    trans_targets: list[int] = []
    step_targets: list[int] = []
    if raw_mc7:
        trans_targets, next_pos = _find_jl_targets(raw_mc7, t_cnt + 1, start_pos=0)
        if next_pos > 0:
            step_targets, _ = _find_jl_targets(raw_mc7, s_cnt + 1, start_pos=next_pos)

    steps: list[GraphStep] = []
    for idx in range(1, s_cnt + 1):
        if idx - 1 < len(step_names):
            sname, snum, scomment = step_names[idx - 1]
        else:
            sname, snum, scomment = (f"S{idx}", idx, "")
        acts_full: list[str] = []
        acts_sum: list[str] = []
        if idx < len(step_targets):
            acts_full, acts_sum = _extract_segment_awl(raw_mc7, step_targets[idx], symbols, is_step=True)
        steps.append(
            GraphStep(
                index=idx,
                number=snum,
                name=sname,
                comment=scomment,
                is_initial=idx in init_set,
                pred_transition=ptts[idx] if idx < len(ptts) else 0,
                next_transition=ntts[idx] if idx < len(ntts) else 0,
                actions_awl=acts_full,
                actions_summary=acts_sum,
            )
        )

    transitions: list[GraphTransition] = []
    for idx in range(1, t_cnt + 1):
        if idx - 1 < len(trans_names):
            tname, tnum = trans_names[idx - 1]
        else:
            tname, tnum = (f"T{idx}", idx)
        pred_s = pstt[idx] if idx < len(pstt) else 0
        next_s = nstt[idx] if idx < len(nstt) else 0
        is_loop = (lstt[idx] > 0) if idx < len(lstt) else (next_s <= pred_s and next_s > 0)
        alt_partner = atab[idx] if idx < len(atab) else idx
        is_alt = alt_partner != idx
        cond_full: list[str] = []
        cond_sum_parts: list[str] = []
        if idx < len(trans_targets):
            cond_full, cond_sum_parts = _extract_segment_awl(raw_mc7, trans_targets[idx], symbols)
        transitions.append(
            GraphTransition(
                index=idx,
                number=tnum,
                name=tname,
                pred_step=pred_s,
                next_step=next_s,
                is_loop=is_loop,
                is_alt_branch=is_alt,
                alt_partner=alt_partner if is_alt else 0,
                condition_awl=cond_full,
                condition_summary=" ; ".join(cond_sum_parts),
            )
        )

    chains = _partition_chains(steps, transitions, initial_steps)

    return S7GraphSequence(
        block_label=block_label,
        title=title,
        step_count=s_cnt,
        transition_count=t_cnt,
        chain_count=sq_cnt or len(chains),
        initial_steps=initial_steps,
        steps=steps,
        transitions=transitions,
        chains=chains,
    )


_VIEWBOX_RE = re.compile(r'viewBox="0\s+0\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)"')
_SVG_OPEN_RE = re.compile(r"^<svg[^>]*>", re.IGNORECASE)
_SVG_CLOSE_RE = re.compile(r"</svg>\s*$", re.IGNORECASE)
_DEFS_RE = re.compile(r"<defs>.*?</defs>", re.IGNORECASE | re.DOTALL)


def render_graph_sheet_svg(project: Any) -> str:
    """Stack all decoded S7-GRAPH blocks in `project` into one combined SVG sheet."""
    graph_blocks = [b for b in getattr(project, "blocks", []) if getattr(b, "s7_graph", None) is not None]
    if not graph_blocks:
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" width="420" height="64">'
            '<text x="16" y="36" fill="currentColor">No S7-GRAPH blocks found.</text>'
            "</svg>"
        )

    sections: list[str] = []
    max_w = 420
    y_off = 16
    for idx, blk in enumerate(graph_blocks):
        seq: S7GraphSequence = blk.s7_graph
        raw_svg = seq.to_svg()
        vb_match = _VIEWBOX_RE.search(raw_svg)
        w = int(float(vb_match.group(1))) if vb_match else 420
        h = int(float(vb_match.group(2))) if vb_match else 180
        inner = _SVG_OPEN_RE.sub("", raw_svg, count=1)
        inner = _SVG_CLOSE_RE.sub("", inner, count=1)
        inner = _DEFS_RE.sub("", inner).strip()

        if idx > 0:
            sections.append(
                f'<line x1="16" y1="{y_off - 8}" x2="{max(max_w, w) - 16}" y2="{y_off - 8}" '
                f'stroke="var(--border,#cfd5de)" stroke-width="1"/>'
            )
        title_str = f"{blk.label} — {blk.title}" if getattr(blk, "title", "") else str(blk.label)
        sections.append(
            f'<text x="20" y="{y_off + 18}" font-size="13" font-weight="700" '
            f'fill="var(--text,#1e242b)">{html.escape(title_str)}</text>'
        )
        sections.append(f'<g transform="translate(0,{y_off + 26})">{inner}</g>')
        max_w = max(max_w, w)
        y_off += h + 46

    total_h = max(180, y_off)
    return "\n".join(
        [
            (
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {max_w} {total_h}" '
                f'width="{max_w}" height="{total_h}" style="max-width:100%;height:auto;font-family:ui-monospace,Consolas,monospace">'
            ),
            "<defs>",
            '<marker id="sfc-arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">',
            '<path d="M 0 1 L 10 5 L 0 9 z" fill="var(--muted,#5c6670)"/>',
            "</marker>",
            '<marker id="sfc-loop" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">',
            '<path d="M 0 1 L 10 5 L 0 9 z" fill="var(--warn,#b45309)"/>',
            "</marker>",
            "</defs>",
            *sections,
            "</svg>",
        ]
    )
