"""Pure-stdlib Siemens STEP 7 Classic hardware/MLFB extraction and classification."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

# Common Siemens order-number (MLFB) prefixes found in STEP 7 hOmSave7 DBFs and SDBs
_MLFB_RE = re.compile(
    rb"(?<![A-Za-z0-9])"
    rb"((?:6ES7|6GK7|6SL3|6AV6|6AV2|6ES5|1FK2)"
    rb"[ \-]?[0-9A-Za-z]{3}[ \-]?[0-9A-Za-z]{5}[ \-]?[0-9A-Za-z]{4})"
    rb"(?![A-Za-z0-9])"
)

# Broader fallback for truncated/compact SDB order numbers (e.g., 6ES7315-2EH14)
_MLFB_SHORT_RE = re.compile(
    rb"(?<![A-Za-z0-9])"
    rb"((?:6ES7|6GK7|6SL3|6AV6|6AV2|6ES5|1FK2)"
    rb"[ \-]?[0-9]{3}[ \-]?[0-9A-Za-z]{4,5})"
    rb"(?![A-Za-z0-9])"
)

_CPU_PREFIXES = (
    "6ES721",
    "6ES731",
    "6ES741",
    "6ES751",
    "6ES761",
    "6ES767",
)


@dataclass
class HardwareDevice:
    """Normalized hardware/device entry extracted from a STEP 7 archive."""

    name: str
    model: str
    category: str
    location: str = "-"
    details: str = ""
    source: str = "SDB"

    def to_dict(self) -> dict[str, str]:
        return {
            "name": self.name,
            "model": self.model,
            "category": self.category,
            "location": self.location,
            "details": self.details,
            "source": self.source,
        }


def normalize_mlfb(raw: str) -> str:
    """Normalize a Siemens MLFB into canonical spaced/hyphenated form when possible."""
    compact = re.sub(r"[^A-Za-z0-9]", "", raw).upper()
    if len(compact) == 16 and compact[:4] in ("6ES7", "6GK7", "6SL3", "6AV6", "6AV2", "6ES5", "1FK2"):
        return f"{compact[:4]} {compact[4:7]}-{compact[7:12]}-{compact[12:16]}"
    if len(compact) >= 11:
        return f"{compact[:4]} {compact[4:7]}-{compact[7:]}"
    return raw.strip().upper()


def classify_mlfb(mlfb: str) -> str:
    """Classify a Siemens MLFB prefix into an ISA-101 Section 3g category badge."""
    compact = re.sub(r"[^A-Za-z0-9]", "", mlfb).upper()
    if compact.startswith(_CPU_PREFIXES):
        return "CPU"
    if compact.startswith(("6ES7", "6ES5")):
        return "I/O"
    if compact.startswith("6GK7"):
        return "CP"
    if compact.startswith("6SL3"):
        return "DRIVE"
    if compact.startswith("1FK2"):
        return "MOTOR"
    if compact.startswith(("6AV6", "6AV2")):
        return "HMI"
    return "DEVICE"


def extract_hardware_from_bytes(
    data: bytes,
    *,
    source_label: str = "SDB",
    default_name: str = "",
) -> list[HardwareDevice]:
    """Scan raw binary data (e.g., SDB or DBF bytes) for Siemens MLFB order numbers."""
    if not data:
        return []
    seen: dict[str, HardwareDevice] = {}
    for match in _MLFB_RE.finditer(data):
        raw_txt = match.group(1).decode("ascii", errors="ignore")
        if "xx" in raw_txt.lower():
            continue
        model = normalize_mlfb(raw_txt)
        key = re.sub(r"[^A-Za-z0-9]", "", model)
        if key in seen:
            continue
        cat = classify_mlfb(model)
        name = default_name or f"{cat}_{len(seen) + 1:02d}"
        seen[key] = HardwareDevice(
            name=name,
            model=model,
            category=cat,
            location="-",
            details=source_label,
            source=source_label,
        )
    if not seen:
        for match in _MLFB_SHORT_RE.finditer(data):
            raw_txt = match.group(1).decode("ascii", errors="ignore")
            if "xx" in raw_txt.lower():
                continue
            model = normalize_mlfb(raw_txt)
            key = re.sub(r"[^A-Za-z0-9]", "", model)
            if key in seen or len(key) < 11:
                continue
            cat = classify_mlfb(model)
            name = default_name or f"{cat}_{len(seen) + 1:02d}"
            seen[key] = HardwareDevice(
                name=name,
                model=model,
                category=cat,
                location="-",
                details=source_label,
                source=source_label,
            )
    return list(seen.values())


def extract_project_hardware(vfs: Any, all_paths: list[tuple[str, str]]) -> list[HardwareDevice]:
    """Extract deduplicated hardware devices from STEP 7 hOmSave7 DBFs and SDB files."""
    by_key: dict[str, HardwareDevice] = {}

    def _merge(dev: HardwareDevice) -> None:
        key = re.sub(r"[^A-Za-z0-9]", "", dev.model).upper()
        if not key:
            return
        if key not in by_key:
            by_key[key] = dev
        else:
            existing = by_key[key]
            if existing.name.startswith(f"{existing.category}_") and not dev.name.startswith(f"{dev.category}_"):
                existing.name = dev.name
            if existing.location == "-" and dev.location != "-":
                existing.location = dev.location

    for norm, real in all_paths:
        if norm.endswith(".umf") or "s7hmetadata.umf" in norm:
            continue
        is_homsave = "homsave7/" in norm and norm.endswith(
            ("hobject1.dbf", "hrelat1.dbf", ".dbf", ".dbt", ".s7h")
        )
        is_sdb = (
            "/sdb/" in norm
            or norm.startswith("sdb/")
            or "sdb" in norm.rsplit("/", 1)[-1]
        ) and norm.endswith((".pg", ".sdb", ".bin", ".dbf", ".dbt"))
        if not (is_homsave or is_sdb):
            continue
        try:
            raw = vfs.read_bytes(real)
        except Exception:  # noqa: BLE001, S112
            continue
        label = real.replace("\\", "/").rsplit("/", 1)[-1]
        for dev in extract_hardware_from_bytes(raw, source_label=label):
            _merge(dev)

    devices = list(by_key.values())
    order = {"CPU": 0, "CP": 1, "DRIVE": 2, "MOTOR": 3, "HMI": 4, "I/O": 5, "DEVICE": 6}
    devices.sort(key=lambda d: (order.get(d.category, 9), d.model, d.name))
    return devices
