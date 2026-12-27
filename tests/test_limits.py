"""Clean-room tests for bounded ZIP and zlib decompression caps."""

from __future__ import annotations

import io
import zipfile
import zlib
from pathlib import Path

import pytest

from open_awl.limits import (
    check_zip_limits,
    decompress_zlib_bounded,
    read_zip_member_bounded,
)
from open_awl.project import _VirtualFs


def test_read_zip_member_bounded_rejects_oversized() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("big.bin", b"A" * 2048)
    buf.seek(0)
    with (
        zipfile.ZipFile(buf, "r") as zf,
        pytest.raises(ValueError, match="exceeds maximum decompressed size"),
    ):
        read_zip_member_bounded(zf, "big.bin", max_bytes=1024)


def test_check_zip_limits_rejects_excessive_members() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_STORED) as zf:
        for i in range(6):
            zf.writestr(f"f{i}.bin", b"x")
    buf.seek(0)
    with (
        zipfile.ZipFile(buf, "r") as zf,
        pytest.raises(ValueError, match="exceeding limit"),
    ):
        check_zip_limits(zf, max_members=5)


def test_decompress_zlib_bounded_rejects_oversized() -> None:
    payload = zlib.compress(b"B" * 4096)
    with pytest.raises(ValueError, match="exceeds maximum decompressed size"):
        decompress_zlib_bounded(payload, max_bytes=1024)


def test_virtual_fs_rejects_oversized_member_count(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import open_awl.limits as limits_mod
    import open_awl.project as project_mod

    zp = tmp_path / "many.zip"
    with zipfile.ZipFile(zp, "w", compression=zipfile.ZIP_STORED) as zf:
        for i in range(5):
            zf.writestr(f"m{i}.txt", b"ok")

    def _tiny_check(zf: zipfile.ZipFile) -> None:
        limits_mod.check_zip_limits(zf, max_members=3)

    monkeypatch.setattr(project_mod, "check_zip_limits", _tiny_check)
    with pytest.raises(ValueError, match="exceeding limit"):
        _VirtualFs(zp)
