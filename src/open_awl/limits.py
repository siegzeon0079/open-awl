"""Bounded archive and stream decompression helpers for DoS hardening (pure stdlib)."""

from __future__ import annotations

import zipfile
import zlib

MAX_DECOMPRESSED_BYTES = 128 * 1024 * 1024
MAX_ZIP_TOTAL_BYTES = 256 * 1024 * 1024
MAX_ZIP_MEMBERS = 10_000
MAX_ZIP_DEPTH = 3


def read_zip_member_bounded(
    zf: zipfile.ZipFile,
    member_or_info: zipfile.ZipInfo | str,
    *,
    max_bytes: int = MAX_DECOMPRESSED_BYTES,
) -> bytes:
    """Read a single ZIP member with a strict upper bound on output bytes."""
    with zf.open(member_or_info, "r") as fh:
        out = fh.read(max_bytes + 1)
    if len(out) > max_bytes:
        name = member_or_info.filename if isinstance(member_or_info, zipfile.ZipInfo) else member_or_info
        raise ValueError(
            f"ZIP member {name!r} exceeds maximum decompressed size ({max_bytes} bytes)"
        )
    return out


def check_zip_limits(
    zf: zipfile.ZipFile,
    *,
    max_members: int = MAX_ZIP_MEMBERS,
    max_total_bytes: int = MAX_ZIP_TOTAL_BYTES,
) -> None:
    """Validate ZIP member count and declared cumulative uncompressed size."""
    infos = [info for info in zf.infolist() if not info.is_dir()]
    if len(infos) > max_members:
        raise ValueError(
            f"ZIP archive contains {len(infos)} members, exceeding limit ({max_members})"
        )
    total_declared = sum(info.file_size for info in infos)
    if total_declared > max_total_bytes:
        raise ValueError(
            f"ZIP archive declared uncompressed size ({total_declared} bytes) "
            f"exceeds maximum ({max_total_bytes} bytes)"
        )


def decompress_zlib_bounded(
    data: bytes,
    *,
    max_bytes: int = MAX_DECOMPRESSED_BYTES,
) -> bytes:
    """Decompress a zlib stream with a strict upper bound on output bytes."""
    decomp = zlib.decompressobj()
    out = decomp.decompress(data, max_length=max_bytes + 1)
    if len(out) > max_bytes or decomp.unconsumed_tail:
        raise ValueError(
            f"zlib stream exceeds maximum decompressed size ({max_bytes} bytes)"
        )
    return out
