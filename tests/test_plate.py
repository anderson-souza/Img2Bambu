import json
import os
import zipfile

import pytest
from PIL import Image
from test_core import _fake_cli_project, preset_db, synthetic

from img2bambu import __main__ as cli
from img2bambu import bambu, pipeline, segment
from img2bambu.params import Params

ALL = ["Cool Plate", "Engineering Plate", "High Temp Plate", "Textured PEI Plate", "Supertack Plate"]
BED = {"printable_area": ["0x0", "256x0", "256x256", "0x256"], "printable_height": "256"}


def _db(root, model=None):
    preset_db(root, "machine", {"name": "M", "instantiation": "true", "printer_model": "Model", **BED},
              {"name": "Model", "type": "machine_model", **(model or {})})
    return preset_db(root, "filament",
                     {"name": "PLA", "instantiation": "true", "cool_plate_temp": ["35"],
                      "textured_plate_temp": ["65"], "supertack_plate_temp": ["0"]},
                     {"name": "PETG", "instantiation": "true", "cool_plate_temp": ["0"],
                      "textured_plate_temp": ["70"]})


@pytest.mark.parametrize("model,plates,default", [
    ({"default_bed_type": "Textured PEI Plate"}, ALL, "Textured PEI Plate"),
    ({"default_bed_type": "Textured PEI Plate", "not_support_bed_type": "Cool Plate;Engineering Plate"},
     ALL[2:], "Textured PEI Plate"),
    ({"not_support_bed_type": "Cool Plate"}, ALL[1:], "Textured PEI Plate"),
    ({"not_support_bed_type": "Cool Plate;Smooth PEI Plate / High Temp Plate"},
     ["Engineering Plate", "Textured PEI Plate", "Supertack Plate"], "Textured PEI Plate"),
    ({"default_bed_type": "Cool Plate"}, ALL, "Cool Plate"),
    ({"default_bed_type": "Cool Plate", "not_support_bed_type": "Cool Plate"}, ALL[1:], "Textured PEI Plate"),
])
def test_plates_come_from_the_printer_model(tmp_path, model, plates, default):
    assert _db(tmp_path, model).plates("M") == (plates, default)


def test_real_printers_plates():
    db = bambu.PresetDB()
    if "Bambu Lab A1 mini 0.4 nozzle" not in db.raw["machine"]:
        pytest.skip("Bambu Studio presets not installed")
    assert db.plates("Bambu Lab A1 0.4 nozzle") == (ALL, "Textured PEI Plate")
    assert db.plates("Bambu Lab A1 mini 0.4 nozzle") == (ALL[2:], "Textured PEI Plate")


def test_patch_project_writes_the_plate(tmp_path):
    src, dst = str(tmp_path / "in.3mf"), str(tmp_path / "out.3mf")
    _fake_cli_project(src, 2)
    bambu.patch_project(src, dst, ["#000000", "#FFFFFF"], plate="Supertack Plate")
    d = json.loads(zipfile.ZipFile(dst).read("Metadata/project_settings.config"))
    assert d["curr_bed_type"] == "Supertack Plate"


def _export(tmp_path, monkeypatch, filament, plate, model=None):
    db = _db(tmp_path / "presets", model)
    seen = {}
    monkeypatch.setattr(bambu, "export_project", lambda *a, **k: seen.update(k))
    p = Params(width_mm=60)
    an = segment.analyze(synthetic(), p)
    res = pipeline.export(an, an.palette, p, str(tmp_path / "o"), "t",
                          pipeline.BambuChoice("exe", "M", "P", filament, plate=plate), db)
    return res, seen.get("plate")


@pytest.mark.parametrize("filament,plate,error", [
    ("PETG", "Cool Plate", True), ("PLA", "Cool Plate", False), ("PLA", "Supertack Plate", True),
    ("PLA", "Engineering Plate", False)])   # no temperature in the preset: not an error
def test_filament_without_temperature_for_the_plate_is_an_error(tmp_path, monkeypatch, filament, plate, error):
    res, sent = _export(tmp_path, monkeypatch, filament, plate)
    assert sent == plate and res.project.endswith("t.3mf")
    msg = f"O filamento {filament} não tem temperatura para a mesa {plate}: escolha outra mesa ou filamento."
    assert (msg in res.errors) == error and len(res.errors) == int(error)


def test_empty_plate_is_the_printer_default(tmp_path, monkeypatch):
    assert _export(tmp_path, monkeypatch, "PLA", "", {"default_bed_type": "Cool Plate"})[1] == "Cool Plate"


def test_plate_the_printer_refuses_stops_before_writing(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="Mesa não aceita por M: Cool Plate."):
        _export(tmp_path, monkeypatch, "PLA", "Cool Plate", {"not_support_bed_type": "Cool Plate"})
    assert os.listdir(tmp_path / "o") == []


def _cli(tmp_path, monkeypatch, *args):
    _db(tmp_path / "presets", {"not_support_bed_type": "Cool Plate"})
    db = preset_db(tmp_path / "presets", "process", {"name": "P", "instantiation": "true"})
    Image.fromarray(synthetic()).save(tmp_path / "t.png")
    monkeypatch.setattr(bambu, "find_exe", lambda: "exe")
    monkeypatch.setattr(bambu, "PresetDB", lambda *a, **k: db)
    seen = []
    monkeypatch.setattr(pipeline, "export", lambda *a, **k: seen.append(a[5]) or pipeline.Result(stls=[]))
    code = cli.main([str(tmp_path / "t.png"), "--printer", "M", "--process", "P", "--filament", "PLA", *args])
    return code, seen


def test_cli_uses_the_printer_default_plate(tmp_path, monkeypatch):
    code, seen = _cli(tmp_path, monkeypatch)
    assert code == 0 and seen[0].plate == "Textured PEI Plate"


def test_cli_passes_the_chosen_plate(tmp_path, monkeypatch):
    code, seen = _cli(tmp_path, monkeypatch, "--plate", "Supertack Plate")
    assert code == 0 and seen[0].plate == "Supertack Plate"


def test_cli_refuses_a_plate_the_printer_does_not_accept(tmp_path, monkeypatch, capsys):
    with pytest.raises(SystemExit) as e:
        _cli(tmp_path, monkeypatch, "--plate", "Cool Plate")
    assert e.value.code == 2
    assert "mesa não aceita por M: Cool Plate. Opções: Engineering Plate, High Temp Plate" in capsys.readouterr().err
