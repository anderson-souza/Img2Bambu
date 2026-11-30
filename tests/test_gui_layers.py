import json

import pytest
from test_gui_preview3d import RealDB, load, settle

from img2bambu import bambu, pipeline
from img2bambu.gui.main_window import MainWindow


def _write(root, kind, d):
    (root / kind).mkdir(exist_ok=True)
    (root / kind / f"{d['name']}.json").write_text(json.dumps(d), encoding="utf-8")


@pytest.fixture
def win(qapp, monkeypatch, tmp_path):
    _write(tmp_path, "machine", {"name": "M", "instantiation": "true", "printable_height": "256",
                                 "printable_area": ["0x0", "256x0", "256x256", "0x256"],
                                 "default_print_profile": "P02"})
    for name, layer in (("P02", "0.2"), ("P048", "0.48")):
        _write(tmp_path, "process", {"name": name, "instantiation": "true", "compatible_printers": ["M"],
                                     "layer_height": layer, "initial_layer_print_height": layer})
    _write(tmp_path, "filament", {"name": "F", "instantiation": "true", "compatible_printers": ["M"]})
    monkeypatch.setattr(bambu, "PresetDB", lambda: RealDB(root=str(tmp_path)))
    w = MainWindow()
    w.settings.setValue = lambda *a: None
    exe = tmp_path / "exe"
    exe.write_text("")
    w.ed_exe.setText(str(exe))      # why: without an executable the export writes only STLs and rounds nothing
    settle(qapp, w)
    yield w
    w.close()
    w.deleteLater()


def test_labels_show_printed_height_and_layers(qapp, win):
    assert win.cb_process.currentText() == "P02"
    win.sp_base.setValue(1.1)
    win.sp_relief.setValue(0.5)
    assert win.lbl_base_layers.text() == "= 1,2 mm, 6 camadas"
    assert win.lbl_relief_layers.text() == "= 0,6 mm, 3 camadas"
    win.sp_relief.setValue(1.0)
    assert win.lbl_relief_layers.text() == "= 1 mm, 5 camadas"
    win.sp_relief.setValue(0.25)
    assert win.lbl_relief_layers.text() == "= 0,2 mm, 1 camada"
    settle(qapp, win)


def test_process_change_relabels_and_relief_under_half_a_layer_warns(qapp, win):
    win.sp_relief.setValue(0.2)
    win.cb_process.setCurrentText("P048")
    assert win.lbl_relief_layers.text() == "⚠ menos de meia camada"
    assert win.lbl_base_layers.text() == "= 10,08 mm, 21 camadas"
    load(qapp, win)
    win.tabs.setCurrentWidget(win.view3d)
    settle(qapp, win)
    assert win.view3d.part_count() == 0
    assert win.view3d.info_text().startswith("Relevo de 0.2 mm é menor que meia camada")


def test_no_process_leaves_labels_empty(qapp, monkeypatch, tmp_path):
    monkeypatch.setattr(bambu, "PresetDB", lambda: RealDB(root=str(tmp_path)))
    w = MainWindow()
    settle(qapp, w)
    w.sp_relief.setValue(0.5)
    assert (w.lbl_base_layers.text(), w.lbl_relief_layers.text()) == ("", "")
    w.close()
    w.deleteLater()


def test_3d_preview_uses_rounded_heights_and_follows_process(qapp, win):
    win.sp_base.setValue(2.0)
    win.sp_relief.setValue(0.5)
    load(qapp, win)
    win.tabs.setCurrentWidget(win.view3d)
    settle(qapp, win)
    assert "× 2.6 mm — 3 partes" in win.view3d.info_text()
    assert max(m.hi[2] for m in win.view3d.meshes) == pytest.approx(2.6)
    win.tabs.setCurrentWidget(win.view_prev)
    win.sp_relief.setValue(0.7)
    win.cb_process.setCurrentText("P048")
    settle(qapp, win)
    assert win.dirty3d is True
    win.tabs.setCurrentWidget(win.view3d)
    settle(qapp, win)
    assert max(m.hi[2] for m in win.view3d.meshes) == pytest.approx(1.92 + 0.48)


def test_generate_with_relief_under_half_a_layer_shows_the_error(qapp, win, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QMessageBox
    shown = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: shown.append(a[2]))
    exe = tmp_path / "exe"
    exe.write_text("")
    load(qapp, win)
    win.ed_exe.setText(str(exe))
    win.cb_process.setCurrentText("P048")
    win.sp_relief.setValue(0.2)
    win.ed_out.setText(str(tmp_path / "o"))
    win.ed_name.setText("t")
    win.generate()
    settle(qapp, win)
    assert shown and "menor que meia camada" in shown[0]


def test_undo_restores_the_label(qapp, win):
    load(qapp, win)
    win.sp_relief.setValue(0.5)
    settle(qapp, win)
    assert win.lbl_relief_layers.text() == "= 0,6 mm, 3 camadas"
    win.undo()
    settle(qapp, win)
    assert win.sp_relief.value() == 1.0
    assert win.lbl_relief_layers.text() == "= 1 mm, 5 camadas"


def test_fitted_params_match_the_pipeline(win):
    win.sp_relief.setValue(0.3)
    p = win.fitted_params()
    assert p.relief_mm == pytest.approx(0.4)
    assert pipeline.fit_heights(win.read_params(), win.process_preset())[0] == p


def test_without_executable_window_follows_the_stl_only_export(qapp, win):
    win.sp_base.setValue(1.1)
    win.sp_relief.setValue(0.5)
    win.ed_exe.setText("")
    assert (win.lbl_base_layers.text(), win.lbl_relief_layers.text()) == ("", "")
    load(qapp, win)
    win.tabs.setCurrentWidget(win.view3d)
    settle(qapp, win)
    assert max(m.hi[2] for m in win.view3d.meshes) == pytest.approx(1.6)


def test_process_change_rebuilds_the_open_3d_tab_at_once(qapp, win):
    win.sp_base.setValue(2.0)
    win.sp_relief.setValue(0.5)
    load(qapp, win)
    win.tabs.setCurrentWidget(win.view3d)
    settle(qapp, win)
    win.cb_process.setCurrentText("P048")
    settle(qapp, win)
    assert win.dirty3d is False
    assert max(m.hi[2] for m in win.view3d.meshes) == pytest.approx(1.92 + 0.48)
