import os

import pytest
import trimesh
from PIL import Image
from test_core import preset_db, synthetic

from img2bambu import __main__ as cli
from img2bambu import bambu, pipeline, segment
from img2bambu.params import Params, snap_layers

BED = {"name": "M", "instantiation": "true", "printable_area": ["0x0", "256x0", "256x256", "0x256"],
       "printable_height": "256"}


@pytest.mark.parametrize("base,first,want", [(10, 0.2, (10.0, 50)), (1.1, 0.2, (1.2, 6)), (1.0, 0.3, (1.1, 5)),
                                             (2.0, 0.2, (2.0, 10)), (0.05, 0.2, (0.2, 1))])
def test_base_is_first_layer_plus_nearest_whole_layers(base, first, want):
    assert snap_layers(base, 1.0, 0.2, first)[:2] == pytest.approx(want)


@pytest.mark.parametrize("relief,layer,want", [(0.5, 0.2, (0.6, 3)), (0.3, 0.2, (0.4, 2)), (1.0, 0.2, (1.0, 5)),
                                               (0.2, 0.3, (0.3, 1)), (0.2, 0.48, (0.0, 0)), (0.29, 0.2, (0.2, 1))])
def test_relief_is_nearest_whole_layers_ties_up(relief, layer, want):
    assert snap_layers(10, relief, layer, layer)[2:] == pytest.approx(want)


def test_fit_heights_warns_only_what_changed():
    proc = {"layer_height": "0.2", "initial_layer_print_height": "0.2"}
    p, notes = pipeline.fit_heights(Params(base_mm=10, relief_mm=0.5), proc)
    assert (p.base_mm, p.relief_mm) == pytest.approx((10.0, 0.6))
    assert notes == ["Relevo ajustado à camada de 0.2 mm: 0.5 → 0.6 mm (3 camadas)."]
    assert pipeline.fit_heights(Params(base_mm=2, relief_mm=1), proc)[1] == []
    assert pipeline.fit_heights(Params(base_mm=2, relief_mm=0.25), proc)[1] == [
        "Relevo ajustado à camada de 0.2 mm: 0.25 → 0.2 mm (1 camada)."]


@pytest.mark.parametrize("proc", [{}, {"layer_height": "0.2"},
                                  {"layer_height": "x", "initial_layer_print_height": "0.2"}])
def test_fit_heights_without_layer_keeps_typed_values(proc):
    p = Params(base_mm=1.1, relief_mm=0.5)
    assert pipeline.fit_heights(p, proc) == (p, [])


def _mesh_heights(stls):
    meshes = [trimesh.load(s) for s in stls]
    return [(round(m.bounds[0][2], 4), round(m.bounds[1][2], 4)) for m in meshes]


def _db(tmp_path, layer="0.2"):
    preset_db(tmp_path, "machine", BED)
    return preset_db(tmp_path, "process", {"name": "P", "instantiation": "true", "layer_height": layer,
                                           "initial_layer_print_height": layer})


def test_export_builds_rounded_heights_and_warns(tmp_path, monkeypatch):
    db = _db(tmp_path)
    monkeypatch.setattr(bambu, "export_project", lambda *a, **k: None)
    p = Params(width_mm=60, base_mm=1.1, relief_mm=0.5)
    an = segment.analyze(synthetic(), p)
    res = pipeline.export(an, an.palette, p, str(tmp_path / "o"), "t", pipeline.BambuChoice("exe", "M", "P", "F"), db)
    hs = _mesh_heights(res.stls)
    assert hs[0] == (0.0, 1.2) and all(h == (1.2, 1.8) for h in hs[1:])
    assert "Base ajustada à camada de 0.2 mm: 1.1 → 1.2 mm (6 camadas)." in res.warnings
    assert "Relevo ajustado à camada de 0.2 mm: 0.5 → 0.6 mm (3 camadas)." in res.warnings
    assert (p.base_mm, p.relief_mm) == (1.1, 0.5), "the typed values are not changed"


def test_export_refuses_relief_under_half_a_layer_before_writing(tmp_path):
    db = _db(tmp_path, layer="0.48")
    p = Params(width_mm=60, relief_mm=0.2)
    an = segment.analyze(synthetic(), p)
    with pytest.raises(ValueError, match=r"Relevo de 0.2 mm é menor que meia camada \(0.48 mm\)"):
        pipeline.export(an, an.palette, p, str(tmp_path / "o"), "t", pipeline.BambuChoice("exe", "M", "P", "F"), db)
    assert os.listdir(tmp_path / "o") == []


def test_stl_only_export_keeps_typed_heights(tmp_path):
    p = Params(width_mm=60, base_mm=1.1, relief_mm=0.5)
    an = segment.analyze(synthetic(), p)
    res = pipeline.export(an, an.palette, p, str(tmp_path / "o"), "t")
    hs = _mesh_heights(res.stls)
    assert hs[0] == (0.0, 1.1) and all(h == (1.1, 1.6) for h in hs[1:])
    assert not any("camada" in w for w in res.warnings)


def _cli(tmp_path, monkeypatch, layer, relief):
    db = _db(tmp_path / "presets", layer)
    Image.fromarray(synthetic()).save(tmp_path / "t.png")
    monkeypatch.setattr(bambu, "find_exe", lambda: "exe")
    monkeypatch.setattr(bambu, "PresetDB", lambda *a, **k: db)
    monkeypatch.setattr(bambu, "export_project", lambda *a, **k: None)
    return cli.main([str(tmp_path / "t.png"), "--out", str(tmp_path / "o"), "--width", "60", "--relief", relief,
                     "--printer", "M", "--process", "P", "--filament", "P"])


def test_cli_prints_the_relief_adjustment(tmp_path, monkeypatch, capsys):
    preset_db(tmp_path / "presets", "filament", {"name": "P", "instantiation": "true"})
    assert _cli(tmp_path, monkeypatch, "0.2", "0.5") == 0
    out = capsys.readouterr().out
    assert "Aviso: Relevo ajustado à camada de 0.2 mm: 0.5 → 0.6 mm (3 camadas)." in out
    stls = [os.path.join(tmp_path / "o", f) for f in os.listdir(tmp_path / "o") if f.endswith(".stl")]
    assert sorted(_mesh_heights(stls))[-1] == (10.0, 10.6)


def test_cli_relief_under_half_a_layer_exits_1_without_traceback(tmp_path, monkeypatch, capsys):
    preset_db(tmp_path / "presets", "filament", {"name": "P", "instantiation": "true"})
    assert _cli(tmp_path, monkeypatch, "0.48", "0.2") == 1
    err = capsys.readouterr().err
    assert "Erro: Relevo de 0.2 mm é menor que meia camada" in err and "Traceback" not in err
