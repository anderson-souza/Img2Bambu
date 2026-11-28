# Review: camadas-e-mesa

Reviewed: commits 271692e..3a655e6 (everything after c4f8f0c) plus the uncommitted change to `plan.md`, which only adds the "Review: sent at 3a655e6" line. Reviewer did not change code, commit, or touch real settings.

## Verdict

**Mostly done, with one real problem.** All 21 criteria are implemented, and the real Bambu Studio 2.9.1 CLI confirms the core behaviour: printed heights, the warnings, the five plate names and their bed temperatures, the PETG error and the A1 mini refusal. One problem (P1 below) lets the window show heights that the generated files do not have. The other findings are low severity.

## How it was checked

- Tests: `XDG_CONFIG_HOME=<scratch> timeout 900 python -m pytest -m "not slow"`: 575 passed. `python -m ruff check .`: clean.
- Real CLI (Flatpak 2.9.1). The image was a synthetic 3-color PNG (`tests/test_core.synthetic`), output went under `~/.cache/i2b-review`, and each 3MF was sliced again with `--slice 0` to read `curr_bed_type`, `M190` and `; Z_HEIGHT:`.
- GUI: headless `tests/gui_smoke.py`, plus offscreen scripts using the real presets. Each script used a **throwaway QSettings ini** (`w.settings = QSettings(<scratch>.ini, IniFormat)`) and a scratch `XDG_CONFIG_HOME`, with `QMessageBox` stubbed. Nothing was stubbed in the pipeline for the GUI runs except the missing executable in P1. There are no captures for this feature, so screens were judged against the criteria only, at 1300×820.

## Request, sentence by sentence

- "faça a leitura do documento … executar as tarefas em P1": P1 has items 4, 5, 6 and 7. The user's answer narrowed the scope to 4 + 7, with 5 and 6 as later features. The plan follows that and lists 5 and 6 under Out of scope. **OK.**
- "Arredonda e mostra": the field keeps the typed value, the model uses the rounded value (base = first layer + k layers), the label shows "= 0,6 mm, 3 camadas", the 3D preview is rounded, and the log warns. **OK**, except the no-executable case in P1.
- "1 camada, abaixo bloqueia": a relief that rounds to 0 layers raises `ValueError`, the CLI exits 1, the GUI label shows a warning and Generate shows a dialog. **OK.**
- "Sem Bambu Studio: usa o valor digitado": true for the files. **Not true for what the GUI shows** when presets are installed but there is no executable (P1).
- "Filamento sem temperatura → erro, projeto gravado": **OK.** PETG + Cool Plate gives the `Erro:` line, the 3MF is written and the CLI exits 1.
- "Nomes do Bambu Studio; CLI aceita os mesmos com --plate": **OK.**
- Source item 4, "mostrar '1,0 mm = 5 camadas'": shown in the format the user approved, "= 1 mm, 5 camadas". Item 4's open point "validar LIMITS na CLI" was already done in #19 (argparse shows `--relief 0.2-10`). Item 7 (selector, per-printer default, `.i2b`, preferences): **OK.**

## Real-CLI evidence

| Case | Result |
| --- | --- |
| A1, `0.20mm Standard`, `--relief 0.5 --check` | `Aviso: Relevo ajustado à camada de 0.2 mm: 0.5 → 0.6 mm (3 camadas).`, exit 0. `curr_bed_type = Textured PEI Plate`, `M190 S65`, 53 layers, last Z 10.6 (criteria 6, 13, 15) |
| `--plate` Cool / Engineering / High Temp / Supertack (PLA Basic) | `curr_bed_type` written. `M190` S35 / S55 / S65 / S45, matching `cool/eng/hot/supertack_plate_temp`. All four sliced with return code 0 |
| A1 0.8, `0.24mm Fine` (first layer 0.4), base 1.1, relief 0.3 | Warnings 1.1 → 1.12 (4 layers) and 0.3 → 0.24. Gcode Z: 0.4, 0.64, 0.88, 1.12, 1.36, exactly the rounded values |
| A1 0.8, `0.48mm Draft`, relief 0.2 | `Erro: Relevo de 0.2 mm é menor que meia camada (0.48 mm): …`, exit 1, no traceback, output folder empty (criterion 3) |
| PETG Basic + `--plate "Cool Plate"` | `Erro: O filamento Bambu PETG Basic @BBL A1 não tem temperatura para a mesa Cool Plate: …`, exit 1, `t.3mf` exists (criterion 14) |
| A1 mini + `--plate "Cool Plate"` | exit 2, `mesa não aceita por Bambu Lab A1 mini 0.4 nozzle: Cool Plate. Opções: High Temp Plate, Textured PEI Plate, Supertack Plate` (criterion 16) |
| A1 mini, no `--plate` | `Textured PEI Plate`, `M190 S65` |

GUI (offscreen, real presets): the labels showed "= 1,2 mm, 6 camadas | = 0,6 mm, 3 camadas", then "= 0,88 mm, 2 camadas | ⚠ menos de meia camada" with `0.48mm Draft`, and the 3D panel showed the criterion 3 message. The plate list is 5 entries on the A1 and 3 on the A1 mini, default Textured PEI, with "Mesa:" below "Filamento:" (screenshots `~/.cache/i2b-review/half.png` and `plate.png`). With the 3D tab open, switching the process to `0.28mm Extra Draft` rebuilt the preview right away (top 10.6 → 10.56). After a real Generate, the log showed `⚠ Relevo ajustado à camada de 0.2 mm: 0.5 → 0.6 mm (3 camadas).`

## Problems

### P1 (medium): with presets but no executable, the window shows heights the files do not have

- **Where:** `MainWindow.process_preset` / `fitted_params` / `update_layers` (`img2bambu/gui/main_window.py`) round whenever `self.db.ok` and a process is selected. `pipeline.export` rounds only when `choice and choice.exe`, and `generate` builds `choice` only when the executable file exists.
- **Evidence:** offscreen GUI with the real presets, `ed_exe` cleared, base 1.1, relief 0.5, width 60. The labels read "= 1,2 mm, 6 camadas | = 0,6 mm, 3 camadas" and the 3D panel read "60.0 × 60.0 × 1.8 mm". But Generate wrote `t_1_Base` z 0–1.1 and the color parts z 1.1–1.6, and logged only "Projeto Bambu não gerado …". The user sees 1,8 mm and gets 1,6 mm.
- **Why it matters:** the plan's Problem section says "o modelo e a prévia 3D já saem com essa altura". Criterion 5 and the "Sem Bambu Studio → valor digitado" answer say the typed value is used in this case. Criterion 8's parenthetical "(sem Bambu Studio ou presets)" assumes that no executable also means no process, which is false when presets exist. This happens when the executable path is empty or wrong, or when Bambu Studio is uninstalled but its presets remain in `%APPDATA%`/`~/.config`.
- **No test covers it:** `test_no_process_leaves_labels_empty` only covers "no presets at all".
- **Fix direction (for the fix pass):** the GUI should use the same condition as the pipeline (a usable executable) before rounding labels and the preview. The other option is for the pipeline to round whenever a process preset is known. Which rule wins is a product call; the user's answer points to the first.

### P2 (low): a criterion 10 branch has no test

- `process_changed` rebuilds immediately when the 3D tab is open, and otherwise sets `dirty3d`. Both tests (`test_process_change_relabels…` and `test_3d_preview_uses_rounded_heights_and_follows_process`) change the process **before** opening the 3D tab or while on another tab. If the immediate `run_model()` branch were deleted, every test would still pass. The behaviour itself works (checked by hand above).

### P3 (low): the warning says "(1 camadas)"

- `pipeline.fit_heights` always writes "camadas". The real CLI printed `0.2 → 0.4 mm (1 camadas)` and `0.3 → 0.24 mm (1 camadas)`, and the same text reaches the GUI log. The GUI label handles the singular ("1 camada"). This matches the spec's literal `(<n> camadas)` template, so it is a wording slip, not a deviation from the spec.

### P4 (low, existing behaviour): the 3D total is shown with one decimal

- Criterion 10 says the total in `describe` SHALL be the rounded height. It is: the meshes top out at 10.56. But `describe` prints "10.6 mm", so on processes like 0.28 the total next to the preview does not match the "0,56" a user would work out from the labels. The format predates this feature.

## Tests against each rule ("would it fail if the rule were wrong?")

| Criterion | Test | Would fail? |
| --- | --- | --- |
| 1 base rounding, ties up, first layer | `test_base_is_first_layer_plus_nearest_whole_layers` (10, 1.1 tie, first 0.3 tie, 0.05 → floor at 1 layer) | Yes |
| 2 relief rounding incl. 0.3/0.2 float tie | `test_relief_is_nearest_whole_layers_ties_up` | Yes |
| 3 0 layers → ValueError, nothing written | `test_export_refuses_relief_under_half_a_layer_before_writing` (also checks folder empty) | Yes |
| 4 warning only when changed | `test_fit_heights_warns_only_what_changed`, `test_export_builds_rounded_heights_and_warns` (checks mesh z) | Yes |
| 5 no choice → typed | `test_stl_only_export_keeps_typed_heights`, `test_fit_heights_without_layer_keeps_typed_values` | Yes for the pipeline. The GUI side is untested (P1) |
| 6 CLI warning line, STL 10.6, exit 1 no traceback | `test_cli_prints_the_relief_adjustment`, `test_cli_relief_under_half_a_layer_exits_1_without_traceback` (fake presets, Bambu export stubbed) | Yes. The real process was confirmed by hand |
| 7 labels, comma, ≤2 decimals, singular | `test_labels_show_printed_height_and_layers`, `…process_change_relabels…` (10,08) | Yes |
| 8 no process → empty | `test_no_process_leaves_labels_empty` | Yes for no presets. Presets without an executable are not covered (P1) |
| 9 warning label + Generate dialog | `…relief_under_half_a_layer_warns`, `test_generate_with_relief_under_half_a_layer_shows_the_error` | Yes |
| 10 3D rebuilt with rounded heights | `test_3d_preview_uses_rounded_heights_and_follows_process` | Yes for the deferred path and `describe`. The immediate path is untested (P2) |
| 11 undo restores label | `test_undo_restores_the_label` (undo sets the value with signals blocked, so the label only follows through the explicit call) | Yes |
| 12 plates per model, alias, default fallback | `test_plates_come_from_the_printer_model` (6 cases), `test_real_printers_plates` (ran: presets installed) | Yes |
| 13 `curr_bed_type` + gcode temp | `test_patch_project_writes_the_plate`. The gcode `M190 S65` part has no automated test; confirmed by hand above | Yes for the config. Gcode by hand only |
| 14 temp 0 → error, project kept; missing temp ≠ error | `test_filament_without_temperature_for_the_plate_is_an_error` (4 cases) | Yes |
| 15 CLI default plate | `test_cli_uses_the_printer_default_plate` | Yes |
| 16 CLI refuses, exit 2, message | `test_cli_refuses_a_plate_the_printer_does_not_accept` | Yes |
| 17 pipeline refuses before writing | `test_plate_the_printer_refuses_stops_before_writing` | Yes |
| 18 selector lists, default, kept when accepted | `test_printer_lists_its_plates_with_the_default`, `test_plate_is_kept_when_the_new_printer_accepts_it` | Yes |
| 19 Generate sends + QSettings restore | `test_generate_sends_and_remembers_the_plate` (restore is tested by calling `machine_changed(restore=True)`, which is what `load_presets` calls) | Yes |
| 20 `.i2b` round trip, old file, refused plate | `test_plate_marks_the_project_unsaved_and_survives_reopening`, `test_old_file_without_plate_gets_the_printer_default`, `test_plate_the_printer_refuses_falls_back_and_warns` | Yes |
| 21 title unsaved | in `test_plate_marks_the_project_unsaved…` | Yes |

## Notes (not problems)

- Every pipeline message uses a decimal point ("0.2 mm") while the GUI fields use a comma. The spec fixes the CLI line with points, so this is consistent with the spec.
- A relief of 0.2 on a 0.4 layer is a tie, so it rounds up to 0.4 (double the request), as criterion 2 specifies.
- With no presets installed, a reopened project lists "Mesa: '…' → mantido no projeto" in the "presets missing" warning. This is consistent with criterion 20's "avisar como hoje".
