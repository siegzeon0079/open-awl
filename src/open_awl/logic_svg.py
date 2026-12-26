"""Dual IEC 61131-3 LAD (KOP) and FBD (FUP) SVG renderers (A5.2).

Renders graphical :class:`open_awl.logic_ast.ParsedNetwork` objects into
standalone, ISA-101-styled SVG diagrams with explicit numeric width/height,
light/dark themes, multi-rung banding, and dynamic operand margins.
"""

from __future__ import annotations

import html
from collections.abc import Callable
from dataclasses import dataclass

from .logic_ast import (
    And,
    Coil,
    CompareBox,
    Contact,
    ConvertBox,
    CounterBox,
    EdgeContact,
    LogicNode,
    MathBox,
    MoveBox,
    Not,
    Or,
    OutputNode,
    ParsedNetwork,
    Xor,
    parse_awl_networks,
)

__all__ = [
    "compute_block_lad_width",
    "render_block_logic_svgs",
    "render_fbd_svg",
    "render_lad_svg",
]

_HEADER_H = 44
_MARGIN_X = 20
_BAND_GAP = 20
_CHAR_W = 6.8
_MIN_LAD_WIDTH = 960
_FONT_STACK = 'ui-monospace, "Cascadia Code", "JetBrains Mono", Consolas, monospace'


def _esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def _theme_css(theme: str) -> str:
    if theme == "dark":
        return (
            ".bg{fill:#2D3540}"
            ".hdr-bg{fill:#252B33}"
            ".hdr-line{stroke:#38414D;stroke-width:1}"
            f".hdr-title{{fill:#E2E6EC;font:700 13px {_FONT_STACK}}}"
            ".badge-bg{fill:#2563EB}"
            f".badge-txt{{fill:#FFFFFF;font:700 10px {_FONT_STACK}}}"
            ".wire{stroke:#98A2B3;stroke-width:1.6;fill:none}"
            ".rail{stroke:#CBD5E1;stroke-width:2.5}"
            ".sym{stroke:#E2E6EC;stroke-width:2;fill:none}"
            f".sym-accent{{fill:#60A5FA;font:700 12px {_FONT_STACK}}}"
            f".var-lbl{{fill:#E2E6EC;font:600 11.5px {_FONT_STACK}}}"
            f".pin-lbl{{fill:#98A2B3;font:500 10.5px {_FONT_STACK}}}"
            f".inst-lbl{{fill:#93C5FD;font:600 10.5px {_FONT_STACK}}}"
            ".box{fill:#252B33;stroke:#98A2B3;stroke-width:1.5}"
            ".box-hdr{fill:#333C48}"
            f".box-title{{fill:#E2E6EC;font:700 11.5px {_FONT_STACK}}}"
            ".neg-dot{fill:#2D3540;stroke:#E2E6EC;stroke-width:1.6}"
            ".sep{stroke:#475569;stroke-width:1;stroke-dasharray:5,5}"
            f".rung-lbl{{fill:#98A2B3;font:600 10.5px {_FONT_STACK}}}"
        )
    return (
        ".bg{fill:var(--svg-bg,#FFFFFF)}"
        ".hdr-bg{fill:var(--svg-hdr-bg,#E8EDF3)}"
        ".hdr-line{stroke:var(--svg-hdr-line,#CFD5DE);stroke-width:1}"
        f".hdr-title{{fill:var(--svg-hdr-title,#1E242B);font:700 13px {_FONT_STACK}}}"
        ".badge-bg{fill:var(--svg-badge-bg,#2563EB)}"
        f".badge-txt{{fill:var(--svg-badge-txt,#FFFFFF);font:700 10px {_FONT_STACK}}}"
        ".wire{stroke:var(--svg-wire,#525D6B);stroke-width:1.6;fill:none}"
        ".rail{stroke:var(--svg-rail,#1E242B);stroke-width:2.5}"
        ".sym{stroke:var(--svg-sym,#1E242B);stroke-width:2;fill:none}"
        f".sym-accent{{fill:var(--svg-sym-accent,#2563EB);font:700 12px {_FONT_STACK}}}"
        f".var-lbl{{fill:var(--svg-var-lbl,#1E242B);font:600 11.5px {_FONT_STACK}}}"
        f".pin-lbl{{fill:var(--svg-pin-lbl,#525D6B);font:500 10.5px {_FONT_STACK}}}"
        f".inst-lbl{{fill:var(--svg-inst-lbl,#525D6B);font:600 10.5px {_FONT_STACK}}}"
        ".box{fill:var(--svg-box,#FFFFFF);stroke:var(--svg-box-stroke,#525D6B);stroke-width:1.5}"
        ".box-hdr{fill:var(--svg-box-hdr,#E2E8F0)}"
        f".box-title{{fill:var(--svg-box-title,#1E242B);font:700 11.5px {_FONT_STACK}}}"
        ".neg-dot{fill:var(--svg-neg-dot,#FFFFFF);stroke:var(--svg-sym,#1E242B);stroke-width:1.6}"
        ".sep{stroke:var(--svg-sep,#98A2B3);stroke-width:1;stroke-dasharray:5,5}"
        f".rung-lbl{{fill:var(--svg-rung-lbl,#525D6B);font:600 10.5px {_FONT_STACK}}}"
    )


def _svg_open(width: int, height: int, css: str, title: str, badge: str) -> list[str]:
    badge_w = max(36, int(len(badge) * 7.5 + 14))
    badge_x = max(_MARGIN_X, width - _MARGIN_X - badge_w)
    avail_title_w = max(0.0, badge_x - _MARGIN_X - 16.0)
    max_title_chars = max(12, int(avail_title_w / 7.8))
    if len(title) > max_title_chars:
        display_title = (
            title[: max(1, max_title_chars - 3)].rstrip() + "..."
            if max_title_chars >= 6
            else title[:max_title_chars]
        )
    else:
        display_title = title
    if badge == "LAD":
        svg_class = "logic-svg lad-svg wide-svg" if width > 1600 else "logic-svg lad-svg"
    else:
        svg_class = "logic-svg fbd-svg"
    return [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" class="{svg_class}" '
            f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
        ),
        f"<defs><style><![CDATA[{css}]]></style></defs>",
        f'<rect class="bg" x="0" y="0" width="{width}" height="{height}" />',
        '<g class="svg-hdr">',
        f'<rect class="hdr-bg" x="0" y="0" width="{width}" height="{_HEADER_H}" />',
        f'<line class="hdr-line" x1="0" y1="{_HEADER_H}" x2="{width}" y2="{_HEADER_H}" />',
        f'<text class="hdr-title" x="{_MARGIN_X}" y="27">{_esc(display_title)}</text>',
        f'<rect class="badge-bg" x="{badge_x}" y="12" width="{badge_w}" height="20" rx="3" />',
        f'<text class="badge-txt" x="{badge_x + badge_w / 2:.1f}" y="26" text-anchor="middle">{_esc(badge)}</text>',
        '</g>',
    ]


def _net_header_title(net: ParsedNetwork) -> str:
    base = f"Network {net.index:02d}"
    return f"{base} — {net.title}" if net.title else base


# ---------------------------------------------------------------------------
# LAD (Ladder / KOP) recursive box-layout renderer
# ---------------------------------------------------------------------------

@dataclass
class _LadBox:
    w: float
    h: float
    pin_y: float
    draw: Callable[[float, float, list[str]], None]


def _measure_lad_node(node: LogicNode) -> _LadBox:
    if isinstance(node, Contact):
        lbl = node.operand
        w = max(76.0, len(lbl) * _CHAR_W + 24.0)
        h = 46.0
        pin_y = 28.0

        def _draw_contact(x: float, y: float, out: list[str]) -> None:
            cy = y + pin_y
            mx = x + w * 0.5
            gap = 9.0
            out.append(f'  <line class="wire" x1="{x:.1f}" y1="{cy:.1f}" x2="{mx - gap:.1f}" y2="{cy:.1f}" />')
            out.append(f'  <line class="wire" x1="{mx + gap:.1f}" y1="{cy:.1f}" x2="{x + w:.1f}" y2="{cy:.1f}" />')
            out.append(f'  <line class="sym" x1="{mx - gap:.1f}" y1="{cy - 10:.1f}" x2="{mx - gap:.1f}" y2="{cy + 10:.1f}" />')
            out.append(f'  <line class="sym" x1="{mx + gap:.1f}" y1="{cy - 10:.1f}" x2="{mx + gap:.1f}" y2="{cy + 10:.1f}" />')
            if node.negated:
                out.append(f'  <line class="sym" x1="{mx - 6:.1f}" y1="{cy + 8:.1f}" x2="{mx + 6:.1f}" y2="{cy - 8:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{mx:.1f}" y="{cy - 14:.1f}" text-anchor="middle">{_esc(lbl)}</text>')

        return _LadBox(w=w, h=h, pin_y=pin_y, draw=_draw_contact)

    if isinstance(node, EdgeContact):
        lbl = node.operand
        tag = "P" if node.kind == "FP" else "N"
        w = max(76.0, len(lbl) * _CHAR_W + 24.0)
        h = 46.0
        pin_y = 28.0

        def _draw_edge(x: float, y: float, out: list[str]) -> None:
            cy = y + pin_y
            mx = x + w * 0.5
            gap = 11.0
            out.append(f'  <line class="wire" x1="{x:.1f}" y1="{cy:.1f}" x2="{mx - gap:.1f}" y2="{cy:.1f}" />')
            out.append(f'  <line class="wire" x1="{mx + gap:.1f}" y1="{cy:.1f}" x2="{x + w:.1f}" y2="{cy:.1f}" />')
            out.append(f'  <line class="sym" x1="{mx - gap:.1f}" y1="{cy - 10:.1f}" x2="{mx - gap:.1f}" y2="{cy + 10:.1f}" />')
            out.append(f'  <line class="sym" x1="{mx + gap:.1f}" y1="{cy - 10:.1f}" x2="{mx + gap:.1f}" y2="{cy + 10:.1f}" />')
            out.append(f'  <text class="sym-accent" x="{mx:.1f}" y="{cy + 4:.1f}" text-anchor="middle">{_esc(tag)}</text>')
            out.append(f'  <text class="var-lbl" x="{mx:.1f}" y="{cy - 14:.1f}" text-anchor="middle">{_esc(lbl)}</text>')

        return _LadBox(w=w, h=h, pin_y=pin_y, draw=_draw_edge)

    if isinstance(node, CompareBox):
        left_lbl = node.left
        right_lbl = node.right
        max_val_w = max(len(left_lbl), len(right_lbl)) * _CHAR_W
        box_w = max(84.0, len(node.op) * _CHAR_W + 24.0, max_val_w + 42.0)
        hdr_h = 18.0
        box_h = 74.0
        pin_y = 28.0

        def _draw_compare(x: float, y: float, out: list[str]) -> None:
            py = y + pin_y
            in1_y = py + 17.0
            in2_y = in1_y + 17.0
            out.append(f'  <rect class="box" x="{x:.1f}" y="{y:.1f}" width="{box_w:.1f}" height="{box_h:.1f}" rx="0" />')
            out.append(f'  <rect class="box-hdr" x="{x:.1f}" y="{y:.1f}" width="{box_w:.1f}" height="{hdr_h:.1f}" rx="0" />')
            out.append(f'  <text class="box-title" x="{x + box_w * 0.5:.1f}" y="{y + 13:.1f}" text-anchor="middle">{_esc(node.op)}</text>')
            out.append(f'  <line class="wire" x1="{x:.1f}" y1="{py:.1f}" x2="{x + box_w:.1f}" y2="{py:.1f}" />')
            out.append(f'  <text class="pin-lbl" x="{x + 5:.1f}" y="{in1_y + 3.5:.1f}">IN1</text>')
            out.append(f'  <text class="var-lbl" x="{x + box_w - 6:.1f}" y="{in1_y + 3.5:.1f}" text-anchor="end">{_esc(left_lbl)}</text>')
            out.append(f'  <text class="pin-lbl" x="{x + 5:.1f}" y="{in2_y + 3.5:.1f}">IN2</text>')
            out.append(f'  <text class="var-lbl" x="{x + box_w - 6:.1f}" y="{in2_y + 3.5:.1f}" text-anchor="end">{_esc(right_lbl)}</text>')

        return _LadBox(w=box_w, h=box_h, pin_y=pin_y, draw=_draw_compare)

    if isinstance(node, Not):
        if isinstance(node.child, Contact):
            return _measure_lad_node(Contact(node.child.operand, not node.child.negated))
        inner = _measure_lad_node(node.child)
        not_w = 56.0
        gap_x = 12.0
        total_w = inner.w + gap_x + not_w
        h = max(inner.h, 46.0)
        pin_y = max(inner.pin_y, 28.0)

        def _draw_not(x: float, y: float, out: list[str]) -> None:
            iy = y + (pin_y - inner.pin_y)
            inner.draw(x, iy, out)
            py = y + pin_y
            bx = x + inner.w + gap_x
            out.append(f'  <line class="wire" x1="{x + inner.w:.1f}" y1="{py:.1f}" x2="{bx:.1f}" y2="{py:.1f}" />')
            out.append(f'  <rect class="box" x="{bx + 6:.1f}" y="{py - 12:.1f}" width="44" height="24" rx="0" />')
            out.append(f'  <text class="box-title" x="{bx + 28:.1f}" y="{py + 4:.1f}" text-anchor="middle">NOT</text>')
            out.append(f'  <line class="wire" x1="{bx:.1f}" y1="{py:.1f}" x2="{bx + 6:.1f}" y2="{py:.1f}" />')
            out.append(f'  <line class="wire" x1="{bx + 50:.1f}" y1="{py:.1f}" x2="{bx + not_w:.1f}" y2="{py:.1f}" />')

        return _LadBox(w=total_w, h=h, pin_y=pin_y, draw=_draw_not)

    if isinstance(node, And):
        children = [_measure_lad_node(ch) for ch in node.children]
        if not children:
            return _LadBox(w=24.0, h=24.0, pin_y=12.0, draw=lambda x, y, o: o.append(f'  <line class="wire" x1="{x:.1f}" y1="{y + 12:.1f}" x2="{x + 24:.1f}" y2="{y + 12:.1f}" />'))
        gap_x = 12.0
        above = max(ch.pin_y for ch in children)
        below = max(ch.h - ch.pin_y for ch in children)
        total_w = sum(ch.w for ch in children) + gap_x * (len(children) - 1)

        def _draw_and(x: float, y: float, out: list[str]) -> None:
            cx = x
            py = y + above
            for idx, ch in enumerate(children):
                ch.draw(cx, py - ch.pin_y, out)
                if idx < len(children) - 1:
                    out.append(f'  <line class="wire" x1="{cx + ch.w:.1f}" y1="{py:.1f}" x2="{cx + ch.w + gap_x:.1f}" y2="{py:.1f}" />')
                cx += ch.w + gap_x

        return _LadBox(w=total_w, h=above + below, pin_y=above, draw=_draw_and)

    if isinstance(node, Or):
        children = [_measure_lad_node(ch) for ch in node.children]
        if not children:
            return _LadBox(w=24.0, h=24.0, pin_y=12.0, draw=lambda x, y, o: o.append(f'  <line class="wire" x1="{x:.1f}" y1="{y + 12:.1f}" x2="{x + 24:.1f}" y2="{y + 12:.1f}" />'))
        pad_x = 14.0
        gap_y = 14.0
        max_cw = max(ch.w for ch in children)
        total_w = max_cw + pad_x * 2
        total_h = sum(ch.h for ch in children) + gap_y * (len(children) - 1)
        pin_y = children[0].pin_y

        def _draw_or(x: float, y: float, out: list[str]) -> None:
            cy = y
            branch_ys: list[float] = []
            for ch in children:
                bx = x + pad_x + (max_cw - ch.w) * 0.5
                ch.draw(bx, cy, out)
                by = cy + ch.pin_y
                branch_ys.append(by)
                out.append(f'  <line class="wire" x1="{x + pad_x:.1f}" y1="{by:.1f}" x2="{bx:.1f}" y2="{by:.1f}" />')
                out.append(f'  <line class="wire" x1="{bx + ch.w:.1f}" y1="{by:.1f}" x2="{x + total_w - pad_x:.1f}" y2="{by:.1f}" />')
                cy += ch.h + gap_y
            top_y = branch_ys[0]
            bot_y = branch_ys[-1]
            out.append(f'  <line class="wire" x1="{x:.1f}" y1="{top_y:.1f}" x2="{x + pad_x:.1f}" y2="{top_y:.1f}" />')
            out.append(f'  <line class="wire" x1="{x + total_w - pad_x:.1f}" y1="{top_y:.1f}" x2="{x + total_w:.1f}" y2="{top_y:.1f}" />')
            if len(branch_ys) >= 2:
                out.append(f'  <line class="wire" x1="{x + pad_x:.1f}" y1="{top_y:.1f}" x2="{x + pad_x:.1f}" y2="{bot_y:.1f}" />')
                out.append(f'  <line class="wire" x1="{x + total_w - pad_x:.1f}" y1="{top_y:.1f}" x2="{x + total_w - pad_x:.1f}" y2="{bot_y:.1f}" />')

        return _LadBox(w=total_w, h=total_h, pin_y=pin_y, draw=_draw_or)

    # Xor
    children = [_measure_lad_node(ch) for ch in node.children]
    gap_y = 14.0
    max_cw = max((ch.w for ch in children), default=40.0)
    box_w = 52.0
    stub = 14.0
    total_w = max_cw + stub * 2 + box_w
    total_h = max(54.0, sum(ch.h for ch in children) + gap_y * max(0, len(children) - 1))
    pin_y = children[0].pin_y if children else 27.0

    def _draw_xor(x: float, y: float, out: list[str]) -> None:
        cy = y
        bx = x + max_cw + stub
        ys: list[float] = []
        for ch in children:
            cx = x + (max_cw - ch.w)
            ch.draw(cx, cy, out)
            by = cy + ch.pin_y
            ys.append(by)
            out.append(f'  <line class="wire" x1="{cx + ch.w:.1f}" y1="{by:.1f}" x2="{bx:.1f}" y2="{by:.1f}" />')
            cy += ch.h + gap_y
        top_b = y + 4.0
        bot_b = y + total_h - 4.0
        out.append(f'  <rect class="box" x="{bx:.1f}" y="{top_b:.1f}" width="{box_w:.1f}" height="{bot_b - top_b:.1f}" rx="0" />')
        out.append(f'  <text class="box-title" x="{bx + box_w * 0.5:.1f}" y="{(top_b + bot_b) * 0.5 + 4:.1f}" text-anchor="middle">XOR</text>')
        out.append(f'  <line class="wire" x1="{bx + box_w:.1f}" y1="{y + pin_y:.1f}" x2="{x + total_w:.1f}" y2="{y + pin_y:.1f}" />')

    return _LadBox(w=total_w, h=total_h, pin_y=pin_y, draw=_draw_xor)


def _measure_lad_output(out_node: OutputNode) -> _LadBox:
    if isinstance(out_node, Coil):
        lbl = out_node.operand
        w = max(84.0, len(lbl) * _CHAR_W + 24.0)
        h = 46.0
        pin_y = 28.0
        tag = "" if out_node.kind == "=" else out_node.kind

        def _draw_coil(x: float, y: float, out: list[str]) -> None:
            cy = y + pin_y
            mx = x + w * 0.5
            arc_dx = 8.0
            gap = 15.0
            out.append(f'  <line class="wire" x1="{x:.1f}" y1="{cy:.1f}" x2="{mx - gap:.1f}" y2="{cy:.1f}" />')
            out.append(f'  <line class="wire" x1="{mx + gap:.1f}" y1="{cy:.1f}" x2="{x + w:.1f}" y2="{cy:.1f}" />')
            out.append(f'  <path class="sym" d="M {mx - arc_dx:.1f} {cy - 11:.1f} A 12 12 0 0 0 {mx - arc_dx:.1f} {cy + 11:.1f}" />')
            out.append(f'  <path class="sym" d="M {mx + arc_dx:.1f} {cy - 11:.1f} A 12 12 0 0 1 {mx + arc_dx:.1f} {cy + 11:.1f}" />')
            if tag:
                out.append(f'  <text class="sym-accent" x="{mx:.1f}" y="{cy + 4:.1f}" text-anchor="middle">{_esc(tag)}</text>')
            out.append(f'  <text class="var-lbl" x="{mx:.1f}" y="{cy - 15:.1f}" text-anchor="middle">{_esc(lbl)}</text>')

        return _LadBox(w=w, h=h, pin_y=pin_y, draw=_draw_coil)

    if isinstance(out_node, CounterBox):
        pv_lbl = out_node.preset or ""
        pv_w = (len(pv_lbl) * _CHAR_W + 16.0) if pv_lbl else 0.0
        box_w = max(84.0, len(out_node.counter) * _CHAR_W + 24.0)
        total_w = pv_w + box_w + 18.0
        bh = 50.0 if pv_lbl else 36.0
        h = 74.0 if pv_lbl else 58.0
        pin_y = 40.0

        def _draw_counter(x: float, y: float, out: list[str]) -> None:
            bx = x + pv_w
            by = y + 18.0
            py = y + pin_y
            out.append(f'  <line class="wire" x1="{x:.1f}" y1="{py:.1f}" x2="{bx:.1f}" y2="{py:.1f}" />')
            out.append(f'  <rect class="box" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{bh:.1f}" rx="0" />')
            out.append(f'  <rect class="box-hdr" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="18" rx="0" />')
            out.append(f'  <text class="box-title" x="{bx + box_w * 0.5:.1f}" y="{by + 13:.1f}" text-anchor="middle">{_esc(out_node.kind)}</text>')
            out.append(f'  <text class="var-lbl" x="{bx + box_w * 0.5:.1f}" y="{by - 5:.1f}" text-anchor="middle">{_esc(out_node.counter)}</text>')
            out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{py + 3:.1f}">{_esc(out_node.kind)}</text>')
            if pv_lbl:
                pv_y = by + 39.0
                out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{pv_y + 3:.1f}">PV</text>')
                out.append(f'  <line class="wire" x1="{bx - 12:.1f}" y1="{pv_y:.1f}" x2="{bx:.1f}" y2="{pv_y:.1f}" />')
                out.append(f'  <text class="var-lbl" x="{bx - 15:.1f}" y="{pv_y + 3.5:.1f}" text-anchor="end">{_esc(pv_lbl)}</text>')
            out.append(f'  <line class="wire" x1="{bx + box_w:.1f}" y1="{py:.1f}" x2="{x + total_w:.1f}" y2="{py:.1f}" />')

        return _LadBox(w=total_w, h=h, pin_y=pin_y, draw=_draw_counter)

    if isinstance(out_node, MoveBox):
        in_lbl = out_node.src
        out_lbl = out_node.dst
        eno_lbl = out_node.eno_target
        left_w = (len(in_lbl) * _CHAR_W + 16.0) if in_lbl else 0.0
        right_w = max(len(out_lbl), len(eno_lbl)) * _CHAR_W + 16.0
        box_w = max(76.0, len("MOVE") * _CHAR_W + 28.0)
        hdr_h = 18.0
        bh = 52.0
        h = 62.0
        pin_y = 32.0
        total_w = left_w + box_w + right_w

        def _draw_move(x: float, y: float, out: list[str]) -> None:
            bx = x + left_w
            by = y + 4.0
            py = y + pin_y
            in_y = by + 40.0
            out.append(f'  <line class="wire" x1="{x:.1f}" y1="{py:.1f}" x2="{bx:.1f}" y2="{py:.1f}" />')
            out.append(f'  <rect class="box" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{bh:.1f}" rx="0" />')
            out.append(f'  <rect class="box-hdr" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{hdr_h:.1f}" rx="0" />')
            out.append(f'  <text class="box-title" x="{bx + box_w * 0.5:.1f}" y="{by + 13:.1f}" text-anchor="middle">MOVE</text>')
            if out_node.en_gated:
                out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{py + 3:.1f}">EN</text>')
                out.append(f'  <text class="pin-lbl" x="{bx + box_w - 5:.1f}" y="{py + 3:.1f}" text-anchor="end">ENO</text>')
            out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{in_y + 3:.1f}">IN</text>')
            out.append(f'  <line class="wire" x1="{bx - 12:.1f}" y1="{in_y:.1f}" x2="{bx:.1f}" y2="{in_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx - 15:.1f}" y="{in_y + 3.5:.1f}" text-anchor="end">{_esc(in_lbl)}</text>')
            out.append(f'  <text class="pin-lbl" x="{bx + box_w - 5:.1f}" y="{in_y + 3:.1f}" text-anchor="end">OUT</text>')
            out.append(f'  <line class="wire" x1="{bx + box_w:.1f}" y1="{in_y:.1f}" x2="{bx + box_w + 12:.1f}" y2="{in_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx + box_w + 15:.1f}" y="{in_y + 3.5:.1f}">{_esc(out_lbl)}</text>')
            out.append(f'  <line class="wire" x1="{bx + box_w:.1f}" y1="{py:.1f}" x2="{x + total_w:.1f}" y2="{py:.1f}" />')
            if eno_lbl:
                out.append(f'  <text class="var-lbl" x="{bx + box_w + 15:.1f}" y="{py - 4:.1f}">{_esc(eno_lbl)}</text>')

        return _LadBox(w=total_w, h=h, pin_y=pin_y, draw=_draw_move)

    if isinstance(out_node, ConvertBox):
        in_lbl = out_node.src
        out_lbl = out_node.dst
        eno_lbl = out_node.eno_target
        left_w = (len(in_lbl) * _CHAR_W + 16.0) if in_lbl else 0.0
        right_w = max(len(out_lbl), len(eno_lbl)) * _CHAR_W + 16.0
        box_w = max(76.0, len(out_node.op) * _CHAR_W + 28.0)
        hdr_h = 18.0
        bh = 52.0
        h = 62.0
        pin_y = 32.0
        total_w = left_w + box_w + right_w

        def _draw_conv(x: float, y: float, out: list[str]) -> None:
            bx = x + left_w
            by = y + 4.0
            py = y + pin_y
            in_y = by + 40.0
            out.append(f'  <line class="wire" x1="{x:.1f}" y1="{py:.1f}" x2="{bx:.1f}" y2="{py:.1f}" />')
            out.append(f'  <rect class="box" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{bh:.1f}" rx="0" />')
            out.append(f'  <rect class="box-hdr" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{hdr_h:.1f}" rx="0" />')
            out.append(f'  <text class="box-title" x="{bx + box_w * 0.5:.1f}" y="{by + 13:.1f}" text-anchor="middle">{_esc(out_node.op)}</text>')
            if out_node.en_gated:
                out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{py + 3:.1f}">EN</text>')
                out.append(f'  <text class="pin-lbl" x="{bx + box_w - 5:.1f}" y="{py + 3:.1f}" text-anchor="end">ENO</text>')
            out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{in_y + 3:.1f}">IN</text>')
            out.append(f'  <line class="wire" x1="{bx - 12:.1f}" y1="{in_y:.1f}" x2="{bx:.1f}" y2="{in_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx - 15:.1f}" y="{in_y + 3.5:.1f}" text-anchor="end">{_esc(in_lbl)}</text>')
            out.append(f'  <text class="pin-lbl" x="{bx + box_w - 5:.1f}" y="{in_y + 3:.1f}" text-anchor="end">OUT</text>')
            out.append(f'  <line class="wire" x1="{bx + box_w:.1f}" y1="{in_y:.1f}" x2="{bx + box_w + 12:.1f}" y2="{in_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx + box_w + 15:.1f}" y="{in_y + 3.5:.1f}">{_esc(out_lbl)}</text>')
            out.append(f'  <line class="wire" x1="{bx + box_w:.1f}" y1="{py:.1f}" x2="{x + total_w:.1f}" y2="{py:.1f}" />')
            if eno_lbl:
                out.append(f'  <text class="var-lbl" x="{bx + box_w + 15:.1f}" y="{py - 4:.1f}">{_esc(eno_lbl)}</text>')

        return _LadBox(w=total_w, h=h, pin_y=pin_y, draw=_draw_conv)

    if isinstance(out_node, MathBox):
        l_lbl = out_node.left
        r_lbl = out_node.right
        out_lbl = out_node.out
        eno_lbl = out_node.eno_target
        left_w = max(len(l_lbl), len(r_lbl)) * _CHAR_W + 16.0
        right_w = max(len(out_lbl), len(eno_lbl)) * _CHAR_W + 16.0
        box_w = max(84.0, len(out_node.op) * _CHAR_W + 28.0)
        hdr_h = 18.0
        bh = 68.0
        h = 78.0
        pin_y = 32.0
        total_w = left_w + box_w + right_w

        def _draw_math(x: float, y: float, out: list[str]) -> None:
            bx = x + left_w
            by = y + 4.0
            py = y + pin_y
            in1_y = by + 40.0
            in2_y = by + 56.0
            out.append(f'  <line class="wire" x1="{x:.1f}" y1="{py:.1f}" x2="{bx:.1f}" y2="{py:.1f}" />')
            out.append(f'  <rect class="box" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{bh:.1f}" rx="0" />')
            out.append(f'  <rect class="box-hdr" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{hdr_h:.1f}" rx="0" />')
            out.append(f'  <text class="box-title" x="{bx + box_w * 0.5:.1f}" y="{by + 13:.1f}" text-anchor="middle">{_esc(out_node.op)}</text>')
            if out_node.en_gated:
                out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{py + 3:.1f}">EN</text>')
                out.append(f'  <text class="pin-lbl" x="{bx + box_w - 5:.1f}" y="{py + 3:.1f}" text-anchor="end">ENO</text>')
            out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{in1_y + 3:.1f}">IN1</text>')
            out.append(f'  <line class="wire" x1="{bx - 12:.1f}" y1="{in1_y:.1f}" x2="{bx:.1f}" y2="{in1_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx - 15:.1f}" y="{in1_y + 3.5:.1f}" text-anchor="end">{_esc(l_lbl)}</text>')
            out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{in2_y + 3:.1f}">IN2</text>')
            out.append(f'  <line class="wire" x1="{bx - 12:.1f}" y1="{in2_y:.1f}" x2="{bx:.1f}" y2="{in2_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx - 15:.1f}" y="{in2_y + 3.5:.1f}" text-anchor="end">{_esc(r_lbl)}</text>')
            out.append(f'  <text class="pin-lbl" x="{bx + box_w - 5:.1f}" y="{in1_y + 3:.1f}" text-anchor="end">OUT</text>')
            out.append(f'  <line class="wire" x1="{bx + box_w:.1f}" y1="{in1_y:.1f}" x2="{bx + box_w + 12:.1f}" y2="{in1_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx + box_w + 15:.1f}" y="{in1_y + 3.5:.1f}">{_esc(out_lbl)}</text>')
            out.append(f'  <line class="wire" x1="{bx + box_w:.1f}" y1="{py:.1f}" x2="{x + total_w:.1f}" y2="{py:.1f}" />')
            if eno_lbl:
                out.append(f'  <text class="var-lbl" x="{bx + box_w + 15:.1f}" y="{py - 4:.1f}">{_esc(eno_lbl)}</text>')

        return _LadBox(w=total_w, h=h, pin_y=pin_y, draw=_draw_math)

    # TimerBox
    tv_lbl = out_node.preset or ""
    rst_lbl = out_node.reset or ""
    q_lbl = out_node.q_out or ""
    left_len = max(len(tv_lbl), len(rst_lbl))
    tv_w = (left_len * _CHAR_W + 16.0) if left_len else 0.0
    right_w = (len(q_lbl) * _CHAR_W + 16.0) if q_lbl else 18.0
    box_w = max(84.0, len(out_node.timer) * _CHAR_W + 24.0)
    total_w = tv_w + box_w + right_w
    bh = 66.0 if rst_lbl else 50.0
    h = 90.0 if rst_lbl else 74.0
    pin_y = 40.0

    def _draw_timer(x: float, y: float, out: list[str]) -> None:
        bx = x + tv_w
        by = y + 18.0
        py = y + pin_y
        tv_y = by + 39.0
        out.append(f'  <line class="wire" x1="{x:.1f}" y1="{py:.1f}" x2="{bx:.1f}" y2="{py:.1f}" />')
        out.append(f'  <rect class="box" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{bh:.1f}" rx="0" />')
        out.append(f'  <rect class="box-hdr" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="18" rx="0" />')
        out.append(f'  <text class="box-title" x="{bx + box_w * 0.5:.1f}" y="{by + 13:.1f}" text-anchor="middle">{_esc(out_node.kind)}</text>')
        out.append(f'  <text class="var-lbl" x="{bx + box_w * 0.5:.1f}" y="{by - 5:.1f}" text-anchor="middle">{_esc(out_node.timer)}</text>')
        out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{py + 3:.1f}">S</text>')
        out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{tv_y + 3:.1f}">TV</text>')
        if tv_lbl:
            out.append(f'  <line class="wire" x1="{bx - 12:.1f}" y1="{tv_y:.1f}" x2="{bx:.1f}" y2="{tv_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx - 15:.1f}" y="{tv_y + 3.5:.1f}" text-anchor="end">{_esc(tv_lbl)}</text>')
        if rst_lbl:
            rst_y = tv_y + 16.0
            out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{rst_y + 3:.1f}">R</text>')
            out.append(f'  <line class="wire" x1="{bx - 12:.1f}" y1="{rst_y:.1f}" x2="{bx:.1f}" y2="{rst_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx - 15:.1f}" y="{rst_y + 3.5:.1f}" text-anchor="end">{_esc(rst_lbl)}</text>')
        if q_lbl:
            out.append(f'  <text class="pin-lbl" x="{bx + box_w - 5:.1f}" y="{py + 3:.1f}" text-anchor="end">Q</text>')
            out.append(f'  <text class="var-lbl" x="{bx + box_w + 15:.1f}" y="{py - 4:.1f}">{_esc(q_lbl)}</text>')
        out.append(f'  <line class="wire" x1="{bx + box_w:.1f}" y1="{py:.1f}" x2="{x + total_w:.1f}" y2="{py:.1f}" />')

    return _LadBox(w=total_w, h=h, pin_y=pin_y, draw=_draw_timer)


def _lad_natural_width(net: ParsedNetwork) -> int:
    if not net.is_graphical or not net.rungs:
        return 520

    rail_pad = 22.0
    mid_gap = 28.0
    max_cond_w = 0.0
    max_out_w = 0.0
    for rung in net.rungs:
        cond_box = _measure_lad_node(rung.condition) if rung.condition is not None else None
        out_boxes = [_measure_lad_output(o) for o in rung.outputs]
        max_cond_w = max(max_cond_w, cond_box.w if cond_box else 32.0)
        max_out_w = max(max_out_w, max((ob.w for ob in out_boxes), default=84.0))

    left_rail_x = float(_MARGIN_X + 8)
    right_rail_x = left_rail_x + rail_pad + max_cond_w + mid_gap + max_out_w + rail_pad
    return max(520, round(right_rail_x + _MARGIN_X + 8))


def compute_block_lad_width(
    networks: list[ParsedNetwork],
    *,
    min_width: int = _MIN_LAD_WIDTH,
    outlier_cap: int = 1400,
) -> int:
    """Return the shared width for normal networks in a LAD block."""
    normal_widths = [
        width
        for net in networks
        if net.is_graphical and net.rungs
        and (width := _lad_natural_width(net)) <= outlier_cap
    ]
    return max(min_width, max(normal_widths, default=min_width))


def render_lad_svg(net: ParsedNetwork, theme: str = "light", min_width: int = _MIN_LAD_WIDTH) -> str:
    """Render a graphical :class:`ParsedNetwork` as an IEC 61131-3 LAD SVG."""
    if not net.is_graphical or not net.rungs:
        return ""

    css = _theme_css(theme)
    rail_pad = 22.0
    mid_gap = 28.0
    rung_layouts: list[tuple[_LadBox | None, list[_LadBox], float, float]] = []
    max_cond_w = 0.0
    max_out_w = 0.0

    for rung in net.rungs:
        cond_box = _measure_lad_node(rung.condition) if rung.condition is not None else None
        out_boxes = [_measure_lad_output(o) for o in rung.outputs]
        cw = cond_box.w if cond_box else 32.0
        ow = max((ob.w for ob in out_boxes), default=84.0)
        max_cond_w = max(max_cond_w, cw)
        max_out_w = max(max_out_w, ow)
        ch = cond_box.h if cond_box else 24.0
        oh = (sum(ob.h for ob in out_boxes) + 12.0 * max(0, len(out_boxes) - 1)) if out_boxes else 24.0
        rung_layouts.append((cond_box, out_boxes, ch, oh))

    left_rail_x = float(_MARGIN_X + 8)
    right_rail_x = left_rail_x + rail_pad + max_cond_w + mid_gap + max_out_w + rail_pad
    natural_width = max(520, round(right_rail_x + _MARGIN_X + 8))
    svg_w = max(natural_width, min_width)
    right_rail_x = float(svg_w - _MARGIN_X - 8)

    y_cursor = float(_HEADER_H + 14)
    band_positions: list[tuple[float, float, float, float]] = []
    for cond_box, out_boxes, ch, oh in rung_layouts:
        cond_above = cond_box.pin_y if cond_box is not None else 12.0
        cond_below = (cond_box.h - cond_box.pin_y) if cond_box is not None else 12.0
        out_above = out_boxes[0].pin_y if out_boxes else 12.0
        out_below = (oh - out_boxes[0].pin_y) if out_boxes else 12.0
        rail_above = max(cond_above, out_above)
        rail_below = max(cond_below, out_below)
        bh = max(rail_above + rail_below, 46.0)
        band_positions.append((y_cursor, bh, rail_above, rail_below))
        y_cursor += bh + _BAND_GAP

    svg_h = max(120, round(y_cursor - _BAND_GAP + 12))
    parts = _svg_open(svg_w, svg_h, css, _net_header_title(net), "LAD")

    # Left & right power rails
    rail_top = _HEADER_H + 10.0
    rail_bot = svg_h - 10.0
    parts.append(f'  <line class="rail" x1="{left_rail_x:.1f}" y1="{rail_top:.1f}" x2="{left_rail_x:.1f}" y2="{rail_bot:.1f}" />')
    parts.append(f'  <line class="rail" x1="{right_rail_x:.1f}" y1="{rail_top:.1f}" x2="{right_rail_x:.1f}" y2="{rail_bot:.1f}" />')

    out_col_x = right_rail_x - rail_pad - max_out_w
    split_x = out_col_x - 14.0

    for idx, ((cond_box, out_boxes, ch, oh), (band_y, band_h, rail_above, rail_below)) in enumerate(zip(rung_layouts, band_positions)):
        if idx > 0:
            sep_y = band_y - _BAND_GAP * 0.5
            parts.append(
                f'  <line class="sep" x1="{left_rail_x + 6:.1f}" y1="{sep_y:.1f}" '
                f'x2="{right_rail_x - 6:.1f}" y2="{sep_y:.1f}" />'
            )

        main_y = band_y + rail_above + max(0.0, (band_h - (rail_above + rail_below)) * 0.5)
        out_start_y = (main_y - out_boxes[0].pin_y) if out_boxes else (main_y - 12.0)
        out_ys: list[float] = []
        oy = out_start_y
        for ob in out_boxes:
            ox = right_rail_x - rail_pad - ob.w
            ob.draw(ox, oy, parts)
            py = oy + ob.pin_y
            out_ys.append(py)
            parts.append(f'  <line class="wire" x1="{ox + ob.w:.1f}" y1="{py:.1f}" x2="{right_rail_x:.1f}" y2="{py:.1f}" />')
            parts.append(f'  <line class="wire" x1="{split_x:.1f}" y1="{py:.1f}" x2="{ox:.1f}" y2="{py:.1f}" />')
            oy += ob.h + 12.0

        if len(out_ys) >= 2:
            parts.append(f'  <line class="wire" x1="{split_x:.1f}" y1="{out_ys[0]:.1f}" x2="{split_x:.1f}" y2="{out_ys[-1]:.1f}" />')

        if cond_box is not None:
            cond_top_y = main_y - cond_box.pin_y
            cond_x = left_rail_x + rail_pad
            cond_box.draw(cond_x, cond_top_y, parts)
            cond_py = cond_top_y + cond_box.pin_y
            parts.append(f'  <line class="wire" x1="{left_rail_x:.1f}" y1="{cond_py:.1f}" x2="{cond_x:.1f}" y2="{cond_py:.1f}" />')
            if abs(cond_py - main_y) < 1.0:
                parts.append(f'  <line class="wire" x1="{cond_x + cond_box.w:.1f}" y1="{cond_py:.1f}" x2="{split_x:.1f}" y2="{main_y:.1f}" />')
            else:
                jog_x = split_x - 10.0
                parts.append(
                    f'  <polyline class="wire" points="{cond_x + cond_box.w:.1f},{cond_py:.1f} '
                    f'{jog_x:.1f},{cond_py:.1f} {jog_x:.1f},{main_y:.1f} {split_x:.1f},{main_y:.1f}" />'
                )
        else:
            parts.append(f'  <line class="wire" x1="{left_rail_x:.1f}" y1="{main_y:.1f}" x2="{split_x:.1f}" y2="{main_y:.1f}" />')

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


# ---------------------------------------------------------------------------
# FBD (Function Block Diagram / FUP) rail-free tree renderer
# ---------------------------------------------------------------------------

@dataclass
class _FbdTree:
    w: float
    h: float
    out_y: float
    draw: Callable[[float, float, list[str]], None]
    in_x_offset: float = 0.0


def _fbd_gate_symbol(node: LogicNode) -> str:
    if isinstance(node, And):
        return "&"
    if isinstance(node, Or):
        return ">=1"
    if isinstance(node, Xor):
        return "=1"
    return "NOT"


def _measure_fbd_expr(node: LogicNode, *, as_root: bool = False) -> _FbdTree:
    """Measure an FBD expression subtree; negated Contact children use pin bubbles."""
    if isinstance(node, Contact):
        lbl = node.operand
        lbl_w = len(lbl) * _CHAR_W + 28.0
        if not as_root:
            return _FbdTree(
                w=lbl_w,
                h=24.0,
                out_y=12.0,
                draw=lambda x, y, o: o.append(
                    f'  <text class="var-lbl" x="{x + lbl_w - 6:.1f}" y="{y + 16:.1f}" text-anchor="end">{_esc(lbl)}</text>'
                ),
            )
        # Standalone root contact directly feeding an output coil/timer
        def _draw_leaf(x: float, y: float, o: list[str]) -> None:
            py = y + 12.0
            o.append(f'  <text class="var-lbl" x="{x + lbl_w - 22:.1f}" y="{py + 4:.1f}" text-anchor="end">{_esc(lbl)}</text>')
            if node.negated:
                o.append(f'  <line class="wire" x1="{x + lbl_w - 18:.1f}" y1="{py:.1f}" x2="{x + lbl_w - 8:.1f}" y2="{py:.1f}" />')
                o.append(f'  <circle class="neg-dot" cx="{x + lbl_w - 4:.1f}" cy="{py:.1f}" r="4" />')
            else:
                o.append(f'  <line class="wire" x1="{x + lbl_w - 18:.1f}" y1="{py:.1f}" x2="{x + lbl_w:.1f}" y2="{py:.1f}" />')

        return _FbdTree(w=lbl_w, h=24.0, out_y=12.0, draw=_draw_leaf)

    if isinstance(node, EdgeContact):
        lbl = node.operand
        tag = "P" if node.kind == "FP" else "N"
        lbl_w = len(lbl) * _CHAR_W + 12.0
        stub_w = 10.0
        box_w = 28.0
        box_h = 26.0
        h = 28.0
        out_y = 14.0
        total_w = lbl_w + stub_w + box_w

        def _draw_edge(x: float, y: float, o: list[str]) -> None:
            py = y + out_y
            bx = x + lbl_w + stub_w
            o.append(f'  <text class="var-lbl" x="{x + lbl_w - 4:.1f}" y="{py + 4:.1f}" text-anchor="end">{_esc(lbl)}</text>')
            o.append(f'  <line class="wire" x1="{x + lbl_w:.1f}" y1="{py:.1f}" x2="{bx:.1f}" y2="{py:.1f}" />')
            o.append(f'  <rect class="box" x="{bx:.1f}" y="{py - box_h * 0.5:.1f}" width="{box_w:.1f}" height="{box_h:.1f}" rx="0" />')
            o.append(f'  <text class="sym-accent" x="{bx + box_w * 0.5:.1f}" y="{py + 4:.1f}" text-anchor="middle">{_esc(tag)}</text>')

        return _FbdTree(w=total_w, h=h, out_y=out_y, draw=_draw_edge)

    if isinstance(node, CompareBox):
        left_lbl = node.left
        right_lbl = node.right
        max_lbl_len = max(len(left_lbl), len(right_lbl))
        lbl_w = (max_lbl_len * _CHAR_W + 16.0) if max_lbl_len > 0 else 0.0
        box_w = max(72.0, len(node.op) * _CHAR_W + 24.0)
        hdr_h = 18.0
        bh = 56.0
        h = 62.0
        out_y = 40.0

        def _draw_compare(x: float, y: float, o: list[str]) -> None:
            bx = x + lbl_w
            by = y + 3.0
            in1_y = by + 28.0
            in2_y = by + 45.0
            o.append(f'  <rect class="box" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{bh:.1f}" rx="0" />')
            o.append(f'  <rect class="box-hdr" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{hdr_h:.1f}" rx="0" />')
            o.append(f'  <text class="box-title" x="{bx + box_w * 0.5:.1f}" y="{by + 13:.1f}" text-anchor="middle">{_esc(node.op)}</text>')
            o.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{in1_y + 3.5:.1f}">IN1</text>')
            o.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{in2_y + 3.5:.1f}">IN2</text>')
            o.append(f'  <line class="wire" x1="{bx - 10:.1f}" y1="{in1_y:.1f}" x2="{bx:.1f}" y2="{in1_y:.1f}" />')
            o.append(f'  <text class="var-lbl" x="{bx - 14:.1f}" y="{in1_y + 3.5:.1f}" text-anchor="end">{_esc(left_lbl)}</text>')
            o.append(f'  <line class="wire" x1="{bx - 10:.1f}" y1="{in2_y:.1f}" x2="{bx:.1f}" y2="{in2_y:.1f}" />')
            o.append(f'  <text class="var-lbl" x="{bx - 14:.1f}" y="{in2_y + 3.5:.1f}" text-anchor="end">{_esc(right_lbl)}</text>')

        return _FbdTree(w=lbl_w + box_w, h=h, out_y=out_y, draw=_draw_compare, in_x_offset=lbl_w)

    if isinstance(node, Not):
        if isinstance(node.child, Contact):
            return _measure_fbd_expr(Contact(node.child.operand, not node.child.negated), as_root=as_root)
        children_info: list[tuple[LogicNode, bool, _FbdTree]] = [(node.child, False, _measure_fbd_expr(node.child))]
    else:
        raw_children = node.children
        children_info = []
        for ch in raw_children:
            if isinstance(ch, Contact):
                children_info.append((ch, ch.negated, _measure_fbd_expr(ch)))
            else:
                children_info.append((ch, False, _measure_fbd_expr(ch)))

    sym = _fbd_gate_symbol(node)
    box_w = 56.0
    hdr_h = 20.0
    pin_step = 22.0
    gap_x = 34.0
    gap_y = 8.0

    max_cw = max((ci[2].w for ci in children_info), default=40.0)
    total_ch = sum(ci[2].h for ci in children_info) + gap_y * max(0, len(children_info) - 1)
    min_box_h = hdr_h + max(1, len(children_info)) * pin_step + 8.0
    box_h = max(min_box_h, total_ch if len(children_info) == 1 else min_box_h)
    total_h = max(box_h, total_ch)
    total_w = max_cw + gap_x + box_w

    # Align gate box vertically around midpoint of child outputs
    child_centers: list[float] = []
    cy_scan = (total_h - total_ch) * 0.5
    for _ch, _neg, ct in children_info:
        child_centers.append(cy_scan + ct.out_y)
        cy_scan += ct.h + gap_y
    out_y = (sum(child_centers) / len(child_centers)) if child_centers else total_h * 0.5
    box_top_offset = max(0.0, min(total_h - box_h, out_y - hdr_h - (box_h - hdr_h) * 0.5))
    out_y = box_top_offset + hdr_h + (box_h - hdr_h) * 0.5

    def _draw_gate(x: float, y: float, out: list[str]) -> None:
        bx = x + max_cw + gap_x
        by = y + box_top_offset
        out.append(f'  <rect class="box" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{box_h:.1f}" rx="0" />')
        out.append(f'  <rect class="box-hdr" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{hdr_h:.1f}" rx="0" />')
        out.append(f'  <text class="box-title" x="{bx + box_w * 0.5:.1f}" y="{by + 14:.1f}" text-anchor="middle">{_esc(sym)}</text>')

        n_in = len(children_info)
        pin_ys = [by + hdr_h + (box_h - hdr_h) * ((i + 0.5) / max(1, n_in)) for i in range(n_in)]

        # Partition edges for concentric non-crossing mid_x nesting
        cy = y + (total_h - total_ch) * 0.5
        edge_meta: list[tuple[int, float, float, float, bool]] = []
        for idx, (_ch, is_neg, ct) in enumerate(children_info):
            cx = x + (max_cw - ct.w)
            ct.draw(cx, cy, out)
            src_y = cy + ct.out_y
            dst_y = pin_ys[idx]
            edge_meta.append((idx, cx + ct.w, src_y, dst_y, is_neg))
            cy += ct.h + gap_y

        down_e = sorted([e for e in edge_meta if e[2] < e[3] - 0.5], key=lambda e: e[2])
        flat_e = [e for e in edge_meta if abs(e[2] - e[3]) <= 0.5]
        up_e = sorted([e for e in edge_meta if e[2] > e[3] + 0.5], key=lambda e: -e[2])

        def _route(src_x: float, src_y: float, dst_y: float, is_neg: bool, mid_x: float | None) -> None:
            end_x = bx - 8.0 if is_neg else bx
            if is_neg:
                out.append(f'  <circle class="neg-dot" cx="{bx - 4.0:.1f}" cy="{dst_y:.1f}" r="4" />')
            if mid_x is None:
                out.append(f'  <polyline class="wire" points="{src_x:.1f},{src_y:.1f} {end_x:.1f},{dst_y:.1f}" />')
            else:
                out.append(
                    f'  <polyline class="wire" points="{src_x:.1f},{src_y:.1f} {mid_x:.1f},{src_y:.1f} '
                    f'{mid_x:.1f},{dst_y:.1f} {end_x:.1f},{dst_y:.1f}" />'
                )

        for _idx, sx, sy, dy, is_neg in flat_e:
            _route(sx, sy, dy, is_neg, None)

        for half in (down_e, up_e):
            if not half:
                continue
            count = len(half)
            for k, (_idx, sx, sy, dy, is_neg) in enumerate(half):
                ch_l = sx + 6.0
                ch_r = max(ch_l + 6.0, bx - 14.0)
                if count == 1:
                    mx = (ch_l + ch_r) * 0.5
                else:
                    mx = ch_r - (k / float(count - 1)) * (ch_r - ch_l)
                _route(sx, sy, dy, is_neg, mx)

    return _FbdTree(w=total_w, h=total_h, out_y=out_y, draw=_draw_gate)


def _measure_fbd_output(out_node: OutputNode) -> _FbdTree:
    if isinstance(out_node, Coil):
        lbl = out_node.operand
        box_w = max(56.0, len(lbl) * _CHAR_W + 18.0)
        box_h = 42.0
        h = 56.0
        out_y = 38.0

        def _draw_coil(x: float, y: float, out: list[str]) -> None:
            by = y + 14.0
            out.append(f'  <rect class="box" x="{x:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{box_h:.1f}" rx="0" />')
            out.append(f'  <rect class="box-hdr" x="{x:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="18" rx="0" />')
            out.append(f'  <text class="box-title" x="{x + box_w * 0.5:.1f}" y="{by + 13:.1f}" text-anchor="middle">{_esc(out_node.kind)}</text>')
            out.append(f'  <text class="var-lbl" x="{x + box_w * 0.5:.1f}" y="{by - 4:.1f}" text-anchor="middle">{_esc(lbl)}</text>')

        return _FbdTree(w=box_w, h=h, out_y=out_y, draw=_draw_coil)

    if isinstance(out_node, CounterBox):
        pv_lbl = out_node.preset or ""
        pv_w = (len(pv_lbl) * _CHAR_W + 16.0) if pv_lbl else 0.0
        box_w = max(72.0, len(out_node.counter) * _CHAR_W + 20.0)
        bh = 52.0 if pv_lbl else 38.0
        h = 72.0 if pv_lbl else 56.0
        out_y = 42.0

        def _draw_counter(x: float, y: float, out: list[str]) -> None:
            bx = x + pv_w
            by = y + 16.0
            out.append(f'  <rect class="box" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{bh:.1f}" rx="0" />')
            out.append(f'  <rect class="box-hdr" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="18" rx="0" />')
            out.append(f'  <text class="box-title" x="{bx + box_w * 0.5:.1f}" y="{by + 13:.1f}" text-anchor="middle">{_esc(out_node.kind)}</text>')
            out.append(f'  <text class="var-lbl" x="{bx + box_w * 0.5:.1f}" y="{by - 4:.1f}" text-anchor="middle">{_esc(out_node.counter)}</text>')
            out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{y + out_y + 3.5:.1f}">{_esc(out_node.kind)}</text>')
            if pv_lbl:
                pv_y = by + 40.0
                out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{pv_y + 3:.1f}">PV</text>')
                out.append(f'  <line class="wire" x1="{bx - 10:.1f}" y1="{pv_y:.1f}" x2="{bx:.1f}" y2="{pv_y:.1f}" />')
                out.append(f'  <text class="var-lbl" x="{bx - 14:.1f}" y="{pv_y + 3.5:.1f}" text-anchor="end">{_esc(pv_lbl)}</text>')

        return _FbdTree(w=pv_w + box_w, h=h, out_y=out_y, draw=_draw_counter, in_x_offset=pv_w)

    if isinstance(out_node, MoveBox):
        in_lbl = out_node.src
        out_lbl = out_node.dst
        eno_lbl = out_node.eno_target
        left_w = (len(in_lbl) * _CHAR_W + 16.0) if in_lbl else 0.0
        right_w = max(len(out_lbl), len(eno_lbl)) * _CHAR_W + 16.0
        box_w = max(76.0, len("MOVE") * _CHAR_W + 24.0)
        bh = 52.0
        h = 64.0
        out_y = 36.0

        def _draw_move_fbd(x: float, y: float, out: list[str]) -> None:
            bx = x + left_w
            by = y + 8.0
            en_y = y + out_y
            in_y = by + 40.0
            out.append(f'  <rect class="box" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{bh:.1f}" rx="0" />')
            out.append(f'  <rect class="box-hdr" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="18" rx="0" />')
            out.append(f'  <text class="box-title" x="{bx + box_w * 0.5:.1f}" y="{by + 13:.1f}" text-anchor="middle">MOVE</text>')
            if out_node.en_gated:
                out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{en_y + 3.5:.1f}">EN</text>')
                out.append(f'  <text class="pin-lbl" x="{bx + box_w - 5:.1f}" y="{en_y + 3.5:.1f}" text-anchor="end">ENO</text>')
                if eno_lbl:
                    out.append(f'  <line class="wire" x1="{bx + box_w:.1f}" y1="{en_y:.1f}" x2="{bx + box_w + 10:.1f}" y2="{en_y:.1f}" />')
                    out.append(f'  <text class="var-lbl" x="{bx + box_w + 14:.1f}" y="{en_y + 3.5:.1f}">{_esc(eno_lbl)}</text>')
            out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{in_y + 3:.1f}">IN</text>')
            out.append(f'  <line class="wire" x1="{bx - 10:.1f}" y1="{in_y:.1f}" x2="{bx:.1f}" y2="{in_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx - 14:.1f}" y="{in_y + 3.5:.1f}" text-anchor="end">{_esc(in_lbl)}</text>')
            out.append(f'  <text class="pin-lbl" x="{bx + box_w - 5:.1f}" y="{in_y + 3:.1f}" text-anchor="end">OUT</text>')
            out.append(f'  <line class="wire" x1="{bx + box_w:.1f}" y1="{in_y:.1f}" x2="{bx + box_w + 10:.1f}" y2="{in_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx + box_w + 14:.1f}" y="{in_y + 3.5:.1f}">{_esc(out_lbl)}</text>')

        return _FbdTree(w=left_w + box_w + right_w, h=h, out_y=out_y, draw=_draw_move_fbd, in_x_offset=left_w)

    if isinstance(out_node, ConvertBox):
        in_lbl = out_node.src
        out_lbl = out_node.dst
        eno_lbl = out_node.eno_target
        left_w = (len(in_lbl) * _CHAR_W + 16.0) if in_lbl else 0.0
        right_w = max(len(out_lbl), len(eno_lbl)) * _CHAR_W + 16.0
        box_w = max(76.0, len(out_node.op) * _CHAR_W + 24.0)
        bh = 52.0
        h = 64.0
        out_y = 36.0

        def _draw_conv_fbd(x: float, y: float, out: list[str]) -> None:
            bx = x + left_w
            by = y + 8.0
            en_y = y + out_y
            in_y = by + 40.0
            out.append(f'  <rect class="box" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{bh:.1f}" rx="0" />')
            out.append(f'  <rect class="box-hdr" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="18" rx="0" />')
            out.append(f'  <text class="box-title" x="{bx + box_w * 0.5:.1f}" y="{by + 13:.1f}" text-anchor="middle">{_esc(out_node.op)}</text>')
            if out_node.en_gated:
                out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{en_y + 3.5:.1f}">EN</text>')
                out.append(f'  <text class="pin-lbl" x="{bx + box_w - 5:.1f}" y="{en_y + 3.5:.1f}" text-anchor="end">ENO</text>')
                if eno_lbl:
                    out.append(f'  <line class="wire" x1="{bx + box_w:.1f}" y1="{en_y:.1f}" x2="{bx + box_w + 10:.1f}" y2="{en_y:.1f}" />')
                    out.append(f'  <text class="var-lbl" x="{bx + box_w + 14:.1f}" y="{en_y + 3.5:.1f}">{_esc(eno_lbl)}</text>')
            out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{in_y + 3:.1f}">IN</text>')
            out.append(f'  <line class="wire" x1="{bx - 10:.1f}" y1="{in_y:.1f}" x2="{bx:.1f}" y2="{in_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx - 14:.1f}" y="{in_y + 3.5:.1f}" text-anchor="end">{_esc(in_lbl)}</text>')
            out.append(f'  <text class="pin-lbl" x="{bx + box_w - 5:.1f}" y="{in_y + 3:.1f}" text-anchor="end">OUT</text>')
            out.append(f'  <line class="wire" x1="{bx + box_w:.1f}" y1="{in_y:.1f}" x2="{bx + box_w + 10:.1f}" y2="{in_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx + box_w + 14:.1f}" y="{in_y + 3.5:.1f}">{_esc(out_lbl)}</text>')

        return _FbdTree(w=left_w + box_w + right_w, h=h, out_y=out_y, draw=_draw_conv_fbd, in_x_offset=left_w)

    if isinstance(out_node, MathBox):
        l_lbl = out_node.left
        r_lbl = out_node.right
        out_lbl = out_node.out
        eno_lbl = out_node.eno_target
        left_w = max(len(l_lbl), len(r_lbl)) * _CHAR_W + 16.0
        right_w = max(len(out_lbl), len(eno_lbl)) * _CHAR_W + 16.0
        box_w = max(84.0, len(out_node.op) * _CHAR_W + 24.0)
        bh = 68.0
        h = 80.0
        out_y = 36.0

        def _draw_math_fbd(x: float, y: float, out: list[str]) -> None:
            bx = x + left_w
            by = y + 8.0
            en_y = y + out_y
            in1_y = by + 40.0
            in2_y = by + 56.0
            out.append(f'  <rect class="box" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{bh:.1f}" rx="0" />')
            out.append(f'  <rect class="box-hdr" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="18" rx="0" />')
            out.append(f'  <text class="box-title" x="{bx + box_w * 0.5:.1f}" y="{by + 13:.1f}" text-anchor="middle">{_esc(out_node.op)}</text>')
            if out_node.en_gated:
                out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{en_y + 3.5:.1f}">EN</text>')
                out.append(f'  <text class="pin-lbl" x="{bx + box_w - 5:.1f}" y="{en_y + 3.5:.1f}" text-anchor="end">ENO</text>')
                if eno_lbl:
                    out.append(f'  <line class="wire" x1="{bx + box_w:.1f}" y1="{en_y:.1f}" x2="{bx + box_w + 10:.1f}" y2="{en_y:.1f}" />')
                    out.append(f'  <text class="var-lbl" x="{bx + box_w + 14:.1f}" y="{en_y + 3.5:.1f}">{_esc(eno_lbl)}</text>')
            out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{in1_y + 3:.1f}">IN1</text>')
            out.append(f'  <line class="wire" x1="{bx - 10:.1f}" y1="{in1_y:.1f}" x2="{bx:.1f}" y2="{in1_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx - 14:.1f}" y="{in1_y + 3.5:.1f}" text-anchor="end">{_esc(l_lbl)}</text>')
            out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{in2_y + 3:.1f}">IN2</text>')
            out.append(f'  <line class="wire" x1="{bx - 10:.1f}" y1="{in2_y:.1f}" x2="{bx:.1f}" y2="{in2_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx - 14:.1f}" y="{in2_y + 3.5:.1f}" text-anchor="end">{_esc(r_lbl)}</text>')
            out.append(f'  <text class="pin-lbl" x="{bx + box_w - 5:.1f}" y="{in1_y + 3:.1f}" text-anchor="end">OUT</text>')
            out.append(f'  <line class="wire" x1="{bx + box_w:.1f}" y1="{in1_y:.1f}" x2="{bx + box_w + 10:.1f}" y2="{in1_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx + box_w + 14:.1f}" y="{in1_y + 3.5:.1f}">{_esc(out_lbl)}</text>')

        return _FbdTree(w=left_w + box_w + right_w, h=h, out_y=out_y, draw=_draw_math_fbd, in_x_offset=left_w)

    # TimerBox
    tv_lbl = out_node.preset or ""
    rst_lbl = out_node.reset or ""
    q_lbl = out_node.q_out or ""
    left_len = max(len(tv_lbl), len(rst_lbl))
    tv_w = (left_len * _CHAR_W + 16.0) if left_len else 0.0
    right_w = (len(q_lbl) * _CHAR_W + 16.0) if q_lbl else 0.0
    box_w = max(72.0, len(out_node.timer) * _CHAR_W + 20.0)
    bh = 68.0 if rst_lbl else 52.0
    h = 88.0 if rst_lbl else 72.0
    out_y = 42.0

    def _draw_timer(x: float, y: float, out: list[str]) -> None:
        bx = x + tv_w
        by = y + 16.0
        tv_y = by + 40.0
        out.append(f'  <rect class="box" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{bh:.1f}" rx="0" />')
        out.append(f'  <rect class="box-hdr" x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="18" rx="0" />')
        out.append(f'  <text class="box-title" x="{bx + box_w * 0.5:.1f}" y="{by + 13:.1f}" text-anchor="middle">{_esc(out_node.kind)}</text>')
        out.append(f'  <text class="var-lbl" x="{bx + box_w * 0.5:.1f}" y="{by - 4:.1f}" text-anchor="middle">{_esc(out_node.timer)}</text>')
        out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{y + out_y + 3.5:.1f}">S</text>')
        out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{tv_y + 3:.1f}">TV</text>')
        if tv_lbl:
            out.append(f'  <line class="wire" x1="{bx - 10:.1f}" y1="{tv_y:.1f}" x2="{bx:.1f}" y2="{tv_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx - 14:.1f}" y="{tv_y + 3.5:.1f}" text-anchor="end">{_esc(tv_lbl)}</text>')
        if rst_lbl:
            rst_y = tv_y + 16.0
            out.append(f'  <text class="pin-lbl" x="{bx + 5:.1f}" y="{rst_y + 3:.1f}">R</text>')
            out.append(f'  <line class="wire" x1="{bx - 10:.1f}" y1="{rst_y:.1f}" x2="{bx:.1f}" y2="{rst_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx - 14:.1f}" y="{rst_y + 3.5:.1f}" text-anchor="end">{_esc(rst_lbl)}</text>')
        if q_lbl:
            out.append(f'  <text class="pin-lbl" x="{bx + box_w - 5:.1f}" y="{y + out_y + 3.5:.1f}" text-anchor="end">Q</text>')
            out.append(f'  <line class="wire" x1="{bx + box_w:.1f}" y1="{y + out_y:.1f}" x2="{bx + box_w + 10:.1f}" y2="{y + out_y:.1f}" />')
            out.append(f'  <text class="var-lbl" x="{bx + box_w + 14:.1f}" y="{y + out_y + 3.5:.1f}">{_esc(q_lbl)}</text>')

    return _FbdTree(w=tv_w + box_w + right_w, h=h, out_y=out_y, draw=_draw_timer, in_x_offset=tv_w)


def render_fbd_svg(net: ParsedNetwork, *, theme: str = "light") -> str:
    """Render a graphical :class:`ParsedNetwork` as a rail-free IEC 61131-3 FBD SVG."""
    if not net.is_graphical or not net.rungs:
        return ""

    css = _theme_css(theme)
    fan_gap = 36.0
    layouts: list[tuple[_FbdTree | None, list[_FbdTree], float, float]] = []
    max_expr_w = 0.0
    max_out_w = 0.0

    for rung in net.rungs:
        expr = _measure_fbd_expr(rung.condition, as_root=True) if rung.condition is not None else None
        outs = [_measure_fbd_output(o) for o in rung.outputs]
        ew = expr.w if expr else 40.0
        ow = max((ob.w for ob in outs), default=64.0)
        max_expr_w = max(max_expr_w, ew)
        max_out_w = max(max_out_w, ow)
        eh = expr.h if expr else 24.0
        oh = (sum(ob.h for ob in outs) + 12.0 * max(0, len(outs) - 1)) if outs else 24.0
        layouts.append((expr, outs, eh, oh))

    svg_w = max(520, round(_MARGIN_X + 12 + max_expr_w + fan_gap + max_out_w + _MARGIN_X + 12))
    y_cursor = float(_HEADER_H + 20)
    band_positions: list[tuple[float, float]] = []
    for _ex, _obs, eh, oh in layouts:
        bh = max(eh, oh, 48.0)
        band_positions.append((y_cursor, bh))
        y_cursor += bh + _BAND_GAP

    svg_h = max(140, round(y_cursor - _BAND_GAP + 22))
    parts = _svg_open(svg_w, svg_h, css, _net_header_title(net), "FBD")

    out_col_x = _MARGIN_X + 12 + max_expr_w + fan_gap
    split_x = out_col_x - 18.0

    for idx, ((expr, outs, eh, oh), (band_y, band_h)) in enumerate(zip(layouts, band_positions)):
        if idx > 0:
            sep_y = band_y - _BAND_GAP * 0.5
            parts.append(
                f'  <line class="sep" x1="{_MARGIN_X:.1f}" y1="{sep_y:.1f}" '
                f'x2="{svg_w - _MARGIN_X:.1f}" y2="{sep_y:.1f}" />'
            )

        out_start_y = band_y + (band_h - oh) * 0.5
        out_ys: list[float] = []
        oy = out_start_y
        for ob in outs:
            ob.draw(out_col_x, oy, parts)
            py = oy + ob.out_y
            out_ys.append(py)
            dst_x = out_col_x + ob.in_x_offset
            if len(outs) > 1:
                parts.append(f'  <line class="wire" x1="{split_x:.1f}" y1="{py:.1f}" x2="{dst_x:.1f}" y2="{py:.1f}" />')
            oy += ob.h + 12.0

        if expr is not None:
            if len(outs) == 1:
                ey = max(band_y, min(band_y + band_h - expr.h, out_ys[0] - expr.out_y))
            else:
                ey = band_y + (band_h - expr.h) * 0.5
            ex = out_col_x - fan_gap - expr.w
            expr.draw(ex, ey, parts)
            src_y = ey + expr.out_y
            src_x = ex + expr.w
            if len(outs) == 1:
                dst_x = out_col_x + outs[0].in_x_offset
                dst_y = out_ys[0]
                if abs(src_y - dst_y) < 1.0:
                    parts.append(f'  <line class="wire" x1="{src_x:.1f}" y1="{src_y:.1f}" x2="{dst_x:.1f}" y2="{dst_y:.1f}" />')
                else:
                    mx = (src_x + dst_x) * 0.5
                    parts.append(
                        f'  <polyline class="wire" points="{src_x:.1f},{src_y:.1f} {mx:.1f},{src_y:.1f} '
                        f'{mx:.1f},{dst_y:.1f} {dst_x:.1f},{dst_y:.1f}" />'
                    )
            elif len(outs) >= 2:
                parts.append(f'  <line class="wire" x1="{src_x:.1f}" y1="{src_y:.1f}" x2="{split_x:.1f}" y2="{src_y:.1f}" />')
                top_y = min(src_y, out_ys[0])
                bot_y = max(src_y, out_ys[-1])
                parts.append(f'  <line class="wire" x1="{split_x:.1f}" y1="{top_y:.1f}" x2="{split_x:.1f}" y2="{bot_y:.1f}" />')

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def render_block_logic_svgs(
    awl_text: str,
    *,
    mode: str = "lad",
    theme: str = "light",
) -> list[tuple[ParsedNetwork, str | None]]:
    """Parse AWL text and render each graphical network to LAD or FBD SVG."""
    nets = parse_awl_networks(awl_text)
    if mode.lower() != "fbd":
        block_width = compute_block_lad_width(nets)
    result: list[tuple[ParsedNetwork, str | None]] = []
    for net in nets:
        if net.is_graphical and net.rungs:
            if mode.lower() == "fbd":
                result.append((net, render_fbd_svg(net, theme=theme)))
            else:
                result.append((net, render_lad_svg(net, theme=theme, min_width=block_width)))
        else:
            result.append((net, None))
    return result
