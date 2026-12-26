"""Self-contained bilingual EN/ES ISA-101 HTML dossier generator."""

from __future__ import annotations

import csv
import html
import io
import json
from typing import Any
from xml.etree import ElementTree as ET

from .db_decoder import decode_db_layout
from .emitter import render_block_awl
from .linter import lint_project, summarize_lint
from .logic_ast import parse_awl_networks
from .logic_svg import compute_block_lad_width, render_fbd_svg, render_lad_svg
from .plcopen import export_plcopen_xml
from .project import S7Project
from .st_export import export_sysmac_variables_csv, render_block_st, render_network_st
from .symbols import SymbolTable
from .xref import build_xref


def _symbols_to_csv_string(symbols: SymbolTable) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Name", "Data Type", "Logical Address", "Comment"])
    for entry in symbols.entries:
        writer.writerow([entry.symbol, entry.data_type, entry.address, entry.comment])
    return buf.getvalue()


def _symbols_to_tia_xml_string(symbols: SymbolTable, table_name: str) -> str:
    doc = ET.Element("Document")
    eng = ET.SubElement(doc, "Engineering", {"version": "V17"})
    tag_table = ET.SubElement(eng, "SW.Tags.PlcTagTable", {"ID": "0"})
    tt_attrs = ET.SubElement(tag_table, "AttributeList")
    ET.SubElement(tt_attrs, "Name").text = table_name
    obj_list = ET.SubElement(tag_table, "ObjectList")

    tag_id = 1
    prefixes = ("I ", "IB ", "IW ", "ID ", "Q ", "QB ", "QW ", "QD ", "M ", "MB ", "MW ", "MD ", "T ", "C ", "PI", "PQ")
    for entry in symbols.entries:
        addr = entry.address.upper()
        if not addr.startswith(prefixes):
            continue
        plc_tag = ET.SubElement(
            obj_list,
            "SW.Tags.PlcTag",
            {"ID": str(tag_id), "CompositionName": "Tags"},
        )
        tag_id += 1
        attrs = ET.SubElement(plc_tag, "AttributeList")
        ET.SubElement(attrs, "DataTypeName").text = entry.data_type or "Bool"
        ET.SubElement(attrs, "LogicalAddress").text = f"%{addr.replace(' ', '')}"
        ET.SubElement(attrs, "Name").text = entry.symbol or addr
        if entry.comment:
            t_obj_list = ET.SubElement(plc_tag, "ObjectList")
            ml_text = ET.SubElement(
                t_obj_list,
                "MultilingualText",
                {"ID": str(tag_id), "CompositionName": "Comment"},
            )
            tag_id += 1
            ml_items = ET.SubElement(ml_text, "ObjectList")
            item = ET.SubElement(
                ml_items,
                "MultilingualTextItem",
                {"ID": str(tag_id), "CompositionName": "Items"},
            )
            tag_id += 1
            item_attrs = ET.SubElement(item, "AttributeList")
            ET.SubElement(item_attrs, "Culture").text = "en-US"
            ET.SubElement(item_attrs, "Text").text = entry.comment

    ET.indent(doc, space="  ")
    return ET.tostring(doc, encoding="unicode", xml_declaration=True)


def _build_sysmac_checklist_md(project: S7Project, blocks_data: list[dict[str, Any]]) -> str:
    rows: list[str] = []
    total_g = 0
    total_ng = 0
    for b in blocks_data:
        if b.get("isSource") or b.get("isSystemRuntime") or b.get("s7Graph"):
            continue
        nets = b.get("logicNetworks") or []
        if not nets:
            continue
        g_cnt = sum(1 for n in nets if n.get("isGraphical"))
        ng_cnt = len(nets) - g_cnt
        total_g += g_cnt
        total_ng += ng_cnt
        reasons = sorted({str(n.get("unsupportedReason", "")).strip() for n in nets if not n.get("isGraphical") and n.get("unsupportedReason")})
        note = "; ".join(reasons[:3]) if reasons else ("OK" if ng_cnt == 0 else "Manual review")
        rows.append(f"| {b['label']} | {b['language']} | {g_cnt} | {ng_cnt} | {note} |")

    lines = [
        f"# Sysmac Migration Checklist — {project.name}",
        "",
        f"- Executable blocks analyzed: {len(rows)}",
        f"- Graphical networks (auto-translated to ST): {total_g}",
        f"- Non-graphical STL networks (manual review required): {total_ng}",
        "",
    ]
    if rows:
        lines.extend([
            "| Block | Language | Graphical | Manual Review | Notes |",
            "| --- | --- | ---: | ---: | --- |",
            *rows,
        ])
    else:
        lines.append("No executable OB/FC/FB logic networks found.")
    return "\n".join(lines) + "\n"


def _build_payload(project: S7Project) -> dict[str, Any]:
    blocks_data: list[dict[str, Any]] = []
    sysmac_st_parts: list[str] = []
    fb_by_num = {b.block_number: b for b in project.blocks if b.block_type == "FB"}
    for blk in project.blocks:
        code = render_block_awl(blk, project.symbols)
        logic_networks: list[dict[str, Any]] = []
        st_code = ""
        db_fields_data: list[dict[str, Any]] = []
        if blk.block_type == "DB":
            parent_fb = fb_by_num.get(blk.parent_fb) if blk.parent_fb is not None else None
            db_fields_data = [f.to_dict() for f in decode_db_layout(blk, parent_fb=parent_fb)]
        elif blk.block_type in ("OB", "FC", "FB") and blk.s7_graph is None and not blk.is_system_runtime:
            networks = parse_awl_networks(code)
            block_lad_width = compute_block_lad_width(networks)
            for net in networks:
                is_g = bool(net.is_graphical and net.rungs)
                logic_networks.append(
                    {
                        "index": net.index,
                        "title": net.title,
                        "isGraphical": is_g,
                        "unsupportedReason": net.unsupported_reason or "",
                        "rawAwl": net.raw_awl,
                        "ladSvg": render_lad_svg(net, min_width=block_lad_width) if is_g else "",
                        "fbdSvg": render_fbd_svg(net) if is_g else "",
                        "stCode": render_network_st(net),
                    }
                )
            st_code = render_block_st(blk, project.symbols)
            if st_code.strip():
                sysmac_st_parts.append(st_code.rstrip())
        has_graphical_logic = any(n["isGraphical"] for n in logic_networks)
        if blk.language == "LAD" and has_graphical_logic:
            default_view = "lad"
        elif blk.language == "FBD" and has_graphical_logic:
            default_view = "fbd"
        else:
            default_view = "awl"
        blocks_data.append(
            {
                "id": f"blk-{blk.filename_stem}",
                "stem": blk.filename_stem,
                "label": blk.label,
                "filename": f"{blk.filename_stem}.awl",
                "blockType": blk.block_type,
                "language": blk.language,
                "title": blk.title or blk.label,
                "flagged": bool(blk.flags),
                "isSystemRuntime": blk.is_system_runtime,
                "flags": blk.flags,
                "parentFb": blk.parent_fb,
                "networks": max(1, len(blk.network_lengths)),
                "decoded": blk.decoded_count,
                "unknown": blk.unknown_count,
                "coveragePct": round(blk.coverage * 100.0, 1),
                "isSource": False,
                "code": code,
                "stCode": st_code,
                "logicNetworks": logic_networks,
                "hasGraphicalLogic": has_graphical_logic,
                "defaultView": default_view,
                "dbFields": db_fields_data,
                "s7Graph": blk.s7_graph.to_dict() if blk.s7_graph is not None else None,
                "s7GraphSvg": blk.s7_graph.to_svg() if blk.s7_graph is not None else "",
            }
        )

    for source in project.verbatim_sources:
        if source.extension.lower() == ".scl":
            sysmac_st_parts.append(
                f"(* Verbatim STEP 7 SCL Source: {source.filename} *)\n{source.content.rstrip()}"
            )

    for idx, src in enumerate(project.verbatim_sources):
        blocks_data.append(
            {
                "id": f"src-{idx}",
                "label": src.filename,
                "filename": src.filename,
                "blockType": "SCL" if src.extension.lower() == ".scl" else "AWL",
                "language": "SCL" if src.extension.lower() == ".scl" else "STL",
                "title": src.relative_path,
                "flagged": False,
                "flags": [],
                "parentFb": None,
                "networks": 1,
                "decoded": 0,
                "unknown": 0,
                "coveragePct": 100.0,
                "isSource": True,
                "code": src.content,
            }
        )

    symbols_data = [
        {
            "symbol": e.symbol,
            "dataType": e.data_type,
            "address": e.address,
            "comment": e.comment,
        }
        for e in project.symbols.entries
    ]

    instance_dbs = sum(1 for b in project.blocks if b.block_type == "DB" and b.parent_fb is not None)
    shared_dbs = sum(1 for b in project.blocks if b.block_type == "DB" and b.parent_fb is None)
    lint_findings = lint_project(project)
    graph_blocks = [b for b in project.blocks if b.s7_graph is not None]
    exec_blocks = [b for b in project.blocks if b.block_type in ("OB", "FB", "FC")]
    default_tab = (
        "graph"
        if graph_blocks and len(graph_blocks) == len(exec_blocks) and not project.verbatim_sources
        else "blocks"
    )

    return {
        "projectName": project.name,
        "defaultTab": default_tab,
        "graphCount": len(graph_blocks),
        "kpis": {
            "symbols": len(project.symbols),
            "blocks": len(project.blocks),
            "userCoveragePct": round(project.user_code_coverage * 100.0, 1),
            "totalCoveragePct": round(project.decode_coverage * 100.0, 1),
            "sources": len(project.verbatim_sources),
            "instanceDbs": instance_dbs,
            "sharedDbs": shared_dbs,
            "flagged": sum(1 for b in project.blocks if b.is_s7_graph),
        },
        "blocks": blocks_data,
        "symbols": symbols_data,
        "hardware": [d.to_dict() for d in project.hardware],
        "xref": build_xref(project).to_dict(),
        "lint": {
            "summary": summarize_lint(lint_findings),
            "findings": lint_findings,
        },
        "csvText": _symbols_to_csv_string(project.symbols),
        "tiaXmlText": _symbols_to_tia_xml_string(project.symbols, project.name),
        "sysmacProgramSt": "\n\n".join(sysmac_st_parts) if sysmac_st_parts else "(* No executable OB/FC/FB blocks found for Sysmac ST export *)\n",
        "sysmacVariablesCsv": export_sysmac_variables_csv(project.symbols),
        "sysmacChecklistMd": _build_sysmac_checklist_md(project, blocks_data),
        "plcopenXml": export_plcopen_xml(project),
    }


def render_html_dossier(project: S7Project, lang: str = "en") -> str:
    """Render a single self-contained bilingual EN/ES ISA-101 HTML dossier."""
    initial_lang = "es" if str(lang).lower().startswith("es") else "en"
    payload_json = json.dumps(_build_payload(project)).replace("</", "<\\/")
    safe_title = html.escape(f"open-awl — {project.name}")

    return f"""<!DOCTYPE html>
<html lang="{initial_lang}" data-theme="light" data-layout="classic">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{safe_title}</title>
<style>
  :root, [data-theme="light"] {{
    --bg-canvas: #ECEEF2;
    --bg-surface: #F7F8FA;
    --bg-elevated: #FFFFFF;
    --ink-primary: #1E242B;
    --ink-secondary: #525D6B;
    --border: #CFD5DE;
    --accent-error: #DC2626;
    --accent-error-bg: #FEE2E2;
    --accent-warn: #D97706;
    --accent-warn-bg: #FEF3C7;
    --accent-info: #0369A1;
    --accent-info-bg: #E0F2FE;
    --accent-active: #2563EB;
    --accent-active-bg: #DBEAFE;
    --code-bg: #F1F3F6;
    --font-mono: ui-monospace, "Cascadia Code", "JetBrains Mono", Consolas, monospace;
    --bg: var(--bg-canvas);
    --surface: var(--bg-elevated);
    --surface-alt: var(--bg-surface);
    --text: var(--ink-primary);
    --muted: var(--ink-secondary);
    --accent: var(--accent-active);
    --accent-soft: var(--accent-active-bg);
    --warn: var(--accent-warn);
    --warn-bg: var(--accent-warn-bg);
    --ok: #1b7f4b;
    --kw: #0550AE;
    --op: #953800;
    --sym: #116329;
    --num: #9A3412;
    --cmt: #6B7280;
    --net: #0B5394;
    --net-bg: #E8F1F8;
  }}
  [data-theme="dark"] {{
    --bg-canvas: #1C2026;
    --bg-surface: #252B33;
    --bg-elevated: #2D3540;
    --ink-primary: #E2E6EC;
    --ink-secondary: #98A2B3;
    --border: #38414D;
    --accent-error: #DC2626;
    --accent-error-bg: rgba(220, 38, 38, 0.22);
    --accent-warn: #D97706;
    --accent-warn-bg: rgba(217, 119, 6, 0.22);
    --accent-info: #0369A1;
    --accent-info-bg: rgba(3, 105, 161, 0.24);
    --accent-active: #2563EB;
    --accent-active-bg: rgba(37, 99, 235, 0.24);
    --code-bg: #161A20;
    --font-mono: ui-monospace, "Cascadia Code", "JetBrains Mono", Consolas, monospace;
    --bg: var(--bg-canvas);
    --surface: var(--bg-elevated);
    --surface-alt: var(--bg-surface);
    --text: var(--ink-primary);
    --muted: var(--ink-secondary);
    --accent: var(--accent-active);
    --accent-soft: var(--accent-active-bg);
    --warn: var(--accent-warn);
    --warn-bg: var(--accent-warn-bg);
    --ok: #3fb950;
    --kw: #79C0FF;
    --op: #FFA657;
    --sym: #7EE787;
    --num: #FDBA74;
    --cmt: #8B949E;
    --net: #79C0FF;
    --net-bg: #1D2D3E;
    --svg-bg: #2D3540;
    --svg-hdr-bg: #252B33;
    --svg-hdr-line: #38414D;
    --svg-hdr-title: #E2E6EC;
    --svg-badge-bg: #2563EB;
    --svg-badge-txt: #FFFFFF;
    --svg-wire: #98A2B3;
    --svg-rail: #CBD5E1;
    --svg-sym: #E2E6EC;
    --svg-sym-accent: #60A5FA;
    --svg-var-lbl: #E2E6EC;
    --svg-pin-lbl: #98A2B3;
    --svg-inst-lbl: #93C5FD;
    --svg-box: #252B33;
    --svg-box-stroke: #98A2B3;
    --svg-box-hdr: #333C48;
    --svg-box-title: #E2E6EC;
    --svg-neg-dot: #2D3540;
    --svg-sep: #475569;
    --svg-rung-lbl: #98A2B3;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: "Segoe UI", system-ui, -apple-system, Arial, sans-serif;
    background: var(--bg);
    color: var(--text);
    font-size: 14px;
    line-height: 1.5;
  }}
  header.topbar {{
    position: sticky;
    top: 0;
    z-index: 20;
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
    padding: 8px 18px;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
  }}
  html.embedded header.topbar .controls {{ display: none; }}
  .header-right {{ display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }}
  input.global-search {{
    padding: 6px 10px;
    border: 1px solid var(--border);
    border-radius: 4px;
    background: var(--bg-elevated);
    color: var(--ink-primary);
    font-size: 13px;
    min-width: 210px;
  }}
  input.global-search:focus {{ outline: 2px solid var(--accent-active); outline-offset: 1px; }}
  .graph-card {{
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 12px;
    margin-bottom: 12px;
  }}
  .graph-card-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 10px;
    padding-bottom: 8px;
    border-bottom: 1px solid var(--border);
  }}
  .graph-svg-wrap {{
    overflow-x: auto;
    text-align: center;
  }}
  .graph-svg-wrap svg {{
    width: auto;
    max-width: 100%;
    height: auto;
  }}
  .brand {{ display: flex; flex-direction: column; gap: 2px; }}
  .brand h1 {{ margin: 0; font-size: 20px; font-weight: 700; letter-spacing: 0.01em; }}
  .brand .meta {{ font-size: 12px; color: var(--ink-secondary); }}
  .controls {{ display: flex; gap: 8px; align-items: center; }}
  button.btn {{
    background: var(--bg-elevated);
    color: var(--ink-primary);
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }}
  button.btn:hover {{ border-color: var(--accent-active); }}
  button.btn.primary {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
  button.btn.primary:hover {{ opacity: 0.92; color: #fff; }}
  .kpis {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
  }}
  .kpi {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    height: 26px;
    padding: 0 10px;
    font-size: 12px;
    font-weight: 600;
    border: 1px solid #CFD5DE;
    background: #FFFFFF;
    border-radius: 4px;
    color: #1E242B;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }}
  [data-theme="dark"] .kpi {{
    background: #2D3540;
    border-color: #38414D;
    color: #E2E6EC;
  }}
  .kpi.sev-error {{ background: #FEE2E2; border-color: #DC2626; color: #B91C1C; }}
  [data-theme="dark"] .kpi.sev-error {{ background: rgba(220, 38, 38, 0.22); border-color: #EF4444; color: #FCA5A5; }}
  .kpi.sev-warn {{ background: #FEF3C7; border-color: #D97706; color: #B45309; }}
  [data-theme="dark"] .kpi.sev-warn {{ background: rgba(217, 119, 6, 0.22); border-color: #F59E0B; color: #FCD34D; }}
  .kpi.sev-info {{ background: #E0F2FE; border-color: #0369A1; color: #0369A1; }}
  [data-theme="dark"] .kpi.sev-info {{ background: rgba(3, 105, 161, 0.24); border-color: #38BDF8; color: #93C5FD; }}
  .tabs {{
    display: flex;
    flex-wrap: wrap;
    max-width: 100%;
    gap: 2px;
    padding: 0 14px;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
  }}
  .tab {{
    font-family: inherit;
    font-size: 13px;
    font-weight: 600;
    line-height: 1.3;
    padding: 8px 12px;
    color: var(--ink-secondary);
    background: transparent;
    border: none;
    border-bottom: 2px solid transparent;
    cursor: pointer;
  }}
  .tab.active {{
    color: #1D4ED8;
    border-bottom: 2px solid #2563EB;
  }}
  [data-theme="dark"] .tab.active {{
    color: #93C5FD;
    border-bottom: 2px solid #2563EB;
  }}
  main {{ padding: 12px; }}
  .workspace {{
    display: grid;
    grid-template-columns: 260px minmax(0, 1fr);
    gap: 12px;
    min-height: 520px;
  }}
  @media (max-width: 820px) {{
    .workspace {{ grid-template-columns: 1fr; }}
  }}
  .sidebar, .codepane, .panel {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 6px;
  }}
  .sidebar {{ display: flex; flex-direction: column; overflow: hidden; }}
  .sidebar-head {{
    padding: 8px 12px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    color: var(--ink-secondary);
    background: var(--surface-alt);
    border-bottom: 1px solid var(--border);
  }}
  .block-list {{ list-style: none; margin: 0; padding: 0; overflow-y: auto; max-height: 600px; }}
  .block-item {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    padding: 7px 10px;
    border: 0;
    border-left: 3px solid transparent;
    border-radius: 0;
    cursor: pointer;
    font-family: inherit;
    font-size: 13px;
    font-weight: 400;
  }}
  .block-item:hover {{ background: #F7F8FA; }}
  [data-theme="dark"] .block-item:hover {{ background: #333C48; }}
  .block-item.active,
  .block-item.active:hover {{
    background: #DBEAFE;
    border-left: 3px solid #2563EB;
    color: #1D4ED8;
    font-weight: 600;
  }}
  [data-theme="dark"] .block-item.active,
  [data-theme="dark"] .block-item.active:hover {{
    background: rgba(37, 99, 235, 0.24);
    border-left: 3px solid #2563EB;
    color: #E2E6EC;
  }}
  .block-item .badge {{
    font-family: inherit;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.03em;
    text-transform: uppercase;
    padding: 2px 6px;
    border-radius: 4px;
    background: #F7F8FA;
    color: #525D6B;
    border: 1px solid #CFD5DE;
    white-space: nowrap;
    flex-shrink: 0;
  }}
  .block-item.active .badge {{
    background: #FFFFFF;
    color: #1D4ED8;
    border-color: #93C5FD;
  }}
  [data-theme="dark"] .block-item .badge {{
    background: #252B33;
    color: #CBD5E1;
    border-color: #38414D;
  }}
  [data-theme="dark"] .block-item.active .badge {{
    background: rgba(37, 99, 235, 0.18);
    color: #E2E6EC;
    border-color: #3B82F6;
  }}
  .badge {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 11px;
    font-weight: 600;
    line-height: 1.3;
    padding: 2px 7px;
    border-radius: 4px;
    background: #F7F8FA;
    border: 1px solid #CFD5DE;
    color: #525D6B;
    white-space: nowrap;
  }}
  [data-theme="dark"] .badge {{
    background: #252B33;
    border-color: #38414D;
    color: #CBD5E1;
  }}
  .badge.flag, .badge.sev-warn {{
    background: #FEF3C7;
    border-color: #D97706;
    color: #B45309;
  }}
  [data-theme="dark"] .badge.flag, [data-theme="dark"] .badge.sev-warn {{
    background: rgba(217, 119, 6, 0.22);
    border-color: #F59E0B;
    color: #FCD34D;
  }}
  .badge.err, .badge.sev-error {{
    background: #FEE2E2;
    border-color: #DC2626;
    color: #B91C1C;
  }}
  [data-theme="dark"] .badge.err, [data-theme="dark"] .badge.sev-error {{
    background: rgba(220, 38, 38, 0.22);
    border-color: #EF4444;
    color: #FCA5A5;
  }}
  .badge.info, .badge.sev-info {{
    background: #E0F2FE;
    border-color: #0369A1;
    color: #0369A1;
  }}
  [data-theme="dark"] .badge.info, [data-theme="dark"] .badge.sev-info {{
    background: rgba(3, 105, 161, 0.24);
    border-color: #38BDF8;
    color: #93C5FD;
  }}
  .pill {{
    background: var(--surface-alt);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }}
  .pill.active {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
  .codepane {{ display: flex; flex-direction: column; overflow: hidden; }}
  .code-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    padding: 8px 14px;
    min-height: 44px;
    background: var(--surface-alt);
    border-bottom: 1px solid var(--border);
  }}
  .code-head #active-block-title {{
    font-family: inherit;
    font-size: 14px;
    font-weight: 700;
    color: var(--ink-primary);
  }}
  .code-head .badge, .code-head .meta {{
    font-family: inherit;
    font-size: 11px;
    font-weight: 600;
    padding: 2px 7px;
    border-radius: 4px;
    border: 1px solid var(--border);
    background: var(--bg-elevated);
    color: var(--ink-secondary);
  }}
  .code-head .seg-btn {{
    font-family: inherit;
    font-size: 12px;
    font-weight: 600;
    padding: 4px 9px;
    background: var(--bg-elevated);
    color: var(--ink-primary);
  }}
  .code-head .seg-btn.active {{
    background: #2563EB;
    color: #FFFFFF;
  }}
  .code-head .btn {{
    font-family: inherit;
    font-size: 12px;
    font-weight: 600;
    padding: 5px 10px;
    border-radius: 4px;
    background: #FFFFFF;
    color: #1E242B;
    border: 1px solid #CFD5DE;
  }}
  [data-theme="dark"] .code-head .btn {{
    background: #2D3540;
    color: #E2E6EC;
    border-color: #38414D;
  }}
  .code-head .btn.primary,
  [data-theme="dark"] .code-head .btn.primary,
  .code-head .btn-primary,
  [data-theme="dark"] .code-head .btn-primary {{
    background: #2563EB;
    color: #FFFFFF;
    border-color: #2563EB;
  }}
  pre.code {{
    margin: 0;
    padding: 12px 14px;
    background: var(--code-bg);
    overflow: auto;
    font-family: ui-monospace, "Cascadia Code", "JetBrains Mono", Consolas, monospace;
    font-size: 13px;
    line-height: 1.5;
    max-height: 620px;
    white-space: pre;
  }}
  .hl-kw {{ color: var(--kw); font-weight: 600; }}
  .hl-op {{ color: var(--op); }}
  .hl-sym {{ color: var(--sym); }}
  .hl-num {{ color: var(--num); }}
  .hl-cmt {{ color: var(--cmt); font-style: italic; }}
  .hl-net {{ display: inline-block; width: 100%; background: var(--net-bg); color: var(--net); font-weight: 600; padding: 0 4px; margin: 2px 0; }}
  .seg-toggle {{
    display: inline-flex;
    border: 1px solid var(--border);
    border-radius: 4px;
    overflow: hidden;
  }}
  .seg-btn {{
    background: var(--surface);
    color: var(--text);
    border: none;
    border-right: 1px solid var(--border);
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }}
  .seg-btn:last-child {{ border-right: none; }}
  .seg-btn.active {{ background: var(--accent); color: #fff; }}
  .seg-btn:disabled {{ opacity: 0.45; cursor: not-allowed; }}
  .bulk-view-toggle {{
    margin-left: auto;
    align-self: center;
    margin-top: 4px;
    margin-bottom: 4px;
    flex-wrap: wrap;
    max-width: 100%;
  }}
  .bulk-view-toggle .seg-btn {{
    font-family: inherit;
    font-size: 12px;
    font-weight: 600;
    padding: 3px 8px;
    background: var(--surface);
    color: var(--text);
  }}
  .bulk-view-toggle .seg-btn.active {{
    background: #2563EB;
    color: #FFFFFF;
  }}
  .logic-card {{
    border: 1px solid var(--border);
    border-radius: 6px;
    background: var(--surface-alt);
    margin-bottom: 0;
    overflow: hidden;
  }}
  .logic-card-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    padding: 6px 12px;
    background: var(--surface-alt);
    border-bottom: 1px solid var(--border);
    font-size: 13px;
    line-height: 1.3;
  }}
  .logic-card-head strong {{ font-weight: 600; }}
  .logic-copy-png, .graph-copy-png {{
    font-family: inherit;
    font-size: 12px;
    font-weight: 600;
    line-height: 1.2;
    padding: 5px 10px;
    border-radius: 4px;
  }}
  .logic-svg-wrap {{
    overflow-x: auto;
    padding: 8px 10px;
    background: var(--bg-elevated);
  }}
  .logic-svg-wrap svg .svg-hdr {{ display: none; }}
  .logic-svg-wrap svg.lad-svg {{ display: block; width: 100%; height: auto; }}
  .logic-svg-wrap svg.lad-svg.wide-svg {{ display: block; width: auto; min-width: 100%; max-width: none; height: auto; }}
  .logic-svg-wrap svg.fbd-svg {{ display: block; max-width: 100%; height: auto; }}
  [data-theme="dark"] .logic-svg-wrap svg .bg {{ fill: var(--svg-bg); }}
  [data-theme="dark"] .logic-svg-wrap svg .hdr-bg {{ fill: var(--svg-hdr-bg); }}
  [data-theme="dark"] .logic-svg-wrap svg .hdr-line {{ stroke: var(--svg-hdr-line); }}
  [data-theme="dark"] .logic-svg-wrap svg .hdr-title {{ fill: var(--svg-hdr-title); }}
  [data-theme="dark"] .logic-svg-wrap svg .badge-bg {{ fill: var(--svg-badge-bg); }}
  [data-theme="dark"] .logic-svg-wrap svg .badge-txt {{ fill: var(--svg-badge-txt); }}
  [data-theme="dark"] .logic-svg-wrap svg .wire {{ stroke: var(--svg-wire); }}
  [data-theme="dark"] .logic-svg-wrap svg .rail {{ stroke: var(--svg-rail); }}
  [data-theme="dark"] .logic-svg-wrap svg .sym {{ stroke: var(--svg-sym); }}
  [data-theme="dark"] .logic-svg-wrap svg .sym-accent {{ fill: var(--svg-sym-accent); }}
  [data-theme="dark"] .logic-svg-wrap svg .var-lbl {{ fill: var(--svg-var-lbl); }}
  [data-theme="dark"] .logic-svg-wrap svg .pin-lbl {{ fill: var(--svg-pin-lbl); }}
  [data-theme="dark"] .logic-svg-wrap svg .inst-lbl {{ fill: var(--svg-inst-lbl); }}
  [data-theme="dark"] .logic-svg-wrap svg .box {{ fill: var(--svg-box); stroke: var(--svg-box-stroke); }}
  [data-theme="dark"] .logic-svg-wrap svg .box-hdr {{ fill: var(--svg-box-hdr); }}
  [data-theme="dark"] .logic-svg-wrap svg .box-title {{ fill: var(--svg-box-title); }}
  [data-theme="dark"] .logic-svg-wrap svg .neg-dot {{ fill: var(--svg-neg-dot); stroke: var(--svg-sym); }}
  [data-theme="dark"] .logic-svg-wrap svg .sep {{ stroke: var(--svg-sep); }}
  [data-theme="dark"] .logic-svg-wrap svg .rung-lbl {{ fill: var(--svg-rung-lbl); }}
  .logic-stl-badge {{
    display: inline-block;
    font-size: 11px;
    font-weight: 600;
    padding: 2px 7px;
    border-radius: 3px;
    background: var(--surface);
    border: 1px solid var(--border);
    color: var(--muted);
  }}
  .panel {{ padding: 12px; }}
  #view-symbols.panel, #view-xref.panel, #view-lint.panel, #view-hardware.panel {{
    padding: 0;
    overflow: hidden;
  }}
  #view-symbols.panel > .toolbar,
  #view-xref.panel > .toolbar,
  #view-lint.panel > .toolbar,
  #view-hardware.panel > .toolbar {{
    padding: 8px 12px;
    margin-bottom: 0;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
  }}
  .hw-subhdr {{
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    padding: 8px 12px;
    background: var(--bg-surface);
    color: var(--ink-secondary);
    border-bottom: 1px solid var(--border);
  }}
  .hw-subhdr + table {{ border-top: 0; }}
  .hw-subhdr.sub-next {{ border-top: 1px solid var(--border); }}
  .toolbar {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 10px;
  }}
  input.search {{
    padding: 6px 10px;
    border: 1px solid var(--border);
    border-radius: 4px;
    background: var(--surface-alt);
    color: var(--text);
    min-width: 260px;
    font-size: 12px;
  }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; background: var(--bg-elevated); }}
  th {{
    text-align: left;
    padding: 7px 10px;
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    background: var(--bg-surface);
    color: var(--ink-secondary);
    border-bottom: 1px solid var(--border);
  }}
  td {{
    text-align: left;
    padding: 7px 10px;
    font-size: 13px;
    font-weight: 400;
    border-bottom: 1px solid var(--border);
  }}
  tbody tr:hover td {{ background: #F7F8FA; }}
  [data-theme="dark"] tbody tr:hover td {{ background: #333C48; }}
  td.mono, th.mono, td code {{ font-family: var(--font-mono); }}
  td.num, th.num {{ font-variant-numeric: tabular-nums; text-align: right; }}
  table a, table .xref-jump, table .lint-jump {{
    color: #1D4ED8;
    text-decoration: none;
    font-weight: 600;
  }}
  table a:hover, table .xref-jump:hover, table .lint-jump:hover {{ text-decoration: underline; }}
  [data-theme="dark"] table a,
  [data-theme="dark"] table .xref-jump,
  [data-theme="dark"] table .lint-jump {{ color: #93C5FD; }}
  .panel .btn {{
    border-radius: 4px;
    font-size: 12px;
    font-weight: 600;
    padding: 4px 10px;
  }}
  .hidden {{ display: none !important; }}
  footer {{
    padding: 12px 18px;
    color: var(--muted);
    font-size: 11px;
    border-top: 1px solid var(--border);
    margin-top: 16px;
  }}
  .in-iframe footer {{ display: none; }}

  /* Compact Sidebar Layout Mode (docs/design_guidelines.md Section 2) */
  .compact-shell {{ display: none; }}
  [data-layout="compact"] header.topbar,
  [data-layout="compact"] nav.tabs,
  [data-layout="compact"] body > main {{ display: none !important; }}
  [data-layout="compact"] .compact-shell {{
    display: grid;
    grid-template-columns: 220px minmax(0, 1fr);
    min-height: 100vh;
    width: 100%;
    background: var(--bg-canvas);
  }}
  .compact-sidebar {{
    background: var(--bg-surface);
    border-right: 1px solid var(--border);
    padding: 16px 14px;
    position: sticky;
    top: 0;
    height: 100vh;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }}
  .compact-brand-title {{ font-weight: 700; font-size: 16px; color: var(--ink-primary); }}
  .compact-brand-sub {{ font-size: 12px; color: var(--ink-secondary); }}
  .compact-nav {{ display: flex; flex-direction: column; gap: 2px; }}
  .compact-nav a {{
    color: var(--ink-primary);
    text-decoration: none;
    padding: 6px 10px;
    border-radius: 5px;
    font-size: 13px;
    font-weight: 500;
  }}
  .compact-nav a:hover {{ background: var(--bg-canvas); color: var(--accent-active); }}
  html.embedded .compact-theme-btn {{ display: none; }}
  .compact-main {{
    padding: 20px 24px 40px;
    max-width: none;
    width: 100%;
    min-width: 0;
  }}
  .compact-overview-head {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 14px;
  }}
  .compact-overview-head h1 {{ margin: 0; font-size: 20px; color: var(--ink-primary); }}
  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(175px, 1fr));
    gap: 10px;
    margin-bottom: 22px;
  }}
  .kpi-card {{
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    border-radius: 5px;
    padding: 10px 12px;
  }}
  .kpi-card-label {{
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--ink-secondary);
  }}
  .kpi-card-value {{
    font-size: 16px;
    font-weight: 700;
    margin-top: 3px;
    color: var(--ink-primary);
    font-variant-numeric: tabular-nums;
    word-break: break-word;
  }}
  .compact-section {{
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    border-radius: 5px;
    padding: 16px 18px;
    margin-bottom: 18px;
  }}
  .compact-section h2 {{
    margin: 0 0 12px;
    font-size: 16px;
    font-weight: 700;
    color: var(--ink-primary);
    border-bottom: 1px solid var(--border);
    padding-bottom: 6px;
  }}
  .compact-block-card {{
    border: 1px solid var(--border);
    border-radius: 5px;
    background: var(--bg-surface);
    padding: 10px 12px;
    margin-bottom: 12px;
  }}
  .compact-block-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 8px;
  }}
</style>
</head>
<body>
<script>
  try {{ if (window.self !== window.top) {{ document.documentElement.classList.add('in-iframe'); }} }} catch (e) {{ document.documentElement.classList.add('in-iframe'); }}
  try {{ if (window.self !== window.top) document.documentElement.classList.add('embedded'); }} catch (_) {{ document.documentElement.classList.add('embedded'); }}
  try {{
    const savedTheme = localStorage.getItem('open-awl-theme');
    if (savedTheme === 'dark' || savedTheme === 'light') {{
      document.documentElement.setAttribute('data-theme', savedTheme);
    }}
  }} catch (_e) {{}}
  try {{
    const parentLayout = (window.parent && window.parent !== window)
      ? window.parent.document.documentElement.getAttribute('data-layout')
      : null;
    const savedLayout = parentLayout || localStorage.getItem('open-awl-layout');
    if (savedLayout === 'compact' || savedLayout === 'classic') {{
      document.documentElement.setAttribute('data-layout', savedLayout);
    }}
  }} catch (_e) {{}}
</script>

<header class="topbar">
  <div class="brand">
    <h1 id="project-title"></h1>
    <div class="meta"><span data-i18n="subtitle">open-awl ISA-101 Dossier</span> &middot; STEP 7 V5.x</div>
  </div>
  <div class="kpis" id="kpi-bar"></div>
  <div class="header-right">
    <input class="global-search" id="global-search" type="search" />
    <div class="controls">
      <button class="btn" id="btn-lang" type="button">EN / ES</button>
      <button class="btn" id="btn-theme" type="button"></button>
    </div>
  </div>
</header>

<nav class="tabs">
  <button class="tab active" data-tab="blocks" type="button" data-i18n="tabBlocks"></button>
  <button class="tab hidden" id="tab-btn-graph" data-tab="graph" type="button" data-i18n="tabGraph"></button>
  <button class="tab" data-tab="symbols" type="button" data-i18n="tabSymbols"></button>
  <button class="tab" data-tab="xref" type="button" data-i18n="tabXref"></button>
  <button class="tab" data-tab="lint" type="button" data-i18n="tabLint"></button>
  <button class="tab" data-tab="hardware" type="button" data-i18n="tabHardware"></button>
  <button class="tab" data-tab="sysmac" type="button" data-i18n="tabSysmac"></button>
  <button class="tab" data-tab="plcopen" type="button" data-i18n="tabPlcopen"></button>
  <div class="seg-toggle bulk-view-toggle" id="bulk-view-toggle" role="group" aria-label="View all networks as">
    <button class="seg-btn active" id="bulk-view-default" data-bulk-view="default" type="button">Default</button>
    <button class="seg-btn" id="bulk-view-lad" data-bulk-view="lad" type="button">All LAD</button>
    <button class="seg-btn" id="bulk-view-fbd" data-bulk-view="fbd" type="button">All FBD</button>
    <button class="seg-btn" id="bulk-view-st" data-bulk-view="st" type="button">All ST</button>
    <button class="seg-btn" id="bulk-view-awl" data-bulk-view="awl" type="button">All AWL</button>
  </div>
</nav>

<main>
  <div id="view-blocks" class="workspace">
    <aside class="sidebar">
      <div class="sidebar-head" data-i18n="blockExplorer"></div>
      <ul class="block-list" id="block-list"></ul>
    </aside>
    <section class="codepane">
      <div class="code-head">
        <div>
          <strong id="active-block-title">—</strong>
          <span class="badge" id="active-block-meta" style="margin-left:6px"></span>
        </div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          <div id="logic-view-toggle" class="seg-toggle hidden" role="group" aria-label="View mode">
            <button class="seg-btn" id="btn-view-lad" data-view="lad" type="button">LAD</button>
            <button class="seg-btn" id="btn-view-fbd" data-view="fbd" type="button">FBD</button>
            <button class="seg-btn" id="btn-view-st" data-view="st" type="button">ST</button>
            <button class="seg-btn" id="btn-view-awl" data-view="awl" type="button">AWL</button>
          </div>
          <button class="btn" id="btn-copy" type="button" data-i18n="copy"></button>
          <button class="btn primary" id="btn-dl-block" type="button" data-i18n="download"></button>
        </div>
      </div>
      <div id="runtime-panel" class="hidden" style="border-bottom:1px solid var(--border);padding:12px;background:var(--surface-alt)">
        <div style="padding:10px 12px;border:1px solid var(--border);border-radius:4px;background:var(--bg-elevated);margin-bottom:8px">
          <strong data-i18n="runtimeTitle"></strong>
          <div style="font-size:12.5px;color:var(--muted);margin-top:4px" data-i18n="runtimeDesc"></div>
        </div>
        <details id="runtime-details">
          <summary style="cursor:pointer;font-size:12px;font-weight:600;color:var(--accent)" data-i18n="runtimeRawToggle"></summary>
          <pre class="code" id="runtime-code-view" style="margin-top:8px"></pre>
        </details>
      </div>
      <div id="graph-panel" class="hidden" style="border-bottom:1px solid var(--border);padding:12px;background:var(--surface)">
        <div style="overflow-x:auto" id="graph-svg-wrap"></div>
        <details open style="margin-top:10px">
          <summary style="cursor:pointer;font-size:12px;font-weight:600;color:var(--accent)" data-i18n="sfcDetails"></summary>
          <div style="overflow-x:auto;margin-top:8px" id="graph-table-wrap"></div>
        </details>
      </div>
      <div id="db-panel" class="hidden" style="border-bottom:1px solid var(--border);padding:12px;background:var(--surface)">
        <div style="font-size:12px;font-weight:600;color:var(--accent);margin-bottom:8px" data-i18n="dbValuesTitle"></div>
        <div style="overflow-x:auto;max-height:420px;overflow-y:auto" id="db-table-wrap"></div>
      </div>
      <div id="logic-view-panel" class="hidden" style="padding:10px 12px;background:var(--surface);overflow:auto;max-height:680px;display:flex;flex-direction:column;gap:10px"></div>
      <pre class="code" id="code-view"></pre>
    </section>
  </div>

  <div id="view-graph" class="hidden"></div>

  <div id="view-symbols" class="panel hidden">
    <div class="toolbar">
      <input class="search" id="sym-search" type="search" />
      <div style="display:flex;gap:8px">
        <button class="btn" id="btn-dl-csv" type="button" data-i18n="dlCsv"></button>
        <button class="btn primary" id="btn-dl-xml" type="button" data-i18n="dlXml"></button>
      </div>
    </div>
    <div style="overflow-x:auto">
      <table>
        <thead>
          <tr>
            <th data-i18n="colSymbol"></th>
            <th data-i18n="colType"></th>
            <th data-i18n="colAddr"></th>
            <th data-i18n="colComment"></th>
          </tr>
        </thead>
        <tbody id="sym-tbody"></tbody>
      </table>
    </div>
  </div>

  <div id="view-xref" class="panel hidden">
    <div class="toolbar">
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
        <input class="search" id="xref-search" type="search" />
        <select id="xref-access" class="btn">
          <option value="ALL">ALL</option>
          <option value="READ">READ</option>
          <option value="WRITE">WRITE</option>
          <option value="CALL">CALL</option>
        </select>
      </div>
      <span id="xref-dup-badge" class="badge flag hidden"></span>
    </div>
    <div style="overflow-x:auto">
      <table>
        <thead>
          <tr>
            <th data-i18n="colSymbol"></th>
            <th data-i18n="colAddr"></th>
            <th data-i18n="colBlock"></th>
            <th data-i18n="colNet"></th>
            <th data-i18n="colAccess"></th>
            <th data-i18n="colMnem"></th>
          </tr>
        </thead>
        <tbody id="xref-tbody"></tbody>
      </table>
    </div>
  </div>

  <div id="view-lint" class="panel hidden">
    <div class="toolbar">
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center" id="lint-pills">
        <button type="button" class="pill active" data-sev="ALL">ALL</button>
        <button type="button" class="pill" data-sev="ERROR">ERROR</button>
        <button type="button" class="pill" data-sev="WARNING">WARNING</button>
        <button type="button" class="pill" data-sev="INFO">INFO</button>
      </div>
      <span id="lint-summary-badge" class="badge"></span>
    </div>
    <div style="overflow-x:auto">
      <table>
        <thead>
          <tr>
            <th data-i18n="colRule"></th>
            <th data-i18n="colSeverity"></th>
            <th data-i18n="colBlock"></th>
            <th data-i18n="colLoc"></th>
            <th data-i18n="colMessage"></th>
          </tr>
        </thead>
        <tbody id="lint-tbody"></tbody>
      </table>
    </div>
  </div>

  <div id="view-hardware" class="panel hidden">
    <div class="toolbar">
      <input class="search" id="hw-search" type="search" />
      <button class="btn primary hidden" id="btn-dl-hw-csv" type="button" data-i18n="dlHwCsv"></button>
    </div>
    <div class="hw-subhdr" data-i18n="hwSecDevices">DEVICES &amp; MODULES</div>
    <div style="overflow-x:auto">
      <table>
        <thead>
          <tr>
            <th data-i18n="hwColName">Name / Station</th>
            <th data-i18n="hwColModel">Model / MLFB</th>
            <th data-i18n="hwColCategory">Category</th>
            <th class="num" data-i18n="hwColLocation">Rack / Slot / Address</th>
            <th data-i18n="hwColDetails">Firmware / Details</th>
          </tr>
        </thead>
        <tbody id="hw-tbody"></tbody>
      </table>
    </div>
  </div>

  <div id="view-sysmac" class="panel hidden">
    <div class="toolbar">
      <div class="seg-toggle" id="sysmac-subtabs" role="group" aria-label="Sysmac migration files">
        <button type="button" class="seg-btn active" data-sysmac="program">sysmac_program.st</button>
        <button type="button" class="seg-btn" data-sysmac="csv">variables.csv</button>
        <button type="button" class="seg-btn" data-sysmac="checklist">migration_checklist.md</button>
      </div>
      <div style="display:flex;gap:8px;align-items:center">
        <button class="btn" id="btn-sysmac-copy" type="button" data-i18n="copy"></button>
        <button class="btn primary" id="btn-sysmac-dl" type="button" data-i18n="download"></button>
      </div>
    </div>
    <div class="codepane">
      <div class="code-head">
        <div>
          <strong id="sysmac-active-file">sysmac_program.st</strong>
          <span class="badge" style="margin-left:6px">Sysmac Studio</span>
        </div>
      </div>
      <pre class="code" id="sysmac-code-view"></pre>
    </div>
  </div>

  <div id="view-plcopen" class="panel hidden">
    <div class="toolbar">
      <div style="display:flex;gap:8px;align-items:center">
        <strong>plcopen.xml</strong>
        <span class="badge">TC6 XML (tc6_0201)</span>
      </div>
      <div style="display:flex;gap:8px;align-items:center">
        <button class="btn" id="btn-plcopen-copy" type="button" data-i18n="copy"></button>
        <button class="btn primary" id="btn-plcopen-dl" type="button" data-i18n="download"></button>
      </div>
    </div>
    <div class="codepane">
      <pre class="code" id="plcopen-code-view"></pre>
    </div>
  </div>
</main>

<div class="compact-shell" id="compact-shell">
  <aside class="compact-sidebar">
    <div>
      <div class="compact-brand-title">open-awl</div>
      <div class="compact-brand-sub" data-i18n="compactSub">Offline STEP 7 Inspector</div>
    </div>
    <nav class="compact-nav" id="compact-nav">
      <a href="#compact-overview" data-i18n="navOverview">Overview</a>
      <a href="#compact-blocks" data-i18n="tabBlocks">Blocks &amp; Sources</a>
      <a href="#compact-graph" id="compact-nav-graph" class="hidden" data-i18n="tabGraph">S7-GRAPH SFC</a>
      <a href="#compact-db" id="compact-nav-db" class="hidden" data-i18n="navDbData">DB Data</a>
      <a href="#compact-symbols" data-i18n="tabSymbols">Symbol Table</a>
      <a href="#compact-xref" data-i18n="tabXref">Cross-Reference</a>
      <a href="#compact-lint" data-i18n="tabLint">Lint</a>
      <a href="#compact-hardware" data-i18n="tabHardware">Hardware</a>
      <a href="#compact-sysmac" data-i18n="tabSysmac">Sysmac Migration</a>
      <a href="#compact-plcopen" data-i18n="tabPlcopen">PLCopen XML</a>
    </nav>
    <button type="button" class="btn compact-theme-btn" id="compact-theme-toggle" data-i18n="toggleTheme">Toggle Theme</button>
  </aside>
  <div class="compact-main">
    <section id="compact-overview" class="compact-section">
      <div class="compact-overview-head">
        <h1 id="compact-project-title"></h1>
        <span class="badge" data-i18n="subtitle">open-awl ISA-101 Dossier</span>
      </div>
      <div class="kpi-grid" id="compact-kpi-grid"></div>
    </section>
    <section id="compact-blocks" class="compact-section">
      <h2 data-i18n="tabBlocks">Blocks &amp; Sources</h2>
      <div id="compact-blocks-body"></div>
    </section>
    <section id="compact-graph" class="compact-section hidden">
      <h2 data-i18n="tabGraph">S7-GRAPH SFC</h2>
      <div id="compact-graph-body"></div>
    </section>
    <section id="compact-db" class="compact-section hidden">
      <h2 data-i18n="navDbData">DB Data</h2>
      <div id="compact-db-body"></div>
    </section>
    <section id="compact-symbols" class="compact-section">
      <h2 data-i18n="tabSymbols">Symbol Table</h2>
      <div style="overflow-x:auto" id="compact-symbols-body"></div>
    </section>
    <section id="compact-xref" class="compact-section">
      <h2 data-i18n="tabXref">Cross-Reference</h2>
      <div style="overflow-x:auto" id="compact-xref-body"></div>
    </section>
    <section id="compact-lint" class="compact-section">
      <h2 data-i18n="tabLint">Lint</h2>
      <div style="overflow-x:auto" id="compact-lint-body"></div>
    </section>
    <section id="compact-hardware" class="compact-section">
      <h2 data-i18n="tabHardware">Hardware</h2>
      <div style="overflow-x:auto" id="compact-hardware-body"></div>
    </section>
    <section id="compact-sysmac" class="compact-section">
      <h2 data-i18n="tabSysmac">Sysmac Migration</h2>
      <pre class="code" id="compact-sysmac-body"></pre>
    </section>
    <section id="compact-plcopen" class="compact-section">
      <h2 data-i18n="tabPlcopen">PLCopen XML</h2>
      <pre class="code" id="compact-plcopen-body"></pre>
    </section>
  </div>
</div>

<footer data-i18n="footer"></footer>

<script>
const DATA = {payload_json};
const I18N = {{
  en: {{
    subtitle: "open-awl ISA-101 Dossier",
    dark: "Dark",
    light: "Light",
    tabBlocks: "Blocks & Sources",
    tabGraph: "S7-GRAPH SFC",
    tabSymbols: "Symbol Table",
    tabXref: "Cross-Reference",
    tabLint: "Lint",
    tabHardware: "Hardware",
    tabSysmac: "Sysmac Migration",
    hwSecDevices: "DEVICES & MODULES",
    hwColName: "Name / Station",
    hwColModel: "Model / MLFB",
    hwColCategory: "Category",
    hwColLocation: "Rack / Slot / Address",
    hwColDetails: "Firmware / Details",
    hwSearchPlaceholder: "Filter devices, MLFBs, categories...",
    dlHwCsv: "Download hardware.csv",
    hwEmptyNote: "Hardware inventory requires a full project archive (.s7p/.zip); bare .awl/.scl source files do not contain station configuration or SDBs.",
    tabPlcopen: "PLCopen XML",
    compactSub: "Offline STEP 7 Inspector",
    navOverview: "Overview",
    navDbData: "DB Data",
    toggleTheme: "Toggle Theme",
    globalSearchPlaceholder: "Filter blocks, tags, rules...",
    copySvg: "Copy SVG",
    dlSvg: "Download SVG",
    copyPng: "Copy PNG",
    graphSteps: "Steps",
    graphTransitions: "Transitions",
    graphBranches: "Branches",
    blockExplorer: "Block Explorer",
    copy: "Copy",
    copied: "Copied",
    download: "Download",
    dlCsv: "Download symbols.csv",
    dlXml: "Download tags_tia.xml",
    searchPlaceholder: "Filter symbols, addresses, comments...",
    xrefPlaceholder: "Filter tags, blocks, addresses...",
    colSymbol: "Symbol",
    colType: "Data Type",
    colAddr: "Address",
    colComment: "Comment",
    colBlock: "Block",
    colNet: "Network",
    colAccess: "Access",
    colMnem: "Mnemonic",
    colRule: "Rule",
    colSeverity: "Severity",
    colLoc: "Location",
    colMessage: "Message",
    noLint: "No lint findings.",
    dupWrites: "Multi-write tags",
    kpiSymbols: "Symbols",
    kpiBlocks: "Blocks",
    kpiMc7: "MC7",
    kpiGraph: "S7-GRAPH",
    kpiErrors: "Errors",
    kpiWarnings: "Warnings",
    kpiInfo: "Info",
    noBlocks: "No blocks or sources found in this project.",
    sfcDetails: "Steps & Transitions Table (S7-GRAPH)",
    colStep: "Step",
    colCond: "Condition",
    colActs: "Actions",
    runtimeTitle: "Siemens S7-GRAPH Standard Runtime Block",
    runtimeDesc: "This is a standard Siemens S7-GRAPH runtime library block (not user-written PLC code) and is excluded from user-code MC7 coverage metrics.",
    runtimeRawToggle: "Show raw MC7 disassembly",
    runtimeLib: "Siemens Library",
    chainsWord: "chains",
    stlOnly: "STL-only",
    noGraphicalTip: "No graphical LAD/FBD networks in this block (STL-only)",
    viewLad: "LAD",
    viewFbd: "FBD",
    viewSt: "ST",
    viewAwl: "AWL",
    viewStTip: "IEC 61131-3 Structured Text",
    viewAwlTip: "Classic STEP 7 STL/AWL",
    dbValuesTitle: "Decoded Data Block Values (Initial & Actual)",
    colDbAddr: "Address",
    colDbName: "Name",
    colDbType: "Type",
    colDbInit: "Initial",
    colDbActual: "Actual",
    copySt: "Copy ST",
    dlSt: "Download .st",
    bulkDefault: "Default",
    bulkAllLad: "All LAD",
    bulkAllFbd: "All FBD",
    bulkAllSt: "All ST",
    bulkAllAwl: "All AWL",
    bulkDefaultTip: "Restore each block's default view",
    bulkAllLadTip: "Show all graphical networks as LAD (STL-only falls back to AWL)",
    bulkAllFbdTip: "Show all graphical networks as FBD (STL-only falls back to AWL)",
    bulkAllStTip: "Show all blocks as IEC 61131-3 Structured Text",
    bulkAllAwlTip: "Show all blocks as AWL",
    footer: "open-awl is an independent clean-room open-source project and is not affiliated with or endorsed by Siemens AG, OMRON Corporation, or PLCopen. Siemens, SIMATIC, STEP 7, TIA Portal, OMRON, Sysmac Studio, and PLCopen are trademarks of their respective owners."
  }},
  es: {{
    subtitle: "Informe ISA-101 open-awl",
    dark: "Oscuro",
    light: "Claro",
    tabBlocks: "Bloques y Fuentes",
    tabGraph: "Secuencias S7-GRAPH",
    tabSymbols: "Tabla de Símbolos",
    tabXref: "Referencias Cruzadas",
    tabLint: "Diagnóstico",
    tabHardware: "Hardware",
    tabSysmac: "Migración Sysmac",
    hwSecDevices: "DISPOSITIVOS Y MÓDULOS",
    hwColName: "Nombre / Estación",
    hwColModel: "Modelo / MLFB",
    hwColCategory: "Categoría",
    hwColLocation: "Rack / Slot / Dirección",
    hwColDetails: "Firmware / Detalles",
    hwSearchPlaceholder: "Filtrar dispositivos, MLFBs, categorías...",
    dlHwCsv: "Descargar hardware.csv",
    hwEmptyNote: "El inventario de hardware requiere un archivo de proyecto completo (.s7p/.zip); los archivos fuente (.awl/.scl) no contienen configuración de estación ni SDBs.",
    tabPlcopen: "PLCopen XML",
    compactSub: "Inspector STEP 7 Offline",
    navOverview: "Resumen",
    navDbData: "Datos DB",
    toggleTheme: "Cambiar Tema",
    globalSearchPlaceholder: "Filtrar bloques, tags, reglas...",
    copySvg: "Copiar SVG",
    dlSvg: "Descargar SVG",
    copyPng: "Copiar PNG",
    graphSteps: "Pasos",
    graphTransitions: "Transiciones",
    graphBranches: "Bifurcaciones",
    blockExplorer: "Explorador de Bloques",
    copy: "Copiar",
    copied: "Copiado",
    download: "Descargar",
    dlCsv: "Descargar symbols.csv",
    dlXml: "Descargar tags_tia.xml",
    searchPlaceholder: "Filtrar símbolos, direcciones, comentarios...",
    xrefPlaceholder: "Filtrar etiquetas, bloques, direcciones...",
    colSymbol: "Símbolo",
    colType: "Tipo",
    colAddr: "Dirección",
    colComment: "Comentario",
    colBlock: "Bloque",
    colNet: "Red",
    colAccess: "Acceso",
    colMnem: "Instrucción",
    colRule: "Regla",
    colSeverity: "Severidad",
    colLoc: "Ubicación",
    colMessage: "Mensaje",
    noLint: "Sin hallazgos de diagnóstico.",
    dupWrites: "Etiquetas multi-escritura",
    kpiSymbols: "Símbolos",
    kpiBlocks: "Bloques",
    kpiMc7: "MC7",
    kpiGraph: "S7-GRAPH",
    kpiErrors: "Errores",
    kpiWarnings: "Advertencias",
    kpiInfo: "Info",
    noBlocks: "No se encontraron bloques ni fuentes en este proyecto.",
    sfcDetails: "Tabla de Pasos y Transiciones (S7-GRAPH)",
    colStep: "Paso",
    colCond: "Condición",
    colActs: "Acciones",
    runtimeTitle: "Bloque Estándar de Runtime Siemens S7-GRAPH",
    runtimeDesc: "Este es un bloque estándar de la librería de runtime S7-GRAPH de Siemens (no código de usuario) y se excluye de las métricas de cobertura MC7.",
    runtimeRawToggle: "Mostrar desensamblado MC7 sin procesar",
    runtimeLib: "Biblioteca Siemens",
    chainsWord: "cadenas",
    stlOnly: "Solo STL",
    noGraphicalTip: "Este bloque no contiene redes gráficas LAD/FBD (solo STL)",
    viewLad: "LAD",
    viewFbd: "FBD",
    viewSt: "ST",
    viewAwl: "AWL",
    viewStTip: "Texto Estructurado IEC 61131-3",
    viewAwlTip: "STL/AWL de STEP 7 Clásico",
    dbValuesTitle: "Valores Decodificados del Bloque de Datos (Inicial y Actual)",
    colDbAddr: "Dirección",
    colDbName: "Nombre",
    colDbType: "Tipo",
    colDbInit: "Inicial",
    colDbActual: "Actual",
    copySt: "Copiar ST",
    dlSt: "Descargar .st",
    bulkDefault: "Por defecto",
    bulkAllLad: "Todo LAD",
    bulkAllFbd: "Todo FBD",
    bulkAllSt: "Todo ST",
    bulkAllAwl: "Todo AWL",
    bulkDefaultTip: "Restaurar la vista por defecto de cada bloque",
    bulkAllLadTip: "Mostrar todas las redes gráficas en LAD (solo STL vuelve a AWL)",
    bulkAllFbdTip: "Mostrar todas las redes gráficas en FBD (solo STL vuelve a AWL)",
    bulkAllStTip: "Mostrar todos los bloques en Texto Estructurado IEC 61131-3",
    bulkAllAwlTip: "Mostrar todos los bloques en AWL",
    footer: "open-awl es un proyecto independiente de código abierto (clean-room) y no está afiliado ni respaldado por Siemens AG, OMRON Corporation ni PLCopen. Siemens, SIMATIC, STEP 7, TIA Portal, OMRON, Sysmac Studio y PLCopen son marcas comerciales de sus respectivos propietarios."
  }}
}};

let lang = document.documentElement.lang === "es" ? "es" : "en";
try {{
  const savedLang = localStorage.getItem("open-awl-lang");
  if (savedLang === "en" || savedLang === "es") lang = savedLang;
}} catch (_e) {{}}
let activeBlockIdx = 0;
let lastBlockIdx = -1;
let activeLogicView = "awl";
let bulkViewMode = "default";
const blockViewOverrides = {{}};
let activeLintSev = "ALL";
let activeSysmacTab = "program";
let activeTab = DATA.defaultTab || "blocks";

function resolveLogicView(blk, idx) {{
  const hasLogic = !blk.isSystemRuntime && Array.isArray(blk.logicNetworks) && blk.logicNetworks.length > 0;
  if (!hasLogic) return "awl";
  const canGraph = Boolean(blk.hasGraphicalLogic);
  const override = blockViewOverrides[idx];
  const candidate = override || (bulkViewMode !== "default" ? bulkViewMode : (blk.defaultView || "awl"));
  if (!canGraph && (candidate === "lad" || candidate === "fbd")) return "awl";
  return candidate;
}}

function syncBulkToggle() {{
  const wrap = document.getElementById("bulk-view-toggle");
  if (!wrap) return;
  const d = I18N[lang];
  const meta = {{
    default: [d.bulkDefault, d.bulkDefaultTip],
    lad: [d.bulkAllLad, d.bulkAllLadTip],
    fbd: [d.bulkAllFbd, d.bulkAllFbdTip],
    st: [d.bulkAllSt, d.bulkAllStTip],
    awl: [d.bulkAllAwl, d.bulkAllAwlTip],
  }};
  wrap.querySelectorAll(".seg-btn").forEach(btn => {{
    const mode = btn.dataset.bulkView;
    const entry = meta[mode];
    if (entry) {{
      btn.textContent = entry[0];
      btn.title = entry[1];
    }}
    btn.classList.toggle("active", mode === bulkViewMode);
  }});
}}

function getGlobalQuery() {{
  return (document.getElementById("global-search")?.value || "").trim().toLowerCase();
}}

function switchTab(target) {{
  activeTab = target;
  document.querySelectorAll(".tab").forEach(t => t.classList.toggle("active", t.dataset.tab === target));
  document.getElementById("view-blocks").classList.toggle("hidden", target !== "blocks");
  document.getElementById("view-graph").classList.toggle("hidden", target !== "graph");
  document.getElementById("view-symbols").classList.toggle("hidden", target !== "symbols");
  document.getElementById("view-xref").classList.toggle("hidden", target !== "xref");
  document.getElementById("view-lint").classList.toggle("hidden", target !== "lint");
  document.getElementById("view-hardware").classList.toggle("hidden", target !== "hardware");
  document.getElementById("view-sysmac").classList.toggle("hidden", target !== "sysmac");
  document.getElementById("view-plcopen").classList.toggle("hidden", target !== "plcopen");
  const bulkToggle = document.getElementById("bulk-view-toggle");
  if (bulkToggle) bulkToggle.classList.toggle("hidden", target !== "blocks" && target !== "graph");
  applyGlobalSearch();
}}

function applyGlobalSearch() {{
  if (activeTab === "blocks") renderBlocks();
  else if (activeTab === "graph") renderGraphTab();
  else if (activeTab === "symbols") renderSymbols();
  else if (activeTab === "xref") renderXref();
  else if (activeTab === "lint") renderLint();
  else if (activeTab === "hardware") renderHardware();
  else if (activeTab === "sysmac") renderSysmac();
  else if (activeTab === "plcopen") renderPlcopen();
}}

function esc(str) {{
  return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}}

function highlightCode(text) {{
  return text.split(/\\r?\\n/).map(line => {{
    const t = line.trimStart();
    if (/^NETWORK\\b/.test(t)) return '<span class="hl-net">' + esc(line) + '</span>';
    if (t.startsWith("//")) return '<span class="hl-cmt">' + esc(line) + '</span>';
    let out = esc(line);
    out = out.replace(/(&quot;[^&]*&quot;)/g, '<span class="hl-sym">$1</span>');
    out = out.replace(/\\b(ORGANIZATION_BLOCK|END_ORGANIZATION_BLOCK|FUNCTION_BLOCK|END_FUNCTION_BLOCK|FUNCTION|END_FUNCTION|DATA_BLOCK|END_DATA_BLOCK|VAR_INPUT|VAR_OUTPUT|VAR_IN_OUT|VAR_TEMP|VAR|END_VAR|STRUCT|END_STRUCT|BEGIN|TITLE|VERSION|AUTHOR|FAMILY|IF|THEN|ELSE|END_IF|FOR|TO|DO|END_FOR|RETURN|EXIT)\\b/g, '<span class="hl-kw">$1</span>');
    out = out.replace(/(^|\\s)(AN|ON|XN|SD|SE|SS|SF|SP|FR|CU|CD|JU|JC|JCN|CALL|UC|CC|BE|BEU|BEC|NOP|OPN|TAR2|LAR2|LAR1|SAVE|SET|CLR|NOT|TAK|MOD|ITD|DTR|RND|SQRT|NEGR|BLD|A|O|X|S|R|L|T|=)(?=\\s|$)/g, '$1<span class="hl-op">$2</span>');
    return out;
  }}).join("\\n");
}}

function highlightSt(text) {{
  return text.split(/\\r?\\n/).map(line => {{
    const t = line.trimStart();
    if (t.startsWith("(*")) return '<span class="hl-cmt">' + esc(line) + '</span>';
    let out = esc(line);
    out = out.replace(/(\\(\\*.*?\\*\\))/g, '<span class="hl-cmt">$1</span>');
    out = out.replace(/\\b(IF|THEN|ELSE|ELSIF|END_IF|CASE|OF|END_CASE|FOR|TO|DO|END_FOR|WHILE|END_WHILE|REPEAT|UNTIL|END_REPEAT|RETURN|EXIT|TRUE|FALSE)\\b/g, '<span class="hl-kw">$1</span>');
    out = out.replace(/\\b(AND|OR|XOR|NOT|TON|TOF|TP|CTU|CTD|R_TRIG|F_TRIG)\\b/g, '<span class="hl-op">$1</span>');
    out = out.replace(/(:=)/g, '<span class="hl-op">$1</span>');
    return out;
  }}).join("\\n");
}}

function downloadText(filename, content, mime) {{
  const blob = new Blob([content], {{ type: mime }});
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}}

function renderKpis() {{
  const dict = I18N[lang];
  const k = DATA.kpis;
  const ls = (DATA.lint && DATA.lint.summary) || {{ errors: 0, warnings: 0, info: 0 }};
  const pills = [
    '<span class="kpi">' + esc(k.blocks) + ' ' + esc(dict.kpiBlocks) + '</span>',
    '<span class="kpi">' + esc(k.symbols) + ' ' + esc(dict.kpiSymbols) + '</span>',
    '<span class="kpi">' + esc(k.userCoveragePct.toFixed(1)) + '% ' + esc(dict.kpiMc7) + '</span>',
  ];
  if (k.flagged > 0) {{
    pills.push('<span class="kpi">' + esc(k.flagged) + ' ' + esc(dict.kpiGraph) + '</span>');
  }}
  pills.push('<span class="kpi sev-error">! ' + esc(ls.errors || 0) + ' ' + esc(dict.kpiErrors) + '</span>');
  pills.push('<span class="kpi sev-warn">▲ ' + esc(ls.warnings || 0) + ' ' + esc(dict.kpiWarnings) + '</span>');
  pills.push('<span class="kpi sev-info">◆ ' + esc(ls.info || 0) + ' ' + esc(dict.kpiInfo) + '</span>');
  document.getElementById("kpi-bar").innerHTML = pills.join("");
}}

function renderTabCounts() {{
  const d = I18N[lang];
  const graphBlocks = DATA.blocks.filter(b => b.s7Graph && b.s7GraphSvg);
  const xrefCount = (DATA.xref && DATA.xref.entries) ? DATA.xref.entries.length : 0;
  const lintCount = (DATA.lint && DATA.lint.findings) ? DATA.lint.findings.length : 0;
  const counts = {{
    blocks: DATA.blocks.length,
    graph: graphBlocks.length,
    symbols: DATA.symbols.length,
    xref: xrefCount,
    lint: lintCount
  }};
  const keys = {{
    blocks: "tabBlocks",
    graph: "tabGraph",
    symbols: "tabSymbols",
    xref: "tabXref",
    lint: "tabLint",
    sysmac: "tabSysmac",
    plcopen: "tabPlcopen"
  }};
  document.querySelectorAll("nav.tabs .tab").forEach(btn => {{
    const t = btn.dataset.tab;
    const label = d[keys[t]] || btn.textContent;
    if (t === "sysmac" || t === "plcopen") {{
      btn.textContent = label;
    }} else {{
      btn.textContent = label + " (" + (counts[t] ?? 0) + ")";
    }}
  }});
}}

function renderBlocks() {{
  const list = document.getElementById("block-list");
  const gq = getGlobalQuery();
  const visibleBlocks = DATA.blocks.map((b, i) => ({{ b, i }})).filter(({{ b }}) =>
    !gq || (b.label + " " + b.title + " " + b.language + " " + (b.flags || []).join(" ")).toLowerCase().includes(gq)
  );
  if (!DATA.blocks.length) {{
    list.innerHTML = '<li style="padding:10px;color:var(--muted)">' + esc(I18N[lang].noBlocks) + '</li>';
    document.getElementById("code-view").textContent = "";
    return;
  }}
  list.innerHTML = visibleBlocks.map(({{ b, i }}) => {{
    const badgeCls = b.isSystemRuntime ? "badge" : (b.flagged ? "badge flag" : "badge");
    const badgeTxt = b.isSystemRuntime ? "RUNTIME" : (b.flagged ? b.flags.join(",") : b.language);
    return '<li class="block-item' + (i === activeBlockIdx ? ' active' : '') + '" data-idx="' + i + '">' +
      '<span>' + esc(b.label) + '</span><span class="' + badgeCls + '">' + esc(badgeTxt) + '</span></li>';
  }}).join("");
  list.querySelectorAll(".block-item").forEach(el => {{
    el.addEventListener("click", () => {{
      activeBlockIdx = Number(el.dataset.idx);
      renderBlocks();
    }});
  }});
  const active = DATA.blocks[activeBlockIdx];
  document.getElementById("active-block-title").textContent = active.label + " — " + active.title;
  const dMeta = I18N[lang];
  let metaText = "";
  if (active.s7Graph) {{
    const g = active.s7Graph;
    const sCnt = (g.steps || []).length;
    const tCnt = (g.transitions || []).length;
    const cCnt = g.chain_count || (g.chains || []).length;
    metaText = "S7-GRAPH · " + sCnt + "S · " + tCnt + "T · " + cCnt + " " + dMeta.chainsWord;
  }} else if (active.isSystemRuntime) {{
    metaText = "RUNTIME · " + dMeta.runtimeLib;
  }} else if (active.isSource) {{
    metaText = active.language;
  }} else {{
    metaText = active.language + " · " + active.coveragePct.toFixed(1) + "% · " + active.networks + " net";
  }}
  document.getElementById("active-block-meta").textContent = metaText;
  const graphPanel = document.getElementById("graph-panel");
  if (active.s7Graph && active.s7GraphSvg) {{
    graphPanel.classList.remove("hidden");
    document.getElementById("graph-svg-wrap").innerHTML = active.s7GraphSvg;
    const d = I18N[lang];
    const g = active.s7Graph;
    let tbl = '<table><thead><tr><th>' + esc(d.colStep) + '</th><th>' + esc(d.colComment) + '</th><th>' + esc(d.colActs) + '</th></tr></thead><tbody>';
    tbl += (g.steps || []).map(s =>
      '<tr><td><strong>S' + esc(s.index) + ': ' + esc(s.name) + '</strong>' + (s.is_initial ? ' <span class="badge">INIT</span>' : '') +
      '</td><td>' + esc(s.comment || '-') + '</td><td><code>' + esc((s.actions_summary || []).join('; ') || '-') + '</code></td></tr>'
    ).join('');
    tbl += '</tbody></table>';
    tbl += '<table style="margin-top:8px"><thead><tr><th>T#</th><th>From → To</th><th>' + esc(d.colCond) + '</th></tr></thead><tbody>';
    tbl += (g.transitions || []).map(t =>
      '<tr><td><strong>T' + esc(t.index) + ': ' + esc(t.name) + '</strong></td><td>S' + esc(t.pred_step) + ' → S' + esc(t.next_step) +
      (t.is_loop ? ' <span class="badge flag">LOOP</span>' : '') +
      '</td><td><code>' + esc(t.condition_summary || '-') + '</code></td></tr>'
    ).join('');
    tbl += '</tbody></table>';
    document.getElementById("graph-table-wrap").innerHTML = tbl;
  }} else {{
    graphPanel.classList.add("hidden");
    document.getElementById("graph-svg-wrap").innerHTML = "";
    document.getElementById("graph-table-wrap").innerHTML = "";
  }}
  const dbPanel = document.getElementById("db-panel");
  const dbTableWrap = document.getElementById("db-table-wrap");
  if (dbPanel && dbTableWrap) {{
    if (Array.isArray(active.dbFields) && active.dbFields.length > 0) {{
      dbPanel.classList.remove("hidden");
      let dtbl = '<table><thead><tr>' +
        '<th>' + esc(dMeta.colDbAddr) + '</th>' +
        '<th>' + esc(dMeta.colDbName) + '</th>' +
        '<th>' + esc(dMeta.colDbType) + '</th>' +
        '<th>' + esc(dMeta.colDbInit) + '</th>' +
        '<th>' + esc(dMeta.colDbActual) + '</th>' +
        '</tr></thead><tbody>';
      dtbl += active.dbFields.map(f => {{
        const initV = f.initialValue || "";
        const actV = f.actualValue || "";
        const diff = initV !== "" && actV !== "" && initV !== actV;
        const rowStyle = diff ? ' style="background:rgba(245,158,11,0.12)"' : "";
        return '<tr' + rowStyle + '>' +
          '<td><code>' + esc(f.address) + '</code></td>' +
          '<td><code>' + esc(f.name) + '</code></td>' +
          '<td><code>' + esc(f.dataType) + '</code></td>' +
          '<td><code>' + esc(initV || "—") + '</code></td>' +
          '<td><code>' + esc(actV || "—") + '</code></td>' +
          '</tr>';
      }}).join("");
      dtbl += '</tbody></table>';
      dbTableWrap.innerHTML = dtbl;
    }} else {{
      dbPanel.classList.add("hidden");
      dbTableWrap.innerHTML = "";
    }}
  }}
  const runtimePanel = document.getElementById("runtime-panel");
  const codeViewEl = document.getElementById("code-view");
  const toggleEl = document.getElementById("logic-view-toggle");
  const logicPanel = document.getElementById("logic-view-panel");
  const hasLogicNets = !active.isSystemRuntime && Array.isArray(active.logicNetworks) && active.logicNetworks.length > 0;

  if (lastBlockIdx !== activeBlockIdx) {{
    activeLogicView = resolveLogicView(active, activeBlockIdx);
    lastBlockIdx = activeBlockIdx;
  }} else {{
    activeLogicView = resolveLogicView(active, activeBlockIdx);
  }}

  if (hasLogicNets) {{
    toggleEl.classList.remove("hidden");
    const btnLad = document.getElementById("btn-view-lad");
    const btnFbd = document.getElementById("btn-view-fbd");
    const btnSt = document.getElementById("btn-view-st");
    const btnAwl = document.getElementById("btn-view-awl");
    btnLad.textContent = dMeta.viewLad;
    btnFbd.textContent = dMeta.viewFbd;
    btnSt.textContent = dMeta.viewSt;
    btnAwl.textContent = dMeta.viewAwl;
    const canGraph = Boolean(active.hasGraphicalLogic);
    btnLad.disabled = !canGraph;
    btnFbd.disabled = !canGraph;
    btnSt.disabled = false;
    btnLad.title = canGraph ? "IEC 61131-3 Ladder" : dMeta.noGraphicalTip;
    btnFbd.title = canGraph ? "IEC 61131-3 FBD" : dMeta.noGraphicalTip;
    btnSt.title = dMeta.viewStTip;
    btnAwl.title = dMeta.viewAwlTip;
    if (!canGraph && (activeLogicView === "lad" || activeLogicView === "fbd")) activeLogicView = "awl";
    btnLad.classList.toggle("active", activeLogicView === "lad");
    btnFbd.classList.toggle("active", activeLogicView === "fbd");
    btnSt.classList.toggle("active", activeLogicView === "st");
    btnAwl.classList.toggle("active", activeLogicView === "awl");
    toggleEl.querySelectorAll(".seg-btn").forEach(btn => {{
      btn.onclick = () => {{
        if (btn.disabled) return;
        blockViewOverrides[activeBlockIdx] = btn.dataset.view;
        activeLogicView = btn.dataset.view;
        renderBlocks();
      }};
    }});
  }} else {{
    toggleEl.classList.add("hidden");
    activeLogicView = "awl";
  }}

  if (active.isSystemRuntime) {{
    runtimePanel.classList.remove("hidden");
    codeViewEl.classList.add("hidden");
    logicPanel.classList.add("hidden");
    logicPanel.innerHTML = "";
    document.getElementById("runtime-details").open = false;
    document.getElementById("runtime-code-view").innerHTML = highlightCode(active.code);
    codeViewEl.innerHTML = "";
  }} else if (hasLogicNets && activeLogicView === "st") {{
    runtimePanel.classList.add("hidden");
    codeViewEl.classList.add("hidden");
    logicPanel.classList.remove("hidden");
    document.getElementById("runtime-code-view").innerHTML = "";
    const stem = active.stem || active.id;
    logicPanel.innerHTML = active.logicNetworks.map((net, nIdx) => {{
      const nwLabel = "NW " + String(net.index).padStart(2, "0") + (net.title ? " — " + net.title : "");
      const stTxt = net.stCode || "";
      const badge = net.isGraphical ? "" : ('<span class="logic-stl-badge">' + esc(dMeta.stlOnly) + '</span>');
      return '<div class="logic-card">' +
        '<div class="logic-card-head">' +
          '<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><strong>' + esc(nwLabel) + '</strong>' + badge + '</div>' +
          '<div style="display:flex;gap:6px">' +
            '<button type="button" class="btn logic-copy-st" data-nidx="' + nIdx + '">' + esc(dMeta.copySt) + '</button>' +
            '<button type="button" class="btn primary logic-dl-st" data-nidx="' + nIdx + '">' + esc(dMeta.dlSt) + '</button>' +
          '</div>' +
        '</div>' +
        '<pre class="code" style="max-height:320px">' + highlightSt(stTxt) + '</pre>' +
      '</div>';
    }}).join("");
    logicPanel.querySelectorAll(".logic-copy-st").forEach(btn => {{
      btn.addEventListener("click", () => {{
        const net = active.logicNetworks[Number(btn.dataset.nidx)];
        if (!net) return;
        navigator.clipboard?.writeText(net.stCode || "");
        btn.textContent = dMeta.copied;
        setTimeout(() => {{ btn.textContent = dMeta.copySt; }}, 1200);
      }});
    }});
    logicPanel.querySelectorAll(".logic-dl-st").forEach(btn => {{
      btn.addEventListener("click", () => {{
        const net = active.logicNetworks[Number(btn.dataset.nidx)];
        if (!net) return;
        const fname = stem + "_nw" + String(net.index).padStart(2, "0") + ".st";
        downloadText(fname, net.stCode || "", "text/plain;charset=utf-8");
      }});
    }});
  }} else if (hasLogicNets && (activeLogicView === "lad" || activeLogicView === "fbd")) {{
    runtimePanel.classList.add("hidden");
    codeViewEl.classList.add("hidden");
    logicPanel.classList.remove("hidden");
    document.getElementById("runtime-code-view").innerHTML = "";
    const mode = activeLogicView;
    const stem = active.stem || active.id;
    logicPanel.innerHTML = active.logicNetworks.map((net, nIdx) => {{
      const nwLabel = "NW " + String(net.index).padStart(2, "0") + (net.title ? " — " + net.title : "");
      if (net.isGraphical) {{
        const svgStr = mode === "fbd" ? (net.fbdSvg || "") : (net.ladSvg || "");
        return '<div class="logic-card">' +
          '<div class="logic-card-head">' +
            '<strong>' + esc(nwLabel) + '</strong>' +
            '<div style="display:flex;gap:6px">' +
              '<button type="button" class="btn logic-copy-png" data-nidx="' + nIdx + '">' + esc(dMeta.copyPng) + '</button>' +
            '</div>' +
          '</div>' +
          '<div class="logic-svg-wrap">' + cropSvgHdr(svgStr) + '</div>' +
        '</div>';
      }}
      const reason = net.unsupportedReason ? (" · " + net.unsupportedReason) : "";
      return '<div class="logic-card">' +
        '<div class="logic-card-head">' +
          '<strong>' + esc(nwLabel) + '</strong>' +
          '<span class="logic-stl-badge">' + esc(dMeta.stlOnly + reason) + '</span>' +
        '</div>' +
        '<pre class="code" style="max-height:280px">' + highlightCode(net.rawAwl || "") + '</pre>' +
      '</div>';
    }}).join("");
    logicPanel.querySelectorAll(".logic-copy-png").forEach(btn => {{
      btn.addEventListener("click", () => {{
        const net = active.logicNetworks[Number(btn.dataset.nidx)];
        if (!net) return;
        const svgStr = mode === "fbd" ? (net.fbdSvg || "") : (net.ladSvg || "");
        const fname = stem + "_nw" + String(net.index).padStart(2, "0") + "_" + mode + ".png";
        copySvgAsPng(svgStr, btn, fname, dMeta.copyPng, dMeta.copied);
      }});
    }});
  }} else {{
    runtimePanel.classList.add("hidden");
    logicPanel.classList.add("hidden");
    logicPanel.innerHTML = "";
    codeViewEl.classList.remove("hidden");
    document.getElementById("runtime-code-view").innerHTML = "";
    codeViewEl.innerHTML = highlightCode(active.code);
  }}
}}

function cropSvgHdr(svgStr) {{
  let s = String(svgStr || "");
  let origVb = "";
  let origH = "";
  let croppedH = "";
  const vbMatch = s.match(/viewBox="(0 0 (\\d+(?:\\.\\d+)?) (\\d+(?:\\.\\d+)?))"/);
  if (vbMatch) {{
    origVb = vbMatch[1];
    const w = vbMatch[2];
    const h = Number(vbMatch[3]);
    origH = String(h);
    if (h > 60) {{
      croppedH = String(Math.max(40, h - 44));
      s = s.replace(
        'viewBox="' + origVb + '"',
        'viewBox="0 44 ' + w + ' ' + croppedH + '" data-orig-viewbox="' + origVb + '" data-orig-height="' + origH + '"'
      );
      s = s.replace(
        /(<svg[^>]*\\sheight=")(\\d+(?:\\.\\d+)?)(")/i,
        '$1' + croppedH + '$3'
      );
    }}
  }}
  return s;
}}

function copySvgAsPng(svgStr, btn, filename, idleLabel, copiedLabel) {{
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  const bgFill = isDark ? "#2D3540" : "#FFFFFF";
  const rootStyle = getComputedStyle(document.documentElement);
  const resolved = String(svgStr || "").replace(/var\\((--svg-[a-z-]+)\\s*,\\s*([^)]+)\\)/g, (_, name, fb) => {{
    const val = rootStyle.getPropertyValue(name).trim();
    return val || fb.trim();
  }});
  const parser = new DOMParser();
  const doc = parser.parseFromString(resolved, "image/svg+xml");
  const svgEl = doc.documentElement;
  if (!svgEl || svgEl.tagName.toLowerCase() !== "svg") return;
  const origVbAttr = svgEl.getAttribute("data-orig-viewbox");
  if (origVbAttr) svgEl.setAttribute("viewBox", origVbAttr);
  const origHAttr = svgEl.getAttribute("data-orig-height");
  if (origHAttr) svgEl.setAttribute("height", origHAttr);
  const vb = (svgEl.getAttribute("viewBox") || "").split(/\\s+/).map(Number);
  const w = Number(svgEl.getAttribute("width")) || (vb.length === 4 ? vb[2] : 960);
  const h = Number(origHAttr || svgEl.getAttribute("height")) || (vb.length === 4 ? vb[3] : 200);
  svgEl.setAttribute("width", String(w));
  svgEl.setAttribute("height", String(h));
  svgEl.querySelectorAll(".svg-hdr").forEach(g => g.removeAttribute("style"));
  const serialized = new XMLSerializer().serializeToString(svgEl);
  const blob = new Blob([serialized], {{ type: "image/svg+xml;charset=utf-8" }});
  const url = URL.createObjectURL(blob);
  const img = new Image();
  img.onload = () => {{
    const scale = 2;
    const canvas = document.createElement("canvas");
    canvas.width = Math.ceil(w * scale);
    canvas.height = Math.ceil(h * scale);
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = bgFill;
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.scale(scale, scale);
    ctx.drawImage(img, 0, 0, w, h);
    URL.revokeObjectURL(url);
    canvas.toBlob(async (pngBlob) => {{
      if (!pngBlob) return;
      try {{
        if (navigator.clipboard && window.ClipboardItem) {{
          await navigator.clipboard.write([new ClipboardItem({{ "image/png": pngBlob }})]);
          btn.textContent = copiedLabel;
          setTimeout(() => {{ btn.textContent = idleLabel; }}, 1200);
          return;
        }}
      }} catch (e) {{}}
      const a = document.createElement("a");
      a.href = URL.createObjectURL(pngBlob);
      a.download = filename || "diagram.png";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    }}, "image/png");
  }};
  img.onerror = () => URL.revokeObjectURL(url);
  img.src = url;
}}

function renderGraphTab() {{
  const container = document.getElementById("view-graph");
  const tabBtn = document.getElementById("tab-btn-graph");
  const graphBlocks = DATA.blocks.filter(b => b.s7Graph && b.s7GraphSvg);
  if (!graphBlocks.length) {{
    tabBtn.classList.add("hidden");
    container.innerHTML = "";
    return;
  }}
  tabBtn.classList.remove("hidden");
  const d = I18N[lang];
  tabBtn.textContent = d.tabGraph + " (" + graphBlocks.length + ")";
  const gq = getGlobalQuery();
  const filtered = graphBlocks.filter(b => {{
    if (!gq) return true;
    const g = b.s7Graph;
    const hay = [
      b.label, b.title,
      ...(g.steps || []).map(s => "S" + s.index + " " + s.name + " " + (s.comment || "") + " " + (s.actions_summary || []).join(" ")),
      ...(g.transitions || []).map(t => "T" + t.index + " " + t.name + " " + (t.condition_summary || ""))
    ].join(" ").toLowerCase();
    return hay.includes(gq);
  }});
  container.innerHTML = filtered.map((b, idx) => {{
    const g = b.s7Graph;
    const chainsCount = (g.chains || []).length;
    const branchesCount = (g.transitions || []).filter(t => t.is_alt_branch).length;
    let tbl = '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px;margin-top:8px">';
    tbl += '<table><thead><tr><th>' + esc(d.colStep) + '</th><th>' + esc(d.colComment) + '</th><th>' + esc(d.colActs) + '</th></tr></thead><tbody>';
    tbl += (g.steps || []).map(s =>
      '<tr><td><strong>S' + esc(s.index) + ': ' + esc(s.name) + '</strong>' + (s.is_initial ? ' <span class="badge">INIT</span>' : '') +
      '</td><td>' + esc(s.comment || '-') + '</td><td><code>' + esc((s.actions_summary || []).join('; ') || '-') + '</code></td></tr>'
    ).join('');
    tbl += '</tbody></table>';
    tbl += '<table><thead><tr><th>T#</th><th>From → To</th><th>' + esc(d.colCond) + '</th></tr></thead><tbody>';
    tbl += (g.transitions || []).map(t =>
      '<tr><td><strong>T' + esc(t.index) + ': ' + esc(t.name) + '</strong></td><td>S' + esc(t.pred_step) + ' → S' + esc(t.next_step) +
      (t.is_loop ? ' <span class="badge flag">LOOP</span>' : '') +
      '</td><td><code>' + esc(t.condition_summary || '-') + '</code></td></tr>'
    ).join('');
    tbl += '</tbody></table></div>';
    return '<div class="graph-card" data-gidx="' + idx + '">' +
      '<div class="graph-card-head">' +
        '<div><strong>' + esc(b.label) + ' — ' + esc(b.title) + '</strong> ' +
        '<span class="badge">' + (g.steps || []).length + ' ' + esc(d.graphSteps) + ' · ' +
        (g.transitions || []).length + ' ' + esc(d.graphTransitions) + ' · ' +
        (chainsCount + branchesCount) + ' ' + esc(d.graphBranches) + '</span></div>' +
        '<div style="display:flex;gap:6px">' +
          '<button type="button" class="btn graph-copy-png" data-bid="' + esc(b.id) + '">' + esc(d.copyPng) + '</button>' +
        '</div>' +
      '</div>' +
      '<div class="graph-svg-wrap">' + b.s7GraphSvg + '</div>' +
      '<details open style="margin-top:10px">' +
        '<summary style="cursor:pointer;font-size:12px;font-weight:600;color:var(--accent)">' + esc(d.sfcDetails) + '</summary>' +
        tbl +
      '</details>' +
    '</div>';
  }}).join("");
  container.querySelectorAll(".graph-copy-png").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const blk = DATA.blocks.find(x => x.id === btn.dataset.bid);
      if (!blk) return;
      copySvgAsPng(blk.s7GraphSvg, btn, (blk.stem || blk.id) + ".png", d.copyPng, d.copied);
    }});
  }});
}}

function renderSymbols() {{
  const q = document.getElementById("sym-search").value.trim().toLowerCase();
  const gq = getGlobalQuery();
  const rows = DATA.symbols.filter(s => {{
    const hay = (s.symbol + " " + s.dataType + " " + s.address + " " + s.comment).toLowerCase();
    return (!q || hay.includes(q)) && (!gq || hay.includes(gq));
  }});
  document.getElementById("sym-tbody").innerHTML = rows.map(s =>
    '<tr><td class="mono"><strong>' + esc(s.symbol) + '</strong></td><td>' + esc(s.dataType) +
    '</td><td class="mono"><code>' + esc(s.address) + '</code></td><td>' + esc(s.comment) + '</td></tr>'
  ).join("");
}}

function renderXref() {{
  const q = document.getElementById("xref-search").value.trim().toLowerCase();
  const gq = getGlobalQuery();
  const accFilter = document.getElementById("xref-access").value;
  const xref = DATA.xref || {{ entries: [], duplicate_write_tags: [] }};
  const dupSet = new Set(xref.duplicate_write_tags || []);
  const dupBadge = document.getElementById("xref-dup-badge");
  if (dupSet.size > 0) {{
    dupBadge.classList.remove("hidden");
    dupBadge.textContent = I18N[lang].dupWrites + ": " + dupSet.size;
  }} else {{
    dupBadge.classList.add("hidden");
  }}
  const rows = (xref.entries || []).filter(e => {{
    if (accFilter !== "ALL" && e.access !== accFilter) return false;
    const hay = (e.tag + " " + e.address + " " + e.block + " " + e.mnemonic).toLowerCase();
    return (!q || hay.includes(q)) && (!gq || hay.includes(gq));
  }});
  const tbody = document.getElementById("xref-tbody");
  tbody.innerHTML = rows.slice(0, 600).map(e => {{
    const isDup = dupSet.has(e.tag) && e.access === "WRITE" && !e.flagged;
    const accCls = isDup ? "badge flag" : "badge";
    return '<tr><td class="mono"><strong>' + esc(e.tag) + '</strong></td><td class="mono"><code>' + esc(e.address) +
      '</code></td><td><button type="button" class="btn xref-jump" data-block-id="' + esc(e.blockId) + '">' +
      esc(e.block) + '</button></td><td class="mono">' + esc(e.network) + ' · ' + esc(e.location) +
      '</td><td><span class="' + accCls + '">' + esc(e.access) + (isDup ? ' ⚠' : '') +
      '</span></td><td class="mono"><code>' + esc(e.mnemonic) + '</code></td></tr>';
  }}).join("");
  tbody.querySelectorAll(".xref-jump").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const targetId = btn.dataset.blockId;
      const idx = DATA.blocks.findIndex(b => b.id === targetId);
      if (idx >= 0) {{
        activeBlockIdx = idx;
        switchTab("blocks");
      }}
    }});
  }});
}}

function renderLint() {{
  const lintData = DATA.lint || {{ summary: {{ total: 0, errors: 0, warnings: 0, info: 0 }}, findings: [] }};
  const s = lintData.summary || {{ total: 0, errors: 0, warnings: 0, info: 0 }};
  document.getElementById("lint-summary-badge").textContent =
    s.errors + "E / " + s.warnings + "W / " + s.info + "I";
  const gq = getGlobalQuery();
  const rows = (lintData.findings || []).filter(f => {{
    if (activeLintSev !== "ALL" && f.severity !== activeLintSev) return false;
    if (!gq) return true;
    return (f.rule_id + " " + f.severity + " " + f.block + " " + f.message).toLowerCase().includes(gq);
  }});
  const tbody = document.getElementById("lint-tbody");
  if (!rows.length) {{
    tbody.innerHTML = '<tr><td colspan="5" style="color:var(--muted)">' + esc(I18N[lang].noLint) + '</td></tr>';
    return;
  }}
  tbody.innerHTML = rows.slice(0, 600).map(f => {{
    const sevCls = f.severity === "ERROR" ? "badge err" : (f.severity === "WARNING" ? "badge flag" : "badge");
    return '<tr><td class="mono"><code>' + esc(f.rule_id) + '</code></td><td><span class="' + sevCls + '">' + esc(f.severity) +
      '</span></td><td><button type="button" class="btn lint-jump" data-block-id="' + esc(f.block_id || "") + '">' +
      esc(f.block) + '</button></td><td class="mono">' + esc(f.network) + ' · L' + esc(f.line) +
      '</td><td>' + esc(f.message) + '</td></tr>';
  }}).join("");
  tbody.querySelectorAll(".lint-jump").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const targetId = btn.dataset.blockId;
      const idx = DATA.blocks.findIndex(b => b.id === targetId);
      if (idx >= 0) {{
        activeBlockIdx = idx;
        switchTab("blocks");
      }}
    }});
  }});
}}

function getSysmacArtifact() {{
  if (activeSysmacTab === "csv") {{
    return {{ filename: "variables.csv", text: DATA.sysmacVariablesCsv || "", mime: "text/csv;charset=utf-8", isSt: false }};
  }}
  if (activeSysmacTab === "checklist") {{
    return {{ filename: "migration_checklist.md", text: DATA.sysmacChecklistMd || "", mime: "text/markdown;charset=utf-8", isSt: false }};
  }}
  return {{ filename: "sysmac_program.st", text: DATA.sysmacProgramSt || "", mime: "text/plain;charset=utf-8", isSt: true }};
}}

function renderSysmac() {{
  const art = getSysmacArtifact();
  document.getElementById("sysmac-active-file").textContent = art.filename;
  document.querySelectorAll("#sysmac-subtabs .seg-btn").forEach(btn => {{
    btn.classList.toggle("active", btn.dataset.sysmac === activeSysmacTab);
  }});
  const pre = document.getElementById("sysmac-code-view");
  pre.innerHTML = art.isSt ? highlightSt(art.text) : esc(art.text);
}}

function renderPlcopen() {{
  const pre = document.getElementById("plcopen-code-view");
  pre.textContent = DATA.plcopenXml || "";
}}

function csvCell(v) {{
  const s = String(v ?? "");
  return (s.includes(",") || s.includes('"') || s.includes("\\n")) ? '"' + s.replace(/"/g, '""') + '"' : s;
}}

function renderHardware() {{
  const d = I18N[lang];
  const hw = DATA.hardware || [];
  const dlBtn = document.getElementById("btn-dl-hw-csv");
  if (dlBtn) dlBtn.classList.toggle("hidden", !hw.length);
  const q = (document.getElementById("hw-search")?.value || "").trim().toLowerCase();
  const gq = getGlobalQuery();
  const tbody = document.getElementById("hw-tbody");
  if (!tbody) return;
  if (!hw.length) {{
    tbody.innerHTML = '<tr><td colspan="5" style="color:var(--ink-secondary)">' + esc(d.hwEmptyNote) + '</td></tr>';
    return;
  }}
  const rows = hw.filter(item => {{
    const hay = (item.name + " " + item.model + " " + item.category + " " + item.location + " " + item.details).toLowerCase();
    return (!q || hay.includes(q)) && (!gq || hay.includes(gq));
  }});
  if (!rows.length) {{
    tbody.innerHTML = '<tr><td colspan="5" style="color:var(--ink-secondary)">—</td></tr>';
    return;
  }}
  tbody.innerHTML = rows.map(item =>
    '<tr><td class="mono"><strong>' + esc(item.name) + '</strong></td>' +
    '<td class="mono">' + esc(item.model) + '</td>' +
    '<td><span class="badge">' + esc(item.category) + '</span></td>' +
    '<td class="mono num">' + esc(item.location || "-") + '</td>' +
    '<td>' + esc(item.details || "-") + '</td></tr>'
  ).join("");
}}

function renderCompact() {{
  if (document.documentElement.getAttribute("data-layout") !== "compact") return;
  const d = I18N[lang];
  const titleEl = document.getElementById("compact-project-title");
  if (titleEl) titleEl.textContent = DATA.projectName;

  const k = DATA.kpis || {{}};
  const ls = (DATA.lint && DATA.lint.summary) ? DATA.lint.summary : {{ errors: 0, warnings: 0, info: 0 }};
  const kpiCards = [
    ["Project", DATA.projectName],
    ["Blocks", String(k.blocks || 0)],
    ["Symbols", String(k.symbols || 0)],
    ["MC7 Coverage", String(k.userCoveragePct ?? k.totalCoveragePct ?? 0) + "%"],
    ["Errors", String(ls.errors || 0)],
    ["Warnings", String(ls.warnings || 0)],
  ];
  document.getElementById("compact-kpi-grid").innerHTML = kpiCards.map(([lbl, val]) =>
    '<div class="kpi-card"><div class="kpi-card-label">' + esc(lbl) +
    '</div><div class="kpi-card-value">' + esc(val) + '</div></div>'
  ).join("");

  const blocksHtml = (DATA.blocks || []).map(b => {{
    let body = "";
    const nets = b.logicNetworks || [];
    if (b.hasGraphicalLogic && nets.length) {{
      body = nets.map(net => {{
        const nwLabel = "NW " + String(net.index).padStart(2, "0") + (net.title ? " — " + net.title : "");
        if (net.isGraphical) {{
          const svgStr = (b.defaultView === "fbd" ? (net.fbdSvg || net.ladSvg) : (net.ladSvg || net.fbdSvg)) || "";
          return '<div class="logic-card"><div class="logic-card-head"><strong>' + esc(nwLabel) +
            '</strong></div><div class="logic-svg-wrap">' + svgStr + '</div></div>';
        }}
        return '<div class="logic-card"><div class="logic-card-head"><strong>' + esc(nwLabel) +
          '</strong><span class="logic-stl-badge">STL</span></div><pre class="code" style="max-height:240px">' +
          highlightCode(net.rawAwl || "") + '</pre></div>';
      }}).join("");
    }} else if (b.s7GraphSvg) {{
      body = '<div class="graph-svg-wrap">' + b.s7GraphSvg + '</div>';
    }} else {{
      body = '<pre class="code" style="max-height:320px">' + highlightCode(b.code || "") + '</pre>';
    }}
    return '<article class="compact-block-card"><div class="compact-block-head">' +
      '<div><strong>' + esc(b.label) + '</strong> <span class="badge">' + esc(b.language || b.blockType) + '</span> ' +
      '<span style="font-size:12px;color:var(--muted)">' + esc(b.title || "") + '</span></div>' +
      '</div>' + body + '</article>';
  }}).join("");
  document.getElementById("compact-blocks-body").innerHTML = blocksHtml || '<p style="color:var(--muted)">No blocks found.</p>';

  const graphBlocks = (DATA.blocks || []).filter(b => b.s7Graph && b.s7GraphSvg);
  document.getElementById("compact-nav-graph").classList.toggle("hidden", !graphBlocks.length);
  document.getElementById("compact-graph").classList.toggle("hidden", !graphBlocks.length);
  document.getElementById("compact-graph-body").innerHTML = graphBlocks.map(b =>
    '<div class="graph-card"><div class="graph-card-head"><strong>' + esc(b.label) + ' — ' + esc(b.title || "") +
    '</strong></div><div class="graph-svg-wrap">' + b.s7GraphSvg + '</div></div>'
  ).join("");

  const dbBlocks = (DATA.blocks || []).filter(b => b.blockType === "DB" && (b.dbFields || []).length);
  document.getElementById("compact-nav-db").classList.toggle("hidden", !dbBlocks.length);
  document.getElementById("compact-db").classList.toggle("hidden", !dbBlocks.length);
  document.getElementById("compact-db-body").innerHTML = dbBlocks.map(b =>
    '<div class="compact-block-card"><div class="compact-block-head"><strong>' + esc(b.label) +
    '</strong></div><table><thead><tr><th>' + esc(d.dbAddress || "Address") + '</th><th>' + esc(d.dbName || "Name") +
    '</th><th>' + esc(d.dbType || "Type") + '</th><th>' + esc(d.dbInitial || "Initial") +
    '</th><th>' + esc(d.dbActual || "Actual") + '</th></tr></thead><tbody>' +
    (b.dbFields || []).map(f =>
      '<tr><td><code>' + esc(f.address) + '</code></td><td>' + esc(f.name) + '</td><td>' + esc(f.dataType) +
      '</td><td><code>' + esc(f.initialValue) + '</code></td><td><code>' + esc(f.actualValue) + '</code></td></tr>'
    ).join("") + '</tbody></table></div>'
  ).join("");

  document.getElementById("compact-symbols-body").innerHTML =
    '<table><thead><tr><th>' + esc(d.colSymbol) + '</th><th>' + esc(d.colType) +
    '</th><th>' + esc(d.colAddr) + '</th><th>' + esc(d.colComment) + '</th></tr></thead><tbody>' +
    (DATA.symbols || []).map(s =>
      '<tr><td><strong>' + esc(s.symbol) + '</strong></td><td>' + esc(s.dataType) +
      '</td><td><code>' + esc(s.address) + '</code></td><td>' + esc(s.comment) + '</td></tr>'
    ).join("") + '</tbody></table>';

  const xrefEntries = ((DATA.xref && DATA.xref.entries) || []).slice(0, 600);
  document.getElementById("compact-xref-body").innerHTML =
    '<table><thead><tr><th>' + esc(d.colSymbol) + '</th><th>' + esc(d.colAddr) +
    '</th><th>' + esc(d.colBlock) + '</th><th>' + esc(d.colNet) +
    '</th><th>' + esc(d.colAccess) + '</th><th>' + esc(d.colMnem) + '</th></tr></thead><tbody>' +
    xrefEntries.map(e =>
      '<tr><td><strong>' + esc(e.tag) + '</strong></td><td><code>' + esc(e.address) +
      '</code></td><td>' + esc(e.block) + '</td><td>' + esc(e.network) + '</td><td><span class="badge">' +
      esc(e.access) + '</span></td><td><code>' + esc(e.mnemonic) + '</code></td></tr>'
    ).join("") + '</tbody></table>';

  const lintFindings = ((DATA.lint && DATA.lint.findings) || []).slice(0, 600);
  document.getElementById("compact-lint-body").innerHTML = lintFindings.length
    ? ('<table><thead><tr><th>' + esc(d.colRule) + '</th><th>' + esc(d.colSeverity) +
      '</th><th>' + esc(d.colBlock) + '</th><th>' + esc(d.colLoc) +
      '</th><th>' + esc(d.colMessage) + '</th></tr></thead><tbody>' +
      lintFindings.map(f =>
        '<tr><td><code>' + esc(f.rule_id) + '</code></td><td><span class="badge">' + esc(f.severity) +
        '</span></td><td>' + esc(f.block) + '</td><td>' + esc(f.network) + ' · L' + esc(f.line) +
        '</td><td>' + esc(f.message) + '</td></tr>'
      ).join("") + '</tbody></table>')
    : ('<p style="color:var(--muted)">' + esc(d.noLint) + '</p>');

  const hwItems = DATA.hardware || [];
  const chBody = document.getElementById("compact-hardware-body");
  if (chBody) {{
    if (!hwItems.length) {{
      chBody.innerHTML = '<p style="color:var(--ink-secondary)">' + esc(d.hwEmptyNote) + '</p>';
    }} else {{
      chBody.innerHTML =
        '<div class="hw-subhdr">' + esc(d.hwSecDevices) + '</div>' +
        '<table><thead><tr><th>' + esc(d.hwColName) + '</th><th>' + esc(d.hwColModel) +
        '</th><th>' + esc(d.hwColCategory) + '</th><th class="num">' + esc(d.hwColLocation) +
        '</th><th>' + esc(d.hwColDetails) + '</th></tr></thead><tbody>' +
        hwItems.map(item =>
          '<tr><td class="mono"><strong>' + esc(item.name) + '</strong></td>' +
          '<td class="mono">' + esc(item.model) + '</td>' +
          '<td><span class="badge">' + esc(item.category) + '</span></td>' +
          '<td class="mono num">' + esc(item.location || "-") + '</td>' +
          '<td>' + esc(item.details || "-") + '</td></tr>'
        ).join("") + '</tbody></table>';
    }}
  }}

  document.getElementById("compact-sysmac-body").innerHTML = highlightSt(DATA.sysmacProgramSt || "");
  document.getElementById("compact-plcopen-body").textContent = DATA.plcopenXml || "";
}}

function applyLanguage() {{
  document.documentElement.lang = lang;
  const dict = I18N[lang];
  document.querySelectorAll("[data-i18n]").forEach(el => {{
    const key = el.getAttribute("data-i18n");
    if (dict[key]) el.textContent = dict[key];
  }});
  document.getElementById("global-search").placeholder = dict.globalSearchPlaceholder;
  document.getElementById("sym-search").placeholder = dict.searchPlaceholder;
  document.getElementById("xref-search").placeholder = dict.xrefPlaceholder;
  const hwSearchEl = document.getElementById("hw-search");
  if (hwSearchEl) hwSearchEl.placeholder = dict.hwSearchPlaceholder;
  const hwTabBtn = document.querySelector('.tab[data-tab="hardware"]');
  if (hwTabBtn) {{
    const hwCnt = (DATA.hardware || []).length;
    hwTabBtn.textContent = hwCnt > 0 ? dict.tabHardware + " (" + hwCnt + ")" : dict.tabHardware;
  }}
  const bl = document.getElementById("btn-lang");
  if (bl) bl.textContent = lang === "es" ? "ES / EN" : "EN / ES";
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  document.getElementById("btn-theme").textContent = isDark ? dict.light : dict.dark;
  renderKpis();
  renderTabCounts();
  syncBulkToggle();
  renderBlocks();
  renderGraphTab();
  renderSymbols();
  renderXref();
  renderLint();
  renderHardware();
  renderSysmac();
  renderPlcopen();
  renderCompact();
}}

document.getElementById("project-title").textContent = DATA.projectName;
document.getElementById("btn-lang").addEventListener("click", () => {{
  lang = lang === "en" ? "es" : "en";
  try {{ localStorage.setItem("open-awl-lang", lang); }} catch (_e) {{}}
  applyLanguage();
}});
document.getElementById("btn-theme").addEventListener("click", () => {{
  const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", next);
  try {{ localStorage.setItem("open-awl-theme", next); }} catch (_e) {{}}
  applyLanguage();
}});
document.querySelectorAll(".tab").forEach(tab => {{
  tab.addEventListener("click", () => {{
    switchTab(tab.dataset.tab);
  }});
}});
document.querySelectorAll("#bulk-view-toggle .seg-btn").forEach(btn => {{
  btn.addEventListener("click", () => {{
    bulkViewMode = btn.dataset.bulkView || "default";
    for (const k of Object.keys(blockViewOverrides)) delete blockViewOverrides[k];
    syncBulkToggle();
    renderBlocks();
  }});
}});
document.getElementById("global-search").addEventListener("input", applyGlobalSearch);
document.querySelectorAll("#lint-pills .pill").forEach(pill => {{
  pill.addEventListener("click", () => {{
    activeLintSev = pill.dataset.sev || "ALL";
    document.querySelectorAll("#lint-pills .pill").forEach(p => p.classList.toggle("active", p === pill));
    renderLint();
  }});
}});
document.getElementById("sym-search").addEventListener("input", renderSymbols);
document.getElementById("xref-search").addEventListener("input", renderXref);
const hwSearchInput = document.getElementById("hw-search");
if (hwSearchInput) hwSearchInput.addEventListener("input", renderHardware);
const dlHwBtn = document.getElementById("btn-dl-hw-csv");
if (dlHwBtn) {{
  dlHwBtn.addEventListener("click", () => {{
    const hw = DATA.hardware || [];
    const lines = ["name,model,category,location,details"];
    hw.forEach(item => {{
      lines.push([item.name, item.model, item.category, item.location || "-", item.details || ""].map(csvCell).join(","));
    }});
    downloadText("hardware.csv", lines.join("\\n") + "\\n", "text/csv;charset=utf-8");
  }});
}}
document.getElementById("xref-access").addEventListener("change", renderXref);
document.getElementById("btn-copy").addEventListener("click", () => {{
  const active = DATA.blocks[activeBlockIdx];
  if (!active) return;
  const text = (activeLogicView === "st" && active.stCode) ? active.stCode : active.code;
  navigator.clipboard?.writeText(text);
  const btn = document.getElementById("btn-copy");
  btn.textContent = I18N[lang].copied;
  setTimeout(() => {{ btn.textContent = I18N[lang].copy; }}, 1200);
}});
document.getElementById("btn-dl-block").addEventListener("click", () => {{
  const active = DATA.blocks[activeBlockIdx];
  if (!active) return;
  if (activeLogicView === "st" && active.stCode) {{
    downloadText((active.stem || active.id) + ".st", active.stCode, "text/plain;charset=utf-8");
  }} else {{
    downloadText(active.filename, active.code, "text/plain;charset=utf-8");
  }}
}});
document.getElementById("btn-dl-csv").addEventListener("click", () => {{
  downloadText("symbols.csv", DATA.csvText, "text/csv;charset=utf-8");
}});
document.getElementById("btn-dl-xml").addEventListener("click", () => {{
  downloadText("tags_tia.xml", DATA.tiaXmlText, "application/xml;charset=utf-8");
}});
document.querySelectorAll("#sysmac-subtabs .seg-btn").forEach(btn => {{
  btn.addEventListener("click", () => {{
    activeSysmacTab = btn.dataset.sysmac || "program";
    renderSysmac();
  }});
}});
document.getElementById("btn-sysmac-copy").addEventListener("click", () => {{
  const art = getSysmacArtifact();
  navigator.clipboard?.writeText(art.text);
  const btn = document.getElementById("btn-sysmac-copy");
  btn.textContent = I18N[lang].copied;
  setTimeout(() => {{ btn.textContent = I18N[lang].copy; }}, 1200);
}});
document.getElementById("btn-sysmac-dl").addEventListener("click", () => {{
  const art = getSysmacArtifact();
  downloadText(art.filename, art.text, art.mime);
}});
document.getElementById("btn-plcopen-copy").addEventListener("click", () => {{
  navigator.clipboard?.writeText(DATA.plcopenXml || "");
  const btn = document.getElementById("btn-plcopen-copy");
  btn.textContent = I18N[lang].copied;
  setTimeout(() => {{ btn.textContent = I18N[lang].copy; }}, 1200);
}});
document.getElementById("btn-plcopen-dl").addEventListener("click", () => {{
  downloadText("plcopen.xml", DATA.plcopenXml || "", "application/xml;charset=utf-8");
}});

const compactThemeBtn = document.getElementById("compact-theme-toggle");
if (compactThemeBtn) {{
  compactThemeBtn.addEventListener("click", () => {{
    const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    try {{ localStorage.setItem("open-awl-theme", next); }} catch (_e) {{}}
    applyLanguage();
  }});
}}
document.querySelectorAll('.compact-nav a[href^="#"]').forEach(link => {{
  link.addEventListener("click", e => {{
    const id = link.getAttribute("href").slice(1);
    const target = document.getElementById(id);
    if (!target) return;
    e.preventDefault();
    target.scrollIntoView({{ behavior: "smooth", block: "start" }});
  }});
}});

// Embedded iframe theme/language/layout sync protocol
window.addEventListener("message", ev => {{
  const msg = ev.data;
  if (!msg || typeof msg !== "object") return;
  if (msg.theme === "dark" || msg.theme === "light") {{
    document.documentElement.setAttribute("data-theme", msg.theme);
  }}
  if (msg.lang === "en" || msg.lang === "es") {{
    lang = msg.lang;
  }}
  if (msg.layout === "compact" || msg.layout === "classic") {{
    document.documentElement.setAttribute("data-layout", msg.layout);
  }}
  applyLanguage();
}});
if (window.self !== window.top) {{
  window.parent.postMessage({{ type: "open-awl-ready" }}, "*");
}}

applyLanguage();
switchTab(DATA.defaultTab || "blocks");
</script>
</body>
</html>
"""
