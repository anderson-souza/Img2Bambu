import json

import pytest
from test_gui_preview3d import calls, settle  # noqa: F401 — why: shared fixtures
from test_gui_project import PRINTERS, content, dialogs, img, make_win, open_img, preset_dir, save  # noqa: F401
from test_project import edit_json

from img2bambu import pipeline, project

ALL = ["Cool Plate", "Engineering Plate", "High Temp Plate", "Textured PEI Plate", "Supertack Plate"]
MINI = "M mini"
PLATE_PRINTERS = {**PRINTERS, MINI: (["P mini"], ["F mini"])}


@pytest.fixture
def win(make_win, monkeypatch):
    real = preset_dir

    def with_models(root, printers):
        out = real(root, printers)
        (root / "machine" / "model.json").write_text(json.dumps(
            {"name": "Mini model", "type": "machine_model", "default_bed_type": "Textured PEI Plate",
             "not_support_bed_type": "Cool Plate;Engineering Plate"}), encoding="utf-8")
        m = root / "machine" / f"{MINI}.json"
        m.write_text(json.dumps({**json.loads(m.read_text(encoding="utf-8")), "printer_model": "Mini model"}),
                     encoding="utf-8")
        return out
    monkeypatch.setattr("test_gui_project.preset_dir", with_models)
    return make_win(PLATE_PRINTERS)


def items(cb):
    return [cb.itemText(i) for i in range(cb.count())]


def test_printer_lists_its_plates_with_the_default(qapp, win):
    assert items(win.cb_plate) == ALL and win.cb_plate.currentText() == "Textured PEI Plate"
    win.cb_machine.setCurrentText(MINI)
    assert items(win.cb_plate) == ALL[2:] and win.cb_plate.currentText() == "Textured PEI Plate"


def test_plate_is_kept_when_the_new_printer_accepts_it(qapp, win):
    win.cb_plate.setCurrentText("Supertack Plate")
    win.cb_machine.setCurrentText(MINI)
    assert win.cb_plate.currentText() == "Supertack Plate"
    win.cb_machine.setCurrentText("M1")
    win.cb_plate.setCurrentText("Cool Plate")
    win.cb_machine.setCurrentText(MINI)
    assert win.cb_plate.currentText() == "Textured PEI Plate"


def test_generate_sends_and_remembers_the_plate(qapp, win, dialogs, img, tmp_path, monkeypatch):
    open_img(qapp, win, dialogs, img)
    exe = tmp_path / "exe"
    exe.write_text("")
    win.ed_exe.setText(str(exe))
    win.cb_plate.setCurrentText("High Temp Plate")
    sent = []
    monkeypatch.setattr(pipeline, "export", lambda *a, **k: sent.append(a[5]) or pipeline.Result(stls=[]))
    win.generate()
    settle(qapp, win)
    assert sent[0].plate == "High Temp Plate"
    assert win.settings.value("plate") == "High Temp Plate"
    win.cb_plate.setCurrentText("Cool Plate")
    win.machine_changed(win.cb_machine.currentText(), restore=True)
    assert win.cb_plate.currentText() == "High Temp Plate"


def test_plate_marks_the_project_unsaved_and_survives_reopening(qapp, win, dialogs, img, tmp_path):
    open_img(qapp, win, dialogs, img)
    path = tmp_path / "x.i2b"
    win.cb_plate.setCurrentText("Supertack Plate")
    save(win, dialogs, path)
    assert content(path)["presets"]["plate"] == "Supertack Plate"
    assert not win.windowTitle().startswith("x.i2b*")
    win.cb_plate.setCurrentText("Cool Plate")
    assert win.windowTitle().startswith("x.i2b*")
    _open(qapp, win, dialogs, path)
    assert win.cb_plate.currentText() == "Supertack Plate" and dialogs.shown == []


def _open(qapp, win, dialogs, path):
    dialogs.open_from = path
    win.project_path = None
    win.open_project()
    settle(qapp, win)


def test_old_file_without_plate_gets_the_printer_default(qapp, win, dialogs, img, tmp_path):
    open_img(qapp, win, dialogs, img)
    path = tmp_path / "x.i2b"
    save(win, dialogs, path)
    edit_json(path, ["presets"], {k: v for k, v in content(path)["presets"].items() if k != "plate"})
    assert project.load(str(path)).notes == []
    win.cb_plate.setCurrentText("Cool Plate")
    _open(qapp, win, dialogs, path)
    assert win.cb_plate.currentText() == "Textured PEI Plate" and dialogs.shown == []


def test_plate_the_printer_refuses_falls_back_and_warns(qapp, win, dialogs, img, tmp_path):
    open_img(qapp, win, dialogs, img)
    path = tmp_path / "x.i2b"
    save(win, dialogs, path)
    edit_json(path, ["presets"], {"machine": MINI, "process": "P mini", "filament": "F mini", "plate": "Cool Plate"})
    _open(qapp, win, dialogs, path)
    assert win.cb_plate.currentText() == "Textured PEI Plate"
    assert dialogs.shown == [("warning", "Este computador não tem estes presets do projeto:\n"
                                         "Mesa: 'Cool Plate' → 'Textured PEI Plate'")]
