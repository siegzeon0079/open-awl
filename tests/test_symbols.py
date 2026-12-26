"""Tests for open_awl.symbols."""

from __future__ import annotations

import csv
from pathlib import Path

from conftest import build_dbf

from open_awl.symbols import normalize_address, parse_symlist_bytes


def test_normalize_address_german_and_iec() -> None:
    assert normalize_address("E0.0") == "I 0.0"
    assert normalize_address("a1.5") == "Q 1.5"
    assert normalize_address("M 2.3") == "M 2.3"
    assert normalize_address("Z10") == "C 10"
    assert normalize_address("fc1") == "FC 1"
    assert normalize_address("DB 10") == "DB 10"


def test_parse_symlist_and_export_csv(tmp_path: Path) -> None:
    raw = build_dbf(
        fields=[
            ("_SKZ", "C", 20, 0),
            ("_OPIEC", "C", 12, 0),
            ("_DATATYP", "C", 8, 0),
            ("_COMMENT", "C", 24, 0),
        ],
        rows=[
            (False, {"_SKZ": "Start", "_OPIEC": "E0.0", "_DATATYP": "BOOL", "_COMMENT": "Start PB"}),
            (False, {"_SKZ": "Pump", "_OPIEC": "A0.1", "_DATATYP": "BOOL", "_COMMENT": "Pump out"}),
            (True, {"_SKZ": "Gone", "_OPIEC": "M0.0", "_DATATYP": "BOOL", "_COMMENT": "Deleted"}),
        ],
    )
    symtab = parse_symlist_bytes(raw)
    assert len(symtab) == 2
    assert symtab.lookup_address("I 0.0").symbol == "Start"
    assert symtab.format_operand("Q 0.1") == '"Pump"'
    assert symtab.format_operand("M 5.0") == "M 5.0"

    csv_path = symtab.export_csv(tmp_path / "symbols.csv")
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    assert rows[0] == ["Name", "Data Type", "Logical Address", "Comment"]
    assert rows[1] == ["Start", "BOOL", "I 0.0", "Start PB"]
    assert rows[2] == ["Pump", "BOOL", "Q 0.1", "Pump out"]
