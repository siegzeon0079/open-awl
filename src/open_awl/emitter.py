"""Emitter for TIA-Portal-importable .awl files, verbatim sources, and reports."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from .project import CompiledBlock, S7Project
from .symbols import SymbolTable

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
        lines.append(f"{header_kw} {header_name} : VOID")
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
        lines.append("  STRUCT")
        lines.append(f"    // Raw DB length: {len(block.raw_mc7)} bytes")
        lines.append("  END_STRUCT;")
        lines.append("BEGIN")
        lines.append(end_kw)
        return "\n".join(lines) + "\n"

    lines.append("BEGIN")
    lines.append("NETWORK")
    lines.append(f"TITLE = {title_text}")

    if block.disassembly and block.disassembly.instructions:
        for awl_line in block.disassembly.to_awl_lines(symbols):
            lines.append(f"      {awl_line}")
    else:
        lines.append("      // No compiled MC7 bytecode extracted for this block.")

    lines.append(end_kw)
    return "\n".join(lines) + "\n"


def _build_report_dict(
    project: S7Project,
    awl_files: list[Path],
    source_files: list[Path],
) -> dict[str, Any]:
    blocks_report: list[dict[str, Any]] = []
    for block in project.blocks:
        blocks_report.append(
            {
                "label": block.label,
                "block_type": block.block_type,
                "block_number": block.block_number,
                "title": block.title,
                "language": block.language,
                "is_s7_graph": block.is_s7_graph,
                "flags": block.flags,
                "mc7_bytes": len(block.raw_mc7),
                "decoded_instructions": block.decoded_count,
                "unknown_instructions": block.unknown_count,
                "decode_coverage": round(block.coverage, 4),
            }
        )

    return {
        "project_name": project.name,
        "symbol_count": len(project.symbols),
        "block_count": len(project.blocks),
        "awl_files_emitted": len(awl_files),
        "verbatim_sources_copied": len(source_files),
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
    coverage_pct = report["decode_coverage"] * 100.0
    lines = [
        f"# Export Summary: {report['project_name']}",
        "",
        f"- **Symbols exported:** {report['symbol_count']} (`symbols.csv`)",
        f"- **Compiled blocks:** {report['block_count']} (`awl/`)",
        f"- **Verbatim sources:** {report['verbatim_sources_copied']} (`sources/`)",
        f"- **MC7 decode coverage (total):** {report['total_coverage_pct']:.1f}% "
        f"({report['decoded_instructions']} decoded / {report['unknown_instructions']} unknown)",
        f"- **MC7 decode coverage (user code):** {report['user_code_coverage_pct']:.1f}% "
        f"({report['user_decoded_instructions']} decoded / {report['user_unknown_instructions']} unknown)",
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
        out_file.write_text(render_block_awl(block, project.symbols), encoding="utf-8")
        awl_files.append(out_file)

    source_files: list[Path] = []
    for src in project.verbatim_sources:
        out_file = sources_dir / src.filename
        out_file.write_text(src.content, encoding="utf-8")
        source_files.append(out_file)

    symbols_csv = project.symbols.export_csv(root / "symbols.csv")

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
