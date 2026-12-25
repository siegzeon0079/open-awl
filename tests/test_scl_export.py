from pathlib import Path
from xml.etree import ElementTree as ET

from open_awl.plcopen import TC6_NS, export_plcopen_xml
from open_awl.project import S7Project, VerbatimSource
from open_awl.st_export import export_sysmac_bundle, render_project_st


def test_verbatim_scl_is_exported_to_sysmac_and_plcopen(tmp_path: Path) -> None:
    source = VerbatimSource(
        filename="Synthetic.scl",
        relative_path="s7asrcom/Synthetic.scl",
        content="FUNCTION_BLOCK Synthetic\nBEGIN\nEND_FUNCTION_BLOCK\n",
        extension=".scl",
    )
    project = S7Project(
        name="SyntheticScl",
        source_path="synthetic://scl",
        verbatim_sources=[source],
    )

    combined = render_project_st(project)
    assert "(* Verbatim STEP 7 SCL Source: Synthetic.scl *)" in combined
    assert source.content.strip() in combined

    bundle = export_sysmac_bundle(project, tmp_path / "sysmac")
    assert bundle["sysmac_program_st"] is not None
    assert "(* Verbatim STEP 7 SCL Source: Synthetic.scl *)" in bundle["sysmac_program_st"].read_text(
        encoding="utf-8"
    )
    assert [path.name for path in bundle["scl_files"]] == ["Synthetic.scl"]

    xml_text = export_plcopen_xml(project)
    root = ET.fromstring(xml_text)
    pous = root.find(f"{{{TC6_NS}}}types/{{{TC6_NS}}}pous")
    assert pous is not None
    scl_pous = [
        pou
        for pou in pous.findall(f"{{{TC6_NS}}}pou")
        if pou.attrib["name"].startswith("SCL_")
    ]
    assert len(scl_pous) == 1
    assert "FUNCTION_BLOCK Synthetic" in "".join(scl_pous[0].itertext())


def test_verbatim_awl_is_not_added_as_scl(tmp_path: Path) -> None:
    project = S7Project(
        name="SyntheticAwl",
        source_path="synthetic://awl",
        verbatim_sources=[
            VerbatimSource(
                filename="Synthetic.awl",
                relative_path="s7asrcom/Synthetic.awl",
                content="ORGANIZATION_BLOCK Synthetic\nEND_ORGANIZATION_BLOCK\n",
                extension=".awl",
            )
        ],
    )

    assert "Verbatim STEP 7 SCL Source" not in render_project_st(project)
    bundle = export_sysmac_bundle(project, tmp_path / "sysmac")
    assert "sysmac_program_st" not in bundle
    assert "scl_files" not in bundle
    assert "SCL_" not in export_plcopen_xml(project)


def test_no_verbatim_sources_preserves_existing_exports(tmp_path: Path) -> None:
    project = S7Project(name="NoSources", source_path="synthetic://no-sources")

    bundle = export_sysmac_bundle(project, tmp_path / "sysmac")
    assert "sysmac_program_st" not in bundle
    assert "scl_files" not in bundle
    assert not (tmp_path / "sysmac" / "sysmac_program.st").exists()
    assert not (tmp_path / "sysmac" / "scl").exists()

    xml_text = export_plcopen_xml(project)
    root = ET.fromstring(xml_text)
    pous = root.find(f"{{{TC6_NS}}}types/{{{TC6_NS}}}pous")
    assert pous is not None
    assert pous.findall(f"{{{TC6_NS}}}pou") == []
