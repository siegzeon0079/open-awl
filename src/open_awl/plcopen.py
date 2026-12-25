"""PLCopen TC6 XML (v2.01) exporter for open-awl (A5.9.1).

Exports Classic STEP 7 V5.x projects (symbol table + blocks/networks translated
to IEC 61131-3 ST) into well-formed, stdlib-only PLCopen TC6 XML.
"""

from __future__ import annotations

import re
from xml.etree import ElementTree as ET

from . import __version__
from .project import S7Project
from .st_export import render_block_st

__all__ = [
    "TC6_NS",
    "XHTML_NS",
    "export_plcopen_xml",
]

TC6_NS = "http://www.plcopen.org/xml/tc6_0201"
XHTML_NS = "http://www.w3.org/1999/xhtml"

ET.register_namespace("", TC6_NS)
ET.register_namespace("xhtml", XHTML_NS)

_POU_TYPE_MAP: dict[str, str] = {
    "OB": "program",
    "FB": "functionBlock",
    "FC": "function",
}

_ELEMENTARY_TYPE_MAP: dict[str, str] = {
    "BOOL": "BOOL",
    "BYTE": "BYTE",
    "WORD": "WORD",
    "DWORD": "DWORD",
    "INT": "INT",
    "DINT": "DINT",
    "REAL": "REAL",
    "TIME": "TIME",
    "S5TIME": "TIME",
    "TIMER": "TIME",
    "COUNTER": "UINT",
    "STRING": "string",
}

_DEFAULT_CREATION_TIME = "2026-01-01T00:00:00"


def _tc6(tag: str) -> str:
    return f"{{{TC6_NS}}}{tag}"


def _xhtml(tag: str) -> str:
    return f"{{{XHTML_NS}}}{tag}"


def _append_type(parent: ET.Element, raw_data_type: str) -> None:
    type_el = ET.SubElement(parent, _tc6("type"))
    cleaned = (raw_data_type or "").strip()
    upper = cleaned.upper()
    if upper in _ELEMENTARY_TYPE_MAP:
        ET.SubElement(type_el, _tc6(_ELEMENTARY_TYPE_MAP[upper]))
    else:
        ET.SubElement(type_el, _tc6("derived"), {"name": cleaned or "BOOL"})


def _append_doc(parent: ET.Element, text: str) -> None:
    doc_el = ET.SubElement(parent, _tc6("documentation"))
    p_el = ET.SubElement(doc_el, _xhtml("p"))
    p_el.text = text


def _sanitize_scl_pou_name(filename: str) -> str:
    stem = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    stem = re.sub(r"\.[Ss][Cc][Ll]$", "", stem)
    stem = re.sub(r"[^A-Za-z0-9_.-]", "_", stem)
    if not stem or not re.match(r"[A-Za-z_]", stem):
        stem = f"POU_{stem}" if stem else "POU_SCL"
    return f"SCL_{stem}"


def export_plcopen_xml(project: S7Project) -> str:
    """Export an :class:`S7Project` to well-formed PLCopen TC6 XML (``tc6_0201``)."""
    root = ET.Element(_tc6("project"))

    ET.SubElement(
        root,
        _tc6("fileHeader"),
        {
            "companyName": "open-awl",
            "productName": "open-awl",
            "productVersion": __version__,
            "creationDateTime": _DEFAULT_CREATION_TIME,
        },
    )

    content_hdr = ET.SubElement(root, _tc6("contentHeader"), {"name": project.name or "S7_Project"})
    coord = ET.SubElement(content_hdr, _tc6("coordinateInfo"))
    for lang in ("fbd", "ld", "sfc"):
        lang_el = ET.SubElement(coord, _tc6(lang))
        ET.SubElement(lang_el, _tc6("scaling"), {"x": "1", "y": "1"})

    types_el = ET.SubElement(root, _tc6("types"))
    ET.SubElement(types_el, _tc6("dataTypes"))
    pous_el = ET.SubElement(types_el, _tc6("pous"))

    for blk in project.blocks:
        if blk.block_type not in _POU_TYPE_MAP or blk.is_system_runtime:
            continue
        sym_entry = project.symbols.lookup_address(blk.label)
        pou_name = sym_entry.symbol if (sym_entry and sym_entry.symbol) else blk.filename_stem
        pou_el = ET.SubElement(
            pous_el,
            _tc6("pou"),
            {"name": pou_name, "pouType": _POU_TYPE_MAP[blk.block_type]},
        )
        ET.SubElement(pou_el, _tc6("interface"))

        body_el = ET.SubElement(pou_el, _tc6("body"))
        st_el = ET.SubElement(body_el, _tc6("ST"))
        p_el = ET.SubElement(st_el, _xhtml("p"))
        if blk.s7_graph is not None:
            p_el.text = (
                f"(* S7-GRAPH block {blk.label} — see graph/ SFC export for sequence topology *)\n"
                + render_block_st(blk, project.symbols)
            )
        else:
            p_el.text = render_block_st(blk, project.symbols)

        doc_parts = [part.strip() for part in (blk.title, blk.comment) if part and part.strip()]
        if doc_parts:
            _append_doc(pou_el, " — ".join(doc_parts))

    used_scl_names: set[str] = set()
    for source in project.verbatim_sources:
        if source.extension.lower() != ".scl":
            continue
        pou_name = _sanitize_scl_pou_name(source.filename)
        base_name = pou_name
        suffix = 2
        while pou_name in used_scl_names:
            pou_name = f"{base_name}_{suffix}"
            suffix += 1
        used_scl_names.add(pou_name)

        pou_el = ET.SubElement(
            pous_el,
            _tc6("pou"),
            {"name": pou_name, "pouType": "program"},
        )
        ET.SubElement(pou_el, _tc6("interface"))
        body_el = ET.SubElement(pou_el, _tc6("body"))
        st_el = ET.SubElement(body_el, _tc6("ST"))
        p_el = ET.SubElement(st_el, _xhtml("p"))
        p_el.text = (
            f"(* Verbatim STEP 7 SCL Source: {source.filename} *)\n"
            f"{source.content}"
        )

    instances_el = ET.SubElement(root, _tc6("instances"))
    configs_el = ET.SubElement(instances_el, _tc6("configurations"))
    config_el = ET.SubElement(configs_el, _tc6("configuration"), {"name": "S7_Config"})
    global_vars_el = ET.SubElement(config_el, _tc6("globalVars"))

    for entry in project.symbols.entries:
        attrs: dict[str, str] = {"name": entry.symbol or entry.address}
        if entry.address:
            attrs["address"] = entry.address
        var_el = ET.SubElement(global_vars_el, _tc6("variable"), attrs)
        _append_type(var_el, entry.data_type)
        if entry.comment:
            _append_doc(var_el, entry.comment)

    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8") + "\n"
