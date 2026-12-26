"""Command-line interface for open-awl."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .diff import diff_projects, format_diff_markdown
from .emitter import export_project
from .html_dossier import render_html_dossier
from .linter import (
    format_lint_markdown,
    format_lint_sarif,
    lint_project,
    summarize_lint,
)
from .plcopen import export_plcopen_xml
from .project import load_project
from .st_export import export_sysmac_bundle
from .web_ui import serve_ui
from .xref import build_xref


def _discover_batch_targets(folder: Path) -> list[Path]:
    """Recursively discover .zip archives and .s7p project folders."""
    targets: list[Path] = []
    if not folder.exists():
        return targets

    seen_dirs: set[Path] = set()
    for path in sorted(folder.rglob("*")):
        if any(parent in seen_dirs for parent in path.parents):
            continue
        if path.is_file() and path.suffix.lower() == ".zip":
            targets.append(path)
        elif path.is_dir() and path.suffix.lower() == ".s7p":
            targets.append(path)
            seen_dirs.add(path)
    return targets


def _cmd_inspect(args: argparse.Namespace) -> int:
    project = load_project(args.path)
    coverage_pct = project.decode_coverage * 100.0

    print(f"Project: {project.name}")
    print(f"Symbols: {len(project.symbols)}")
    print(f"Blocks:  {len(project.blocks)}")
    print(f"Sources: {len(project.verbatim_sources)}")
    print(
        f"MC7 Coverage: {coverage_pct:.1f}% "
        f"({project.decoded_instructions} decoded, {project.unknown_instructions} unknown)"
    )

    if project.blocks:
        print("\nBlock Inventory:")
        for blk in project.blocks:
            flag_str = f" [{', '.join(blk.flags)}]" if blk.flags else ""
            print(
                f"  - {blk.label:<8s} {blk.language:<8s} "
                f"{blk.decoded_count} decoded / {blk.unknown_count} unknown"
                f"{flag_str}"
            )

    if project.verbatim_sources:
        print("\nVerbatim Sources:")
        for src in project.verbatim_sources:
            print(f"  - {src.relative_path}")

    if project.warnings:
        print("\nWarnings:")
        for warn in project.warnings:
            print(f"  - {warn}")

    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    project = load_project(args.path)
    summary = export_project(project, args.output)
    print(f"Exported '{summary.project_name}' -> {summary.out_dir}")
    print(f"  AWL files:   {len(summary.awl_files)}")
    print(f"  Sources:     {len(summary.source_files)}")
    print(f"  Symbols CSV: {summary.symbols_csv.name}")
    print(f"  Coverage:    {summary.decode_coverage * 100.0:.1f}%")
    if summary.flagged_blocks:
        print(f"  Flagged:     {', '.join(summary.flagged_blocks)}")
    if args.html:
        html_path = Path(args.output) / "dossier.html"
        html_path.write_text(render_html_dossier(project, lang=args.lang), encoding="utf-8")
        print(f"  HTML dossier: {html_path.name}")
    if args.sysmac_dir:
        bundle = export_sysmac_bundle(project, args.sysmac_dir)
        print(
            f"  Sysmac bundle: {bundle['out_dir']} "
            f"({len(bundle['st_files'])} .st files, {bundle['variables_csv'].name})"
        )
    if args.plcopen:
        plcopen_path = Path(args.plcopen)
        plcopen_path.parent.mkdir(parents=True, exist_ok=True)
        plcopen_path.write_text(export_plcopen_xml(project), encoding="utf-8")
        print(f"  PLCopen XML: {plcopen_path}")
    return 0


def _cmd_dossier(args: argparse.Namespace) -> int:
    project = load_project(args.path)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_html_dossier(project, lang=args.lang), encoding="utf-8")
    print(f"Wrote HTML dossier '{project.name}' ({args.lang}) -> {out_path}")
    return 0


def _cmd_xref(args: argparse.Namespace) -> int:
    project = load_project(args.path)
    report = build_xref(project)
    text = (
        json.dumps(report.to_dict(), indent=2)
        if args.format == "json"
        else report.to_markdown()
    )
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        print(f"Wrote xref ({args.format}) -> {out_path}")
    else:
        print(text, end="")
    return 0


def _cmd_diff(args: argparse.Namespace) -> int:
    old_project = load_project(args.old_path)
    new_project = load_project(args.new_path)
    diff = diff_projects(old_project, new_project)
    text = (
        json.dumps(diff, indent=2)
        if args.format == "json"
        else format_diff_markdown(diff)
    )
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        print(f"Wrote diff ({args.format}) -> {out_path}")
    else:
        print(text, end="")
    return 0


def _cmd_lint(args: argparse.Namespace) -> int:
    project = load_project(args.path)
    findings = lint_project(project)
    summary = summarize_lint(findings)
    if args.format == "json":
        text = json.dumps({"project": project.name, "summary": summary, "findings": findings}, indent=2) + "\n"
    elif args.format == "sarif":
        sarif = format_lint_sarif(findings, source_uri=Path(args.path).name)
        text = json.dumps(sarif, indent=2) + "\n"
    else:
        text = format_lint_markdown(findings, project.name)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        print(f"Wrote lint ({args.format}) -> {out_path}")
    else:
        print(text, end="")

    if args.fail_on_error and summary["errors"] > 0:
        return 1
    return 0


def _cmd_graph(args: argparse.Namespace) -> int:
    project = load_project(args.path)
    graph_blocks = [b for b in project.blocks if b.s7_graph is not None]
    if not graph_blocks:
        print(f"No decoded S7-GRAPH blocks found in '{project.name}'.")
        return 1

    target_block = None
    if args.block:
        want = args.block.strip().upper().replace(" ", "")
        for b in graph_blocks:
            if b.label.upper().replace(" ", "") == want or b.filename_stem.upper().replace("_", "") == want:
                target_block = b
                break
        if target_block is None:
            print(f"Decoded S7-GRAPH block '{args.block}' not found. Available: {', '.join(b.label for b in graph_blocks)}")
            return 1
    else:
        target_block = graph_blocks[0]

    seq = target_block.s7_graph
    assert seq is not None
    if args.format == "json":
        text = json.dumps(seq.to_dict(), indent=2) + "\n"
    elif args.format == "svg":
        text = seq.to_svg() + "\n"
    else:
        text = seq.to_markdown()

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        print(f"Wrote S7-GRAPH ({args.format}) for {target_block.label} -> {out_path}")
    else:
        print(text, end="")
    return 0


def _cmd_ui(args: argparse.Namespace) -> int:
    serve_ui(port=args.port, open_browser=not args.no_browser)
    return 0


def _cmd_batch(args: argparse.Namespace) -> int:
    folder = Path(args.folder)
    out_root = Path(args.output)
    out_root.mkdir(parents=True, exist_ok=True)

    targets = _discover_batch_targets(folder)
    results: list[dict[str, object]] = []
    total_decoded = 0
    total_unknown = 0
    user_decoded = 0
    user_unknown = 0

    for target in targets:
        project_out = out_root / target.stem
        try:
            project = load_project(target)
            summary = export_project(project, project_out)
            total_decoded += summary.decoded_instructions
            total_unknown += summary.unknown_instructions
            user_decoded += summary.user_decoded_instructions
            user_unknown += summary.user_unknown_instructions
            results.append(
                {
                    "name": summary.project_name,
                    "status": "ok",
                    "out_dir": str(project_out.name),
                    "awl_files": len(summary.awl_files),
                    "sources": len(summary.source_files),
                    "decoded_instructions": summary.decoded_instructions,
                    "unknown_instructions": summary.unknown_instructions,
                    "decode_coverage": round(summary.decode_coverage, 4),
                    "total_coverage_pct": round(summary.decode_coverage * 100.0, 2),
                    "user_decoded_instructions": summary.user_decoded_instructions,
                    "user_unknown_instructions": summary.user_unknown_instructions,
                    "user_code_coverage_pct": round(summary.user_code_coverage * 100.0, 2),
                    "flagged_blocks": summary.flagged_blocks,
                }
            )
            print(f"[OK] {summary.project_name} -> {project_out.name}")
        except Exception as exc:  # noqa: BLE001
            results.append(
                {
                    "name": target.stem,
                    "status": "error",
                    "error": str(exc),
                }
            )
            print(f"[ERR] {target.name}: {exc}")

    overall_total = total_decoded + total_unknown
    overall_cov = (total_decoded / overall_total) if overall_total else 1.0
    user_total = user_decoded + user_unknown
    user_cov = (user_decoded / user_total) if user_total else 1.0
    summary_payload = {
        "projects_found": len(targets),
        "projects_succeeded": sum(1 for r in results if r["status"] == "ok"),
        "projects_failed": sum(1 for r in results if r["status"] == "error"),
        "total_decoded_instructions": total_decoded,
        "total_unknown_instructions": total_unknown,
        "overall_decode_coverage": round(overall_cov, 4),
        "total_coverage_pct": round(overall_cov * 100.0, 2),
        "user_decoded_instructions": user_decoded,
        "user_unknown_instructions": user_unknown,
        "user_code_coverage_pct": round(user_cov * 100.0, 2),
        "projects": results,
    }
    summary_path = out_root / "batch_summary.json"
    summary_path.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")
    print(f"Batch complete: {summary_payload['projects_succeeded']}/{len(targets)} succeeded.")
    return 0 if summary_payload["projects_failed"] == 0 else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="open-awl",
        description="Clean-room Classic STEP 7 (.s7p) to .awl/.scl rescue tool.",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="store_true",
        help="Print version and exit.",
    )
    sub = parser.add_subparsers(dest="command", required=False)

    p_inspect = sub.add_parser("inspect", help="Inspect a .s7p folder or .zip archive.")
    p_inspect.add_argument("path", help="Path to extracted .s7p directory or .zip archive.")
    p_inspect.set_defaults(func=_cmd_inspect)

    p_export = sub.add_parser("export", help="Export a project to .awl, .scl, CSV, and report.")
    p_export.add_argument("path", help="Path to extracted .s7p directory or .zip archive.")
    p_export.add_argument("-o", "--output", required=True, help="Output directory.")
    p_export.add_argument("--html", action="store_true", help="Also emit self-contained dossier.html.")
    p_export.add_argument("--lang", choices=("en", "es"), default="en", help="Initial HTML dossier language.")
    p_export.add_argument(
        "--sysmac-dir",
        "--export-sysmac",
        dest="sysmac_dir",
        default="",
        help="Also export Sysmac Studio bundle (variables.csv + st/*.st).",
    )
    p_export.add_argument(
        "--plcopen",
        default="",
        help="Also export PLCopen TC6 XML file to the specified path.",
    )
    p_export.set_defaults(func=_cmd_export)

    p_dossier = sub.add_parser("dossier", help="Render a self-contained EN/ES ISA-101 HTML dossier.")
    p_dossier.add_argument("path", help="Path to extracted .s7p directory or .zip archive.")
    p_dossier.add_argument("-o", "--output", required=True, help="Output HTML file path.")
    p_dossier.add_argument("--lang", choices=("en", "es"), default="en", help="Initial UI language.")
    p_dossier.set_defaults(func=_cmd_dossier)

    p_xref = sub.add_parser("xref", help="Build unified AWL+SCL tag cross-reference.")
    p_xref.add_argument("path", help="Path to extracted .s7p directory or .zip archive.")
    p_xref.add_argument("--format", choices=("md", "json"), default="md", help="Output format.")
    p_xref.add_argument("-o", "--output", default="", help="Optional output file path.")
    p_xref.set_defaults(func=_cmd_xref)

    p_diff = sub.add_parser("diff", help="Compute semantic diff between two .s7p/.zip projects.")
    p_diff.add_argument("old_path", help="Path to baseline .s7p directory or .zip archive.")
    p_diff.add_argument("new_path", help="Path to updated .s7p directory or .zip archive.")
    p_diff.add_argument("--format", choices=("md", "json"), default="md", help="Output format.")
    p_diff.add_argument("-o", "--output", default="", help="Optional output file path.")
    p_diff.set_defaults(func=_cmd_diff)

    p_lint = sub.add_parser("lint", help="Run static PLC linter (OA001-OA006) with SARIF 2.1.0 export.")
    p_lint.add_argument("path", help="Path to extracted .s7p directory or .zip archive.")
    p_lint.add_argument("--format", choices=("md", "json", "sarif"), default="md", help="Output format.")
    p_lint.add_argument("-o", "--output", default="", help="Optional output file path.")
    p_lint.add_argument("--fail-on-error", action="store_true", help="Exit 1 if any ERROR finding exists.")
    p_lint.set_defaults(func=_cmd_lint)

    p_graph = sub.add_parser("graph", help="Reconstruct S7-GRAPH SFC as Markdown, JSON, or SVG.")
    p_graph.add_argument("path", help="Path to extracted .s7p directory or .zip archive.")
    p_graph.add_argument("--block", default="", help="Optional block label (e.g. FB1 or FB 1).")
    p_graph.add_argument("--format", choices=("md", "json", "svg"), default="md", help="Output format.")
    p_graph.add_argument("-o", "--output", default="", help="Optional output file path.")
    p_graph.set_defaults(func=_cmd_graph)

    p_ui = sub.add_parser("ui", help="Launch localhost browser inspector UI.")
    p_ui.add_argument("--port", type=int, default=8765, help="Local TCP port (default: 8765).")
    p_ui.add_argument("--no-browser", action="store_true", help="Do not auto-open the browser.")
    p_ui.set_defaults(func=_cmd_ui)

    p_batch = sub.add_parser("batch", help="Recursively convert all .zip archives and .s7p folders.")
    p_batch.add_argument("folder", help="Root folder containing .zip archives or .s7p directories.")
    p_batch.add_argument("-o", "--output", required=True, help="Output directory.")
    p_batch.set_defaults(func=_cmd_batch)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.version:
        print(f"open-awl {__version__}")
        return 0
    if not args.command:
        parser.error("the following arguments are required: command")
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
