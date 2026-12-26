"""Dataset curation: schema, forward-fill, XLSX/text extraction, provenance."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from adverge.literature import cli as literature_cli
from adverge.literature import datasets
from adverge.literature.schemas import SchemaError, normalise_schema_definition, validate_dataset_result

SCHEMA = {
    "title": "Forest carbon",
    "fields": [
        {"name": "site_name", "type": "string", "required": True},
        {"name": "country", "type": "string", "required": True},
        {"name": "stand_age", "type": "number", "unit": "years"},
        {"name": "agc_mg_ha", "type": "number", "unit": "Mg/ha"},
    ],
}


def _write_csv(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_schema_normalisation_and_validation():
    schema = normalise_schema_definition(["site_name", "age"])
    assert [field["name"] for field in schema["fields"]] == ["site_name", "age"]
    with pytest.raises(SchemaError):
        normalise_schema_definition({"fields": [{"name": "x", "type": "bogus"}]})
    with pytest.raises(SchemaError):
        normalise_schema_definition({"fields": []})


def test_csv_curation_forward_fills_grouped_rows_and_verifies_cells(tmp_path):
    source = _write_csv(tmp_path / "forest.csv",
                        "site_name,country,stand_age,agc_mg_ha\n"
                        "Luikuei,Taiwan,12,145.5\n"
                        ", ,15,160.0\n"
                        "Other,Brazil,8,90\n")
    result = datasets.curate_dataset([source], SCHEMA, forward_fill=True)
    assert result["summary"]["records"] == 3
    assert result["summary"]["verified"] == 3
    second = result["records"][1]
    assert second["values"] == {"site_name": "Luikuei", "country": "Taiwan",
                                "stand_age": 15.0, "agc_mg_ha": 160.0}
    provenance = second["provenance"]
    assert provenance["site_name"]["location"]["cell"] == "A2"
    assert provenance["site_name"]["forward_filled"] is True
    assert provenance["site_name"]["verified"] is True
    assert provenance["agc_mg_ha"]["location"]["cell"] == "D3"
    assert provenance["agc_mg_ha"]["quote"] == "160.0"
    assert validate_dataset_result(result) == []


def _build_xlsx(path: Path) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("xl/workbook.xml", """<?xml version="1.0" encoding="UTF-8"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
 <sheets><sheet name="Sites" sheetId="1" r:id="rId1"/><sheet name="Second" sheetId="2" r:id="rId2"/></sheets>
</workbook>""")
        archive.writestr("xl/_rels/workbook.xml.rels", """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
 <Relationship Id="rId1" Type="worksheet" Target="worksheets/sheet1.xml"/>
 <Relationship Id="rId2" Type="worksheet" Target="worksheets/sheet2.xml"/>
</Relationships>""")
        archive.writestr("xl/sharedStrings.xml", """<?xml version="1.0" encoding="UTF-8"?>
<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
 <si><t>site_name</t></si><si><t>country</t></si><si><t>stand_age</t></si><si><t>agc_mg_ha</t></si>
 <si><t>Luikuei</t></si><si><t>Taiwan</t></si><si><t>Other</t></si><si><t>Brazil</t></si>
</sst>""")
        archive.writestr("xl/worksheets/sheet1.xml", """<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>
 <row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c><c r="D1" t="s"><v>3</v></c></row>
 <row r="2"><c r="A2" t="s"><v>4</v></c><c r="B2" t="s"><v>5</v></c><c r="C2"><v>12</v></c><c r="D2"><v>145.5</v></c></row>
 <row r="3"><c r="C3"><v>15</v></c><c r="D3"><v>160</v></c></row>
</sheetData></worksheet>""")
        archive.writestr("xl/worksheets/sheet2.xml", """<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>
 <row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c><c r="D1" t="s"><v>3</v></c></row>
 <row r="2"><c r="A2" t="s"><v>6</v></c><c r="B2" t="s"><v>7</v></c><c r="C2"><v>8</v></c><c r="D2"><v>90</v></c></row>
</sheetData></worksheet>""")
    return path


def test_xlsx_curation_reads_shared_strings_and_multiple_sheets(tmp_path):
    source = _build_xlsx(tmp_path / "forest.xlsx")
    result = datasets.curate_dataset([source], SCHEMA, forward_fill=True)
    assert result["summary"]["sources"] == 1
    assert result["summary"]["records"] == 3
    sheets = {row["sheet"] for row in result["records"]}
    assert sheets == {"Sites", "Second"}
    assert result["records"][0]["values"]["site_name"] == "Luikuei"
    assert result["records"][0]["provenance"]["stand_age"]["location"]["cell"] == "C2"
    assert result["records"][1]["values"]["site_name"] == "Luikuei"  # forward-filled
    assert result["records"][2]["sheet"] == "Second"
    assert result["summary"]["verified"] == 3


def test_labeled_text_and_pdf_provenance(tmp_path):
    text_source = tmp_path / "notes.txt"
    text_source.write_text(
        "site_name: Luikuei\ncountry: Taiwan\nstand_age: 12 years\nagc_mg_ha: 145.5\n\n"
        "site_name: Other\ncountry: Brazil\nstand_age: 8\nagc_mg_ha: 90\n", encoding="utf-8")
    result = datasets.curate_dataset([text_source], SCHEMA)
    assert result["summary"]["records"] == 2
    assert result["records"][0]["values"]["stand_age"] == 12.0
    assert result["records"][0]["provenance"]["site_name"]["verified"] is True
    assert result["records"][0]["provenance"]["site_name"]["quote"] == "Luikuei"
    assert "bbox" not in result["records"][0]["provenance"]["site_name"]["location"]

    fitz = pytest.importorskip("fitz")
    pdf_path = tmp_path / "field.pdf"
    doc = fitz.open()
    page = doc.new_page()
    y = 72
    for line in ("site_name: Luikuei", "country: Taiwan", "stand_age: 12", "agc_mg_ha: 145.5"):
        page.insert_text((72, y), line, fontsize=11)
        y += 18
    doc.save(str(pdf_path))
    doc.close()
    pdf_result = datasets.curate_dataset([pdf_path], SCHEMA)
    assert pdf_result["summary"]["records"] == 1
    entry = pdf_result["records"][0]["provenance"]["site_name"]
    assert entry["verified"] is True
    assert entry["location"]["page"] == 1
    assert "bbox" in entry["location"]


def test_unverified_provenance_and_missing_required_are_warnings(tmp_path):
    source = tmp_path / "source.txt"
    source.write_text("site_name: Luikuei\n", encoding="utf-8")

    def bad_extractor(_source, _schema):
        return [{"values": {"site_name": "Luikuei", "country": "Atlantis"},
                 "provenance": {"site_name": {"quote": "Luikuei", "location": {"source": "source.txt", "page": 1}},
                                "country": {"quote": "Atlantis", "location": {"source": "source.txt", "page": 1}}}}]

    result = datasets.curate_dataset([source], SCHEMA, extractor=bad_extractor)
    row = result["records"][0]
    assert row["status"] == "warning"
    assert row["provenance"]["country"]["verified"] is False
    assert any("provenance_unverified:country" in warning for warning in row["warnings"])


def test_write_artifacts_and_cli_validate(tmp_path, monkeypatch):
    source = _write_csv(tmp_path / "forest.csv",
                        "site_name,country,stand_age,agc_mg_ha\nLuikuei,Taiwan,12,145.5\n")
    result = datasets.curate_dataset([source], SCHEMA)
    paths = datasets.write_dataset_artifacts(tmp_path / "out", result)
    for key in ("schema", "records", "verification", "csv", "curation"):
        assert Path(paths[key]).is_file()
    csv_text = Path(paths["csv"]).read_text(encoding="utf-8")
    assert csv_text.splitlines()[0].startswith("site_name,country,stand_age,agc_mg_ha,source,status")
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path / "state"))
    assert literature_cli.main(["validate", str(tmp_path / "out")]) == 0
    bad = json.loads(Path(paths["curation"]).read_text(encoding="utf-8"))
    bad["records"][0]["values"]["extra"] = "x"
    assert validate_dataset_result(bad)
