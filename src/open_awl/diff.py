"""Semantic project diff between two Classic STEP 7 (.s7p) projects."""

from __future__ import annotations

import difflib
from typing import Any

from .emitter import render_block_awl
from .project import CompiledBlock, S7Project, VerbatimSource
from .symbols import SymbolEntry, SymbolTable


def _symbol_key(entry: SymbolEntry) -> str:
    if entry.symbol:
        return entry.symbol.casefold()
    return f"addr:{entry.address}"


def _symbol_to_dict(entry: SymbolEntry) -> dict[str, str]:
    return {
        "symbol": entry.symbol,
        "address": entry.address,
        "data_type": entry.data_type,
        "comment": entry.comment,
    }


def _block_to_summary(block: CompiledBlock) -> dict[str, Any]:
    return {
        "label": block.label,
        "block_type": block.block_type,
        "block_number": block.block_number,
        "language": block.language,
        "title": block.title,
        "parent_fb": block.parent_fb,
    }


def _render_normalized_awl_lines(block: CompiledBlock, symbols: SymbolTable) -> list[str]:
    text = render_block_awl(block, symbols)
    return [line.rstrip() for line in text.splitlines()]


def _interface_lines(block: CompiledBlock) -> list[str]:
    if block.interface and not block.interface.is_empty:
        return [line.rstrip() for line in block.interface.render_awl()]
    return []


def _source_key_map(sources: list[VerbatimSource]) -> dict[str, VerbatimSource]:
    mapping: dict[str, VerbatimSource] = {}
    for src in sources:
        key = src.filename if src.filename not in mapping else src.relative_path
        mapping[key] = src
    return mapping


def diff_projects(old_project: S7Project, new_project: S7Project) -> dict[str, Any]:
    """Compute a semantic diff between two loaded STEP 7 V5.x projects."""
    # 1. Symbol table diff
    old_syms: dict[str, SymbolEntry] = {}
    for entry in old_project.symbols.entries:
        old_syms[_symbol_key(entry)] = entry
    new_syms: dict[str, SymbolEntry] = {}
    for entry in new_project.symbols.entries:
        new_syms[_symbol_key(entry)] = entry

    sym_added: list[dict[str, str]] = []
    sym_removed: list[dict[str, str]] = []
    sym_modified: list[dict[str, Any]] = []

    for key in sorted(set(old_syms) | set(new_syms)):
        in_old = key in old_syms
        in_new = key in new_syms
        if not in_old and in_new:
            sym_added.append(_symbol_to_dict(new_syms[key]))
        elif in_old and not in_new:
            sym_removed.append(_symbol_to_dict(old_syms[key]))
        else:
            o = old_syms[key]
            n = new_syms[key]
            changes: list[str] = []
            if o.address != n.address:
                changes.append("address")
            if o.data_type != n.data_type:
                changes.append("data_type")
            if o.comment != n.comment:
                changes.append("comment")
            if changes:
                sym_modified.append(
                    {
                        "symbol": n.symbol or o.symbol,
                        "changes": changes,
                        "old": _symbol_to_dict(o),
                        "new": _symbol_to_dict(n),
                    }
                )

    # 2. Compiled blocks diff (OB/FB/FC/DB)
    old_blocks = {b.label: b for b in old_project.blocks}
    new_blocks = {b.label: b for b in new_project.blocks}

    blk_added: list[dict[str, Any]] = []
    blk_removed: list[dict[str, Any]] = []
    blk_modified: list[dict[str, Any]] = []

    for label in sorted(set(old_blocks) | set(new_blocks)):
        in_old = label in old_blocks
        in_new = label in new_blocks
        if not in_old and in_new:
            blk_added.append(_block_to_summary(new_blocks[label]))
        elif in_old and not in_new:
            blk_removed.append(_block_to_summary(old_blocks[label]))
        else:
            ob = old_blocks[label]
            nb = new_blocks[label]
            iface_changed = _interface_lines(ob) != _interface_lines(nb)
            parent_changed = ob.parent_fb != nb.parent_fb
            old_lines = _render_normalized_awl_lines(ob, old_project.symbols)
            new_lines = _render_normalized_awl_lines(nb, new_project.symbols)
            udiff = list(
                difflib.unified_diff(
                    old_lines,
                    new_lines,
                    fromfile=f"a/{ob.filename_stem}.awl",
                    tofile=f"b/{nb.filename_stem}.awl",
                    lineterm="",
                )
            )
            code_changed = bool(udiff)
            if iface_changed or parent_changed or code_changed:
                blk_modified.append(
                    {
                        "label": label,
                        "interface_changed": iface_changed,
                        "parent_fb_changed": parent_changed,
                        "old_parent_fb": ob.parent_fb,
                        "new_parent_fb": nb.parent_fb,
                        "code_changed": code_changed,
                        "unified_diff": udiff,
                    }
                )

    # 3. Verbatim sources diff (s7asrcom/ .scl / .awl)
    old_sources = _source_key_map(old_project.verbatim_sources)
    new_sources = _source_key_map(new_project.verbatim_sources)

    src_added: list[dict[str, str]] = []
    src_removed: list[dict[str, str]] = []
    src_modified: list[dict[str, Any]] = []

    for key in sorted(set(old_sources) | set(new_sources)):
        in_old = key in old_sources
        in_new = key in new_sources
        if not in_old and in_new:
            ns = new_sources[key]
            src_added.append(
                {
                    "filename": ns.filename,
                    "relative_path": ns.relative_path,
                    "extension": ns.extension,
                }
            )
        elif in_old and not in_new:
            os_ = old_sources[key]
            src_removed.append(
                {
                    "filename": os_.filename,
                    "relative_path": os_.relative_path,
                    "extension": os_.extension,
                }
            )
        else:
            os_ = old_sources[key]
            ns = new_sources[key]
            if os_.content != ns.content:
                udiff = list(
                    difflib.unified_diff(
                        os_.content.splitlines(),
                        ns.content.splitlines(),
                        fromfile=f"a/{os_.filename}",
                        tofile=f"b/{ns.filename}",
                        lineterm="",
                    )
                )
                src_modified.append(
                    {
                        "filename": ns.filename,
                        "old_path": os_.relative_path,
                        "new_path": ns.relative_path,
                        "unified_diff": udiff,
                    }
                )

    summary = {
        "symbols_added": len(sym_added),
        "symbols_removed": len(sym_removed),
        "symbols_modified": len(sym_modified),
        "blocks_added": len(blk_added),
        "blocks_removed": len(blk_removed),
        "blocks_modified": len(blk_modified),
        "sources_added": len(src_added),
        "sources_removed": len(src_removed),
        "sources_modified": len(src_modified),
    }

    return {
        "old_project": old_project.name,
        "new_project": new_project.name,
        "summary": summary,
        "symbols": {
            "added": sym_added,
            "removed": sym_removed,
            "modified": sym_modified,
        },
        "blocks": {
            "added": blk_added,
            "removed": blk_removed,
            "modified": blk_modified,
        },
        "sources": {
            "added": src_added,
            "removed": src_removed,
            "modified": src_modified,
        },
    }


def format_diff_markdown(diff: dict[str, Any]) -> str:
    """Render a semantic project diff dict as a Markdown report."""
    s = diff["summary"]
    lines: list[str] = [
        f"# Project Diff: {diff['old_project']} → {diff['new_project']}",
        "",
        "| Category | Added | Removed | Modified |",
        "| --- | ---: | ---: | ---: |",
        f"| Symbols | {s['symbols_added']} | {s['symbols_removed']} | {s['symbols_modified']} |",
        f"| Blocks | {s['blocks_added']} | {s['blocks_removed']} | {s['blocks_modified']} |",
        f"| Verbatim Sources | {s['sources_added']} | {s['sources_removed']} | {s['sources_modified']} |",
        "",
    ]

    syms = diff["symbols"]
    if syms["added"] or syms["removed"] or syms["modified"]:
        lines.append("## Symbols")
        lines.append("")
        for e in syms["added"]:
            lines.append(f"- **+** `{e['symbol']}` (`{e['address']}`, {e['data_type']})")
        for e in syms["removed"]:
            lines.append(f"- **-** `{e['symbol']}` (`{e['address']}`, {e['data_type']})")
        for m in syms["modified"]:
            o, n = m["old"], m["new"]
            changed = ", ".join(m["changes"])
            lines.append(
                f"- **~** `{m['symbol']}` ({changed}): "
                f"`{o['address']}` {o['data_type']} → `{n['address']}` {n['data_type']}"
            )
        lines.append("")

    blks = diff["blocks"]
    if blks["added"] or blks["removed"] or blks["modified"]:
        lines.append("## Compiled Blocks")
        lines.append("")
        for b in blks["added"]:
            lines.append(f"- **+** {b['label']} ({b['language']})")
        for b in blks["removed"]:
            lines.append(f"- **-** {b['label']} ({b['language']})")
        for m in blks["modified"]:
            notes: list[str] = []
            if m["interface_changed"]:
                notes.append("interface")
            if m["parent_fb_changed"]:
                notes.append(f"parent FB {m['old_parent_fb']} → {m['new_parent_fb']}")
            if m["code_changed"]:
                notes.append("code")
            note_str = f" ({', '.join(notes)})" if notes else ""
            lines.append(f"### ~ {m['label']}{note_str}")
            if m["unified_diff"]:
                lines.append("")
                lines.append("```diff")
                lines.extend(m["unified_diff"])
                lines.append("```")
                lines.append("")

    srcs = diff["sources"]
    if srcs["added"] or srcs["removed"] or srcs["modified"]:
        lines.append("## Verbatim Sources")
        lines.append("")
        for src in srcs["added"]:
            lines.append(f"- **+** `{src['filename']}`")
        for src in srcs["removed"]:
            lines.append(f"- **-** `{src['filename']}`")
        for m in srcs["modified"]:
            lines.append(f"### ~ `{m['filename']}`")
            if m["unified_diff"]:
                lines.append("")
                lines.append("```diff")
                lines.extend(m["unified_diff"])
                lines.append("```")
                lines.append("")

    if not any(s.values()):
        lines.append("No semantic differences detected.")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"
