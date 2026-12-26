"""Emitter for TIA-Portal-importable .awl files, verbatim sources, and reports."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .graph import render_graph_sheet_svg
from .linter import lint_project, summarize_lint
from .logic_svg import render_block_logic_svgs
from .project import CompiledBlock, S7Project
from .symbols import SymbolTable
from .xref import build_xref

_HEADER_KEYWORD: dict[str, str] = {
    "OB": "ORGANIZATION_BLOCK",
    "FC": "FUNCTION",
    "FB": "FUNCTION_BLOCK",
    "DB": "DATA_BLOCK",
}

_END_KEYWORD: dict[str, str] = {
    "OB": "END_ORGANIZATION_BLOCK",
    "FC": "END_FUNCTION",
    "FB": "END_FUNCTION_BLOCK",
    "DB": "END_DATA_BLOCK",
}


@dataclass
class ExportSummary:
    """Paths and statistics produced by exporting a single project."""

    project_name: str
    out_dir: Path
    awl_files: list[Path]
    source_files: list[Path]
    symbols_csv: Path
    tags_xml: Path
    report_json: Path
    readme_md: Path
    decoded_instructions: int
    unknown_instructions: int
    decode_coverage: float
    user_decoded_instructions: int
    user_unknown_instructions: int
    user_code_coverage: float
    flagged_blocks: list[str]


def render_block_awl(block: CompiledBlock, symbols: SymbolTable) -> str:
    """Render a single compiled block as TIA-Portal-importable AWL/STL text."""
    header_kw = _HEADER_KEYWORD.get(block.block_type, block.block_type)
    end_kw = _END_KEYWORD.get(block.block_type, f"END_{block.block_type}")

    sym_entry = symbols.lookup_address(block.label)
    header_name = f'"{sym_entry.symbol}"' if (sym_entry and sym_entry.symbol) else block.label

    lines: list[str] = []
    if block.block_type == "FC":
        ret_type = (block.interface.return_type if block.interface else "") or "VOID"
        lines.append(f"{header_kw} {header_name} : {ret_type}")
    else:
        lines.append(f"{header_kw} {header_name}")

    title_text = block.title or block.label
    lines.append(f"TITLE = {title_text}")
    if block.author:
        lines.append(f"AUTHOR : {block.author}")
    if block.family:
        lines.append(f"FAMILY : {block.family}")
    lines.append("VERSION : 0.1")

    if block.is_s7_graph:
        lines.append("// FLAGGED: S7-GRAPH block — manual sequence review recommended in TIA Portal.")

    if block.comment:
        for cline in block.comment.splitlines():
            lines.append(f"// {cline}")

    if block.block_type == "DB":
        if block.parent_fb is not None:
            fb_sym = symbols.lookup_address(f"FB {block.parent_fb}")
            fb_ref = f'"{fb_sym.symbol}"' if (fb_sym and fb_sym.symbol) else f"FB {block.parent_fb}"
            lines.append(f"  {fb_ref}")
            lines.append("BEGIN")
            lines.append(end_kw)
            return "\n".join(lines) + "\n"
        if block.interface and not block.interface.is_empty:
            lines.extend(block.interface.render_awl())
        else:
            lines.append("  STRUCT")
            lines.append(f"    // Raw DB length: {len(block.raw_mc7)} bytes")
            lines.append("  END_STRUCT;")
        lines.append("BEGIN")
        lines.append(end_kw)
        return "\n".join(lines) + "\n"

    if block.interface and not block.interface.is_empty:
        lines.extend(block.interface.render_awl())

    lines.append("BEGIN")
    _emit_networks(lines, block, symbols, title_text)

    lines.append(end_kw)
    return "\n".join(lines) + "\n"


def _emit_networks(
    lines: list[str],
    block: CompiledBlock,
    symbols: SymbolTable,
    default_title: str,
) -> None:
    if not (block.disassembly and block.disassembly.instructions):
        lines.append("NETWORK")
        lines.append(f"TITLE = {default_title}")
        lines.append("      // No compiled MC7 bytecode extracted for this block.")
        return

    instructions = block.disassembly.instructions
    lengths = block.network_lengths
    comments = block.network_comments

    if len(lengths) > 1:
        boundaries: list[int] = []
        acc = 0
        for nlen in lengths:
            acc += nlen
            boundaries.append(acc)

        buckets: list[list] = [[] for _ in range(len(boundaries))]
        trailing: list = []
        bidx = 0
        for inst in instructions:
            while bidx < len(boundaries) and inst.offset >= boundaries[bidx]:
                bidx += 1
            if bidx < len(boundaries):
                buckets[bidx].append(inst)
            else:
                trailing.append(inst)
        if trailing:
            buckets[-1].extend(trailing)

        for idx, bucket in enumerate(buckets):
            if not bucket:
                continue
            net_title = comments[idx] if idx < len(comments) else f"Network {idx + 1}"
            lines.append("NETWORK")
            lines.append(f"TITLE = {net_title}")
            for inst in bucket:
                lines.append(f"      {inst.format(symbols)}")
        return

    # Single network fallback (preserving first comment if present)
    net_title = comments[0] if comments else default_title
    lines.append("NETWORK")
    lines.append(f"TITLE = {net_title}")
    for cmt in comments[1:5]:
        lines.append(f"// {cmt}")
    for inst in instructions:
        lines.append(f"      {inst.format(symbols)}")


def _build_report_dict(
    project: S7Project,
    awl_files: list[Path],
    source_files: list[Path],
) -> dict[str, Any]:
    blocks_report: list[dict[str, Any]] = []
    for block in project.blocks:
        blk_dict: dict[str, Any] = {
            "label": block.label,
            "block_type": block.block_type,
            "block_number": block.block_number,
            "title": block.title,
            "language": block.language,
            "is_s7_graph": block.is_s7_graph,
            "flags": block.flags,
            "mc7_bytes": len(block.raw_mc7),
            "has_interface": bool(block.interface and not block.interface.is_empty),
            "parent_fb": block.parent_fb,
            "network_count": max(1, len(block.network_lengths)),
            "network_comment_count": len(block.network_comments),
            "decoded_instructions": block.decoded_count,
            "unknown_instructions": block.unknown_count,
            "decode_coverage": round(block.coverage, 4),
        }
        if block.s7_graph is not None:
            blk_dict["s7_graph"] = block.s7_graph.summary_dict()
        blocks_report.append(blk_dict)

    return {
        "project_name": project.name,
        "symbol_count": len(project.symbols),
        "block_count": len(project.blocks),
        "awl_files_emitted": len(awl_files),
        "verbatim_sources_copied": len(source_files),
        "interfaces_extracted": sum(1 for b in project.blocks if b.interface and not b.interface.is_empty),
        "instance_db_count": sum(1 for b in project.blocks if b.block_type == "DB" and b.parent_fb is not None),
        "shared_db_count": sum(1 for b in project.blocks if b.block_type == "DB" and b.parent_fb is None),
        "tia_tag_table_xml": "tags_tia.xml",
        "xref": build_xref(project).summary_dict(),
        "lint": summarize_lint(lint_project(project)),
        "decoded_instructions": project.decoded_instructions,
        "unknown_instructions": project.unknown_instructions,
        "decode_coverage": round(project.decode_coverage, 4),
        "total_coverage_pct": round(project.decode_coverage * 100.0, 2),
        "user_decoded_instructions": project.user_decoded_instructions,
        "user_unknown_instructions": project.user_unknown_instructions,
        "user_code_coverage_pct": round(project.user_code_coverage * 100.0, 2),
        "flagged_blocks": [
            {"label": b.label, "flags": b.flags} for b in project.flagged_blocks
        ],
        "blocks": blocks_report,
        "verbatim_sources": [s.filename for s in project.verbatim_sources],
        "warnings": project.warnings,
    }


def _render_readme_export(report: dict[str, Any]) -> str:
    lines = [
        f"# Export Summary: {report['project_name']}",
        "",
        f"- **Symbols exported:** {report['symbol_count']} (`symbols.csv`)",
        f"- **Compiled blocks:** {report['block_count']} (`awl/`)",
        f"- **Verbatim sources:** {report['verbatim_sources_copied']} (`sources/`)",
        (
            f"- **MC7 decode coverage (total):** {report['total_coverage_pct']:.1f}% "
            f"({report['decoded_instructions']} decoded / {report['unknown_instructions']} unknown)"
        ),
        (
            f"- **MC7 decode coverage (user code):** {report['user_code_coverage_pct']:.1f}% "
            f"({report['user_decoded_instructions']} decoded / {report['user_unknown_instructions']} unknown)"
        ),
        "",
    ]

    if report["flagged_blocks"]:
        lines.append("## Flagged Blocks")
        lines.append("")
        for item in report["flagged_blocks"]:
            flags = ", ".join(item["flags"])
            lines.append(f"- **{item['label']}** — {flags}")
        lines.append("")

    if report["blocks"]:
        lines.append("## Block Inventory")
        lines.append("")
        lines.append("| Block | Language | MC7 Bytes | Decoded | Unknown | Coverage | Flags |")
        lines.append("| --- | --- | ---: | ---: | ---: | ---: | --- |")
        for blk in report["blocks"]:
            cov = blk["decode_coverage"] * 100.0
            flags = ", ".join(blk["flags"]) if blk["flags"] else "-"
            lines.append(
                f"| {blk['label']} | {blk['language']} | {blk['mc7_bytes']} "
                f"| {blk['decoded_instructions']} | {blk['unknown_instructions']} "
                f"| {cov:.1f}% | {flags} |"
            )
        lines.append("")

    if report["warnings"]:
        lines.append("## Warnings")
        lines.append("")
        for warn in report["warnings"]:
            lines.append(f"- {warn}")
        lines.append("")

    return "\n".join(lines)


def export_project(project: S7Project, out_dir: str | Path) -> ExportSummary:
    """Export an S7Project to .awl files, verbatim sources, symbols.csv, and migration reports."""
    root = Path(out_dir)
    awl_dir = root / "awl"
    sources_dir = root / "sources"
    awl_dir.mkdir(parents=True, exist_ok=True)
    sources_dir.mkdir(parents=True, exist_ok=True)

    awl_files: list[Path] = []
    for block in project.blocks:
        out_file = awl_dir / f"{block.filename_stem}.awl"
        awl_text = render_block_awl(block, project.symbols)
        out_file.write_text(awl_text, encoding="utf-8")
        awl_files.append(out_file)
        if block.s7_graph is not None:
            graph_dir = root / "graph"
            graph_dir.mkdir(parents=True, exist_ok=True)
            (graph_dir / f"{block.filename_stem}.md").write_text(
                block.s7_graph.to_markdown(), encoding="utf-8"
            )
            (graph_dir / f"{block.filename_stem}.svg").write_text(
                block.s7_graph.to_svg(), encoding="utf-8"
            )
        if block.disassembly and block.disassembly.instructions:
            for net, lad_svg in render_block_logic_svgs(awl_text, mode="lad", theme="light"):
                if net.is_graphical and lad_svg:
                    lad_dir = root / "svg" / "lad"
                    lad_dir.mkdir(parents=True, exist_ok=True)
                    (lad_dir / f"{block.filename_stem}_nw{net.index:02d}.svg").write_text(
                        lad_svg, encoding="utf-8"
                    )
            for net, fbd_svg in render_block_logic_svgs(awl_text, mode="fbd", theme="light"):
                if net.is_graphical and fbd_svg:
                    fbd_dir = root / "svg" / "fbd"
                    fbd_dir.mkdir(parents=True, exist_ok=True)
                    (fbd_dir / f"{block.filename_stem}_nw{net.index:02d}.svg").write_text(
                        fbd_svg, encoding="utf-8"
                    )

    if any(b.s7_graph is not None for b in project.blocks):
        graph_dir = root / "graph"
        graph_dir.mkdir(parents=True, exist_ok=True)
        (graph_dir / "graph_all.svg").write_text(
            render_graph_sheet_svg(project), encoding="utf-8"
        )

    source_files: list[Path] = []
    for src in project.verbatim_sources:
        out_file = sources_dir / src.filename
        out_file.write_text(src.content, encoding="utf-8")
        source_files.append(out_file)

    symbols_csv = project.symbols.export_csv(root / "symbols.csv")
    tags_xml = project.symbols.export_tia_xml(root / "tags_tia.xml", table_name=project.name)

    report_data = _build_report_dict(project, awl_files, source_files)
    report_json = root / "migration_report.json"
    report_json.write_text(json.dumps(report_data, indent=2), encoding="utf-8")

    readme_md = root / "README_EXPORT.md"
    readme_md.write_text(_render_readme_export(report_data), encoding="utf-8")

    return ExportSummary(
        project_name=project.name,
        out_dir=root,
        awl_files=awl_files,
        source_files=source_files,
        symbols_csv=symbols_csv,
        tags_xml=tags_xml,
        report_json=report_json,
        readme_md=readme_md,
        decoded_instructions=project.decoded_instructions,
        unknown_instructions=project.unknown_instructions,
        decode_coverage=project.decode_coverage,
        user_decoded_instructions=project.user_decoded_instructions,
        user_unknown_instructions=project.user_unknown_instructions,
        user_code_coverage=project.user_code_coverage,
        flagged_blocks=[b.label for b in project.flagged_blocks],
    )
