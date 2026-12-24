"""Tests for open_awl.dbf."""

from __future__ import annotations

from open_awl.dbf import DbtReader, parse_dbf_bytes

from conftest import build_dbf, build_dbt


def test_parse_dbf_skips_deleted_and_decodes_cp1252() -> None:
    raw = build_dbf(
        fields=[
            ("NAME", "C", 20, 0),
            ("COUNT", "N", 6, 0),
            ("ACTIVE", "L", 1, 0),
        ],
        rows=[
            (False, {"NAME": "Förderband", "COUNT": 42, "ACTIVE": True}),
            (True, {"NAME": "DeletedRow", "COUNT": 99, "ACTIVE": False}),
            (False, {"NAME": "Ventil", "COUNT": 7, "ACTIVE": False}),
        ],
    )
    table = parse_dbf_bytes(raw)
    assert len(table.records) == 2
    assert table.records[0]["NAME"] == "Förderband"
    assert table.records[0]["COUNT"] == 42
    assert table.records[0]["ACTIVE"] is True
    assert table.records[1]["NAME"] == "Ventil"
    assert table.records[1]["ACTIVE"] is False


def test_dbt_reader_reads_512_byte_memo_blocks() -> None:
    payload1 = b"\x80\x00\xe1\x00\x65\x00"
    payload2 = "Überlauf".encode("cp1252")
    dbt = DbtReader(build_dbt({1: payload1, 2: payload2}))
    assert dbt.block_size == 512
    assert dbt.read_raw(1) == payload1
    assert dbt.read_text(2) == "Überlauf"
    assert dbt.read_raw(0) == b""
    assert dbt.read_raw(99) == b""
