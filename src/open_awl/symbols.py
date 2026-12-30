"""SYMLIST.DBF parser, canonical STEP 7 address normalization, and CSV export."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from .dbf import DbfTable, parse_dbf_bytes, read_dbf
from .limits import sanitize_csv_cell

# Map German/alternate STEP 7 area prefixes to canonical international IEC prefixes.
_PREFIX_MAP: dict[str, str] = {
    "E": "I",
    "EB": "IB",
    "EW": "IW",
    "ED": "ID",
    "PEB": "PIB",
    "PEW": "PIW",
    "PED": "PID",
    "A": "Q",
    "AB": "QB",
    "AW": "QW",
    "AD": "QD",
    "PAB": "PQB",
    "PAW": "PQW",
    "PAD": "PQD",
    "M": "M",
    "MB": "MB",
    "MW": "MW",
    "MD": "MD",
    "I": "I",
    "IB": "IB",
    "IW": "IW",
    "ID": "ID",
    "PIB": "PIB",
    "PIW": "PIW",
    "PID": "PID",
    "Q": "Q",
    "QB": "QB",
    "QW": "QW",
    "QD": "QD",
    "PQB": "PQB",
    "PQW": "PQW",
    "PQD": "PQD",
    "T": "T",
    "Z": "C",
    "C": "C",
    "DB": "DB",
    "FB": "FB",
    "FC": "FC",
    "OB": "OB",
    "SFB": "SFB",
    "SFC": "SFC",
    "UDT": "UDT",
    "VAT": "VAT",
}

_ADDR_RE = re.compile(
    r"^\s*([A-Za-z]+)\s*(\d+(?:\.\d+)?)\s*$"
)


def normalize_address(raw: str) -> str:
    """Normalize a STEP 7 address into canonical form, e.g. 'E0.0' -> 'I 0.0', 'FC1' -> 'FC 1'."""
    text = raw.strip()
    if not text:
        return ""
    match = _ADDR_RE.match(text)
    if not match:
        return " ".join(text.upper().split())
    prefix = match.group(1).upper()
    number = match.group(2)
    canonical_prefix = _PREFIX_MAP.get(prefix, prefix)
    return f"{canonical_prefix} {number}"


@dataclass(frozen=True)
class SymbolEntry:
    """A single symbol table entry from SYMLIST.DBF."""

    symbol: str
    address: str
    data_type: str = ""
    comment: str = ""


@dataclass
class SymbolTable:
    """Structured mapping from canonical STEP 7 addresses to symbol entries."""

    entries: list[SymbolEntry] = field(default_factory=list)
    _by_address: dict[str, SymbolEntry] = field(default_factory=dict, repr=False)
    _by_name: dict[str, SymbolEntry] = field(default_factory=dict, repr=False)

    def add(self, entry: SymbolEntry) -> None:
        canonical = normalize_address(entry.address)
        normalized = SymbolEntry(
            symbol=entry.symbol.strip(),
            address=canonical,
            data_type=entry.data_type.strip(),
            comment=entry.comment.strip(),
        )
        self.entries.append(normalized)
        if normalized.address:
            self._by_address[normalized.address] = normalized
        if normalized.symbol:
            self._by_name[normalized.symbol.casefold()] = normalized

    def lookup_address(self, address: str) -> SymbolEntry | None:
        """Look up a symbol by canonical or raw STEP 7 address."""
        return self._by_address.get(normalize_address(address))

    def lookup_name(self, name: str) -> SymbolEntry | None:
        """Look up a symbol by name (case-insensitive)."""
        return self._by_name.get(name.strip().casefold())

    def format_operand(self, address: str) -> str:
        """Return quoted symbol name if present in the table, otherwise canonical address."""
        canonical = normalize_address(address)
        entry = self._by_address.get(canonical)
        if entry and entry.symbol:
            return f'"{entry.symbol}"'
        return canonical

    def __len__(self) -> int:
        return len(self.entries)

    def export_csv(self, path: str | Path) -> Path:
        """Export the symbol table as a UTF-8 CSV tag table."""
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["Name", "Data Type", "Logical Address", "Comment"])
            for entry in self.entries:
                writer.writerow(
                    [
                        sanitize_csv_cell(c)
                        for c in [entry.symbol, entry.data_type, entry.address, entry.comment]
                    ]
                )
        return out_path

    def export_tia_xml(
        self,
        path: str | Path,
        table_name: str = "OpenAWL_Tags",
    ) -> Path:
        """Export I/Q/M/T/C tags in TIA Portal SimaticML PLC Tag Table XML format."""
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)

        doc = ET.Element("Document")
        eng = ET.SubElement(doc, "Engineering", {"version": "V17"})
        tag_table = ET.SubElement(eng, "SW.Tags.PlcTagTable", {"ID": "0"})
        tt_attrs = ET.SubElement(tag_table, "AttributeList")
        ET.SubElement(tt_attrs, "Name").text = table_name
        obj_list = ET.SubElement(tag_table, "ObjectList")

        tag_id = 1
        _tag_prefixes = ("I ", "IB ", "IW ", "ID ", "Q ", "QB ", "QW ", "QD ", "M ", "MB ", "MW ", "MD ", "T ", "C ", "PI", "PQ")
        for entry in self.entries:
            addr = entry.address.upper()
            if not addr.startswith(_tag_prefixes):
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
        tree = ET.ElementTree(doc)
        tree.write(out_path, encoding="utf-8", xml_declaration=True)
        return out_path


def _pick_field(record: dict[str, Any], candidates: tuple[str, ...]) -> str:
    upper_map = {k.upper(): v for k, v in record.items()}
    for name in candidates:
        if name in upper_map and upper_map[name] is not None:
            return str(upper_map[name]).strip()
    return ""


def parse_symlist_table(table: DbfTable) -> SymbolTable:
    """Convert a parsed SYMLIST.DBF DbfTable into a SymbolTable."""
    symtab = SymbolTable()
    for record in table.records:
        symbol = _pick_field(record, ("_SKZ", "SYMBOL", "NAME", "SYMNAME"))
        address = _pick_field(record, ("_OPIEC", "_OP", "ADDRESS", "ADDR", "OPERAND"))
        data_type = _pick_field(record, ("_DATATYP", "DATATYPE", "DATA_TYPE", "TYPE"))
        comment = _pick_field(record, ("_COMMENT", "COMMENT", "DESC", "DESCRIPTION"))
        if symbol or address:
            symtab.add(
                SymbolEntry(
                    symbol=symbol,
                    address=address,
                    data_type=data_type,
                    comment=comment,
                )
            )
    return symtab


def parse_symlist_bytes(data: bytes) -> SymbolTable:
    """Parse raw SYMLIST.DBF bytes into a SymbolTable."""
    return parse_symlist_table(parse_dbf_bytes(data))


def read_symlist(path: str | Path) -> SymbolTable:
    """Read and parse a SYMLIST.DBF file from disk."""
    return parse_symlist_table(read_dbf(path))
