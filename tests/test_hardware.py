"""Unit tests for STEP 7 Classic hardware/MLFB extraction and Section 3g HTML rendering."""

from open_awl.hardware import (
    HardwareDevice,
    classify_mlfb,
    extract_hardware_from_bytes,
    normalize_mlfb,
)
from open_awl.html_dossier import render_html_dossier
from open_awl.project import S7Project


def test_classify_mlfb_prefixes() -> None:
    assert classify_mlfb("6ES7 315-2EH14-0AB0") == "CPU"
    assert classify_mlfb("6ES7 515-2AM02-0AB0") == "CPU"
    assert classify_mlfb("6ES7 321-1BL00-0AA0") == "I/O"
    assert classify_mlfb("6GK7 343-1EX30-0XE0") == "CP"
    assert classify_mlfb("6SL3 210-1PE21-8UL0") == "DRIVE"
    assert classify_mlfb("6AV6 643-0CD01-1AX1") == "HMI"
    assert classify_mlfb("6ES5 420-7LA11") == "I/O"
    assert classify_mlfb("1FK2 104-5AK00-0MA0") == "MOTOR"


def test_normalize_mlfb() -> None:
    assert normalize_mlfb("6es73152eh140ab0") == "6ES7 315-2EH14-0AB0"
    assert normalize_mlfb("6GK7 343-1EX30-0XE0") == "6GK7 343-1EX30-0XE0"


def test_extract_hardware_from_bytes_deduplicates() -> None:
    blob = (
        b"\x00\x016ES7 315-2EH14-0AB0\x00"
        b"6ES73152EH140AB0\x00"
        b"6GK7 343-1EX30-0XE0\x00"
        b"6SL3 210-1PE21-8UL0\x00"
    )
    devs = extract_hardware_from_bytes(blob, source_label="SDB1")
    models = {d.model for d in devs}
    assert "6ES7 315-2EH14-0AB0" in models
    assert "6GK7 343-1EX30-0XE0" in models
    assert "6SL3 210-1PE21-8UL0" in models
    assert len(devs) == 3


def test_html_dossier_hardware_tab_populated_and_empty() -> None:
    proj_empty = S7Project(name="SourceOnly", source_path="demo.awl")
    html_empty = render_html_dossier(proj_empty)
    assert 'id="view-hardware"' in html_empty
    assert 'id="btn-dl-hw-csv"' in html_empty
    assert "hwEmptyNote" in html_empty

    proj_pop = S7Project(
        name="FullArchive",
        source_path="demo.zip",
        hardware=[
            HardwareDevice(
                name="CPU_01",
                model="6ES7 315-2EH14-0AB0",
                category="CPU",
                location="-",
                details="HOBJECT1.DBF",
            )
        ],
    )
    html_pop = render_html_dossier(proj_pop)
    assert "6ES7 315-2EH14-0AB0" in html_pop
    assert "CPU_01" in html_pop
    assert "hardware.csv" in html_pop
