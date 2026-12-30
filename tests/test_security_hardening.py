"""Focused unit tests for A9.1 security hardening guards."""

from __future__ import annotations

import io
import zipfile

import pytest

from open_awl.limits import (
    check_zip_limits,
    sanitize_csv_cell,
    validate_zip_member_path,
)
from open_awl.st_export import export_sysmac_variables_csv
from open_awl.symbols import SymbolEntry, SymbolTable


def _make_zip_bytes(names: list[str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in names:
            zf.writestr(name, b"ok")
    return buf.getvalue()


@pytest.mark.parametrize(
    "bad_path",
    [
        "",
        "../evil.s7p",
        "dir/../../evil.s7p",
        "/etc/passwd",
        "\\windows\\system32\\cmd.exe",
        "C:\\evil.s7p",
        "good\x00evil.s7p",
    ],
)
def test_validate_zip_member_path_rejects_traversal_and_absolute(bad_path: str) -> None:
    with pytest.raises(ValueError):
        validate_zip_member_path(bad_path)


def test_check_zip_limits_rejects_traversal_member() -> None:
    data = _make_zip_bytes(["ok.s7p", "../escape.s7p"])
    with (
        zipfile.ZipFile(io.BytesIO(data), "r") as zf,
        pytest.raises(ValueError, match="traversal"),
    ):
        check_zip_limits(zf)


def test_check_zip_limits_accepts_valid_relative_members() -> None:
    data = _make_zip_bytes(["proj/proj.s7p", "proj/ombstx/offline/00000001/SUBBLK.DBF"])
    with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
        check_zip_limits(zf)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("=SUM(A1:A2)", "'=SUM(A1:A2)"),
        ("+cmd|' /C calc'!A0", "'+cmd|' /C calc'!A0"),
        ("-cmd|' /C calc'!A0", "'-cmd|' /C calc'!A0"),
        ("@SUM(1+1)", "'@SUM(1+1)"),
        ("\t=1+1", "'\t=1+1"),
        ("\r=1+1", "'\r=1+1"),
        ("-42", "-42"),
        ("-3.14", "-3.14"),
        ("-1.5e-3", "-1.5e-3"),
        ("normal_tag", "normal_tag"),
        (-12, -12),
        (3.5, 3.5),
    ],
)
def test_sanitize_csv_cell(raw: object, expected: object) -> None:
    assert sanitize_csv_cell(raw) == expected


def test_export_sysmac_variables_csv_neutralizes_formula_injection() -> None:
    table = SymbolTable(
        entries=[
            SymbolEntry(
                symbol="=EVIL",
                address="I 0.0",
                data_type="BOOL",
                comment="@cmd",
            )
        ]
    )
    csv_text = export_sysmac_variables_csv(table)
    assert "'=EVIL" in csv_text
    assert "'@cmd" in csv_text
