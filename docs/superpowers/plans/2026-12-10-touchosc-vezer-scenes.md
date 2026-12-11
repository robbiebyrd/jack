# TouchOSC Vezer Scene Toggles Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add rows of Vezer scene toggles to the generated TouchOSC layout, sent over TouchOSC connection 2 only, with Jack's messages pinned to connection 1.

**Architecture:** Everything lives in the layout generator `tools/touchosc_layout.py` and its tests; Jack's runtime is untouched. The scene list is a new data file `touchosc/scenes.toml`, loaded with `tomllib` like `poses.toml`. `build_layout` gains a `scenes` argument and a `vezer` block of toggle rows under the motor columns.

**Tech Stack:** Python 3.11+, `py2tosc` (`ui.osc`, `ButtonType.TOGGLE_PRESS`, `Conversion.INTEGER`), `tomllib`, pytest.

**Spec:** `docs/superpowers/specs/2026-12-10-touchosc-vezer-scenes-design.md`

## Global Constraints

- Work on `main`, one commit per task with `git commit -- <paths>`; never push. Check `git status` for other sessions' changes before each commit.
- TDD: write the test, see it fail, then implement. `.venv/bin/pytest -q -W error tests/test_touchosc_layout.py` must be pristine; `.venv/bin/ruff check .` clean.
- Connection masks are ten characters wide: `JACK_CONNECTION = "1000000000"`, `VEZER_CONNECTION = "0100000000"`.
- Scene address: `/vezer/<scene>/play`, one argument, the button's `x` with `Conversion.INTEGER` (so 1 then 0). Button type `TOGGLE_PRESS`. `receive=False`.
- Five toggles per row; the last row pads with `_spacer` controls so buttons line up.
- `touchosc/jack.tosc` is regenerated and committed; `test_the_repo_layout_file_is_up_to_date` must pass against it.
- Match the existing helpers' style (`_press_button`, `_indicator`, `ui.labelled(..., size=16)`).

## Review Focus

1. A scene name containing an OSC-reserved character (space, `#`, `*`, `,`, `/`, `?`, `[`, `]`, `{`, `}`) would make an address Vezer can't match or that matches several. `load_scenes` rejects it (Task 2).
2. A duplicate scene name would make two toggles on one address that fight each other. `load_scenes` rejects it (Task 2).
3. An empty `scenes` list, or one holding non-strings, is a broken file, not a layout. `load_scenes` rejects it (Task 2).
4. A scene count that isn't a multiple of five must still produce a valid, warning-free layout. Tested with 9, 5 and 1 scenes (Task 3).
5. Once connection 2 exists, any Jack message left on "all connections" would reach Vezer. Every Jack message is asserted to be on `JACK_CONNECTION` (Task 1), and every Vezer message on `VEZER_CONNECTION` (Task 3).

---

### Task 1: Pin Jack's messages to connection 1

**Files:**
- Modify: `tools/touchosc_layout.py` (constants near the colours; every `ui.osc(...)` call)
- Test: `tests/test_touchosc_layout.py`

**Interfaces:**
- Produces: `JACK_CONNECTION = "1000000000"` and `VEZER_CONNECTION = "0100000000"` module constants in `tools/touchosc_layout.py`.

- [ ] **Step 1: Write the failing test**

```python
from tools.touchosc_layout import JACK_CONNECTION, build_layout


def test_jack_messages_use_connection_one_only():
    doc = build_layout(PROFILES, PORT)
    jack = [(a, m.connections) for a, m, _ in bindings(doc) if a.startswith("/jack/")]
    assert jack
    assert {connections for _, connections in jack} == {JACK_CONNECTION}
```

- [ ] **Step 2: Run it to verify it fails**

Run: `.venv/bin/pytest -q -W error tests/test_touchosc_layout.py::test_jack_messages_use_connection_one_only`
Expected: FAIL with `ImportError: cannot import name 'JACK_CONNECTION'`

- [ ] **Step 3: Add the constants and pass `connections=JACK_CONNECTION` to every existing `ui.osc(...)` call**

Seven call sites: the fader, `_press_button`, `_mouth_mode_toggle`, `_indicator`, `_readout`, and any others `rg -n 'ui.osc' tools/touchosc_layout.py` finds. Add a one-line comment on the constants saying connection 1 is Jack (10.10.0.54:9000) and connection 2 is Vezer (127.0.0.1:9006), set in TouchOSC, not in the file.

- [ ] **Step 4: Run the layout tests**

Run: `.venv/bin/pytest -q -W error tests/test_touchosc_layout.py`
Expected: all pass except `test_the_repo_layout_file_is_up_to_date`, which only compares addresses and so still passes. (The committed `.tosc` is regenerated in Task 3.)

- [ ] **Step 5: Commit**

```bash
git commit -m "TouchOSC layout sends Jack's messages on connection 1 only" -- tools/touchosc_layout.py tests/test_touchosc_layout.py
```

---

### Task 2: `touchosc/scenes.toml` and `load_scenes`

**Files:**
- Create: `touchosc/scenes.toml`
- Modify: `tools/touchosc_layout.py`
- Test: `tests/test_touchosc_layout.py`

**Interfaces:**
- Produces: `DEFAULT_SCENES: Path` (`<repo>/touchosc/scenes.toml`) and `load_scenes(path: Path) -> tuple[str, ...]`, raising `ValueError` with a message naming the problem.

- [ ] **Step 1: Write the data file**

```toml
# Vezer compositions the TouchOSC layout gets a toggle for, in button order.
# Each toggle sends /vezer/<scene>/play 1 (start) then 0 (stop) on TouchOSC connection 2.
[vezer]
scenes = [
    "beginningtolook",
    "rockinaround",
    "townmeeting",
    "jackslament",
    "whatsthis",
    "somethingsupwithjack",
    "merrychristmas",
    "hollyjolly",
    "thechristmassong",
]
```

- [ ] **Step 2: Write the failing tests**

```python
import pytest

from tools.touchosc_layout import DEFAULT_SCENES, load_scenes


def write_scenes(tmp_path, body):
    path = tmp_path / "scenes.toml"
    path.write_text(body)
    return path


def test_load_scenes_reads_the_vezer_list_in_order(tmp_path):
    path = write_scenes(tmp_path, '[vezer]\nscenes = ["b", "a"]\n')
    assert load_scenes(path) == ("b", "a")


def test_the_repo_scenes_file_loads():
    assert len(load_scenes(DEFAULT_SCENES)) == 9


@pytest.mark.parametrize(
    "body, problem",
    [
        ("[vezer]\nscenes = []\n", "no scenes"),
        ("[vezer]\nscenes = [1]\n", "must be strings"),
        ('[vezer]\nscenes = ["a", "a"]\n', "duplicate"),
        ('[vezer]\nscenes = ["a b"]\n', "reserved"),
        ('[vezer]\nscenes = ["a/b"]\n', "reserved"),
        ("[other]\nscenes = ['a']\n", "no scenes"),
    ],
)
def test_load_scenes_rejects_bad_files(tmp_path, body, problem):
    with pytest.raises(ValueError, match=problem):
        load_scenes(write_scenes(tmp_path, body))
```

- [ ] **Step 3: Run them to verify they fail**

Run: `.venv/bin/pytest -q -W error tests/test_touchosc_layout.py -k load_scenes`
Expected: FAIL with `ImportError: cannot import name 'DEFAULT_SCENES'`

- [ ] **Step 4: Implement `load_scenes(path: Path) -> tuple[str, ...]` and `DEFAULT_SCENES` in `tools/touchosc_layout.py`**

Read with `tomllib.load`; take `data.get("vezer", {}).get("scenes", [])`. Raise `ValueError` for: an empty list ("… has no scenes"), a non-string entry ("scene names must be strings"), a repeated name ("duplicate scene …"), or a name containing any of the OSC-reserved characters `" #*,/?[]{}"` ("… contains an OSC-reserved character"). Define `OSC_RESERVED = frozenset(" #*,/?[]{}")` beside the connection constants.

- [ ] **Step 5: Run the tests**

Run: `.venv/bin/pytest -q -W error tests/test_touchosc_layout.py`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git commit -m "Vezer scenes for the TouchOSC layout live in touchosc/scenes.toml" -- touchosc/scenes.toml tools/touchosc_layout.py tests/test_touchosc_layout.py
```

---

### Task 3: Vezer toggle rows, regenerated layout, docs

**Files:**
- Modify: `tools/touchosc_layout.py` (`build_layout`, `main`, module docstring)
- Modify: `tests/test_touchosc_layout.py` (every `build_layout(PROFILES, PORT)` call gains `SCENES`)
- Modify: `touchosc/jack.tosc` (regenerated)
- Modify: `README.md` "### TouchOSC" section; `SPEC.md` "### TouchOSC support" section

**Interfaces:**
- Consumes: `VEZER_CONNECTION`, `load_scenes`, `DEFAULT_SCENES` from Tasks 1 and 2.
- Produces: `build_layout(profiles: Mapping[str, MotorProfile], receive_port: int, scenes: Sequence[str]) -> py2tosc.Document`; `SCENES_PER_ROW = 5`; `main` option `--scenes PATH` defaulting to `DEFAULT_SCENES`.

- [ ] **Step 1: Write the failing tests**

Add `SCENES = ("beginningtolook", "rockinaround", "townmeeting", "jackslament", "whatsthis", "somethingsupwithjack", "merrychristmas", "hollyjolly", "thechristmassong")` to the test module and pass it as the third argument in every existing `build_layout(PROFILES, PORT)` call, including `test_the_repo_layout_file_is_up_to_date`, which uses `load_scenes(DEFAULT_SCENES)` instead so it tracks the repo file. Then:

```python
from py2tosc.enums import ButtonType
from tools.touchosc_layout import VEZER_CONNECTION


def vezer_bindings(doc):
    return [(a, m, c) for a, m, c in bindings(doc) if a.startswith("/vezer/")]


def test_every_scene_has_a_play_toggle_sending_an_integer_on_connection_two():
    doc = build_layout(PROFILES, PORT, SCENES)
    assert {a for a, _, _ in vezer_bindings(doc)} == {f"/vezer/{scene}/play" for scene in SCENES}
    for _, message, control in vezer_bindings(doc):
        [argument] = message.arguments
        assert (argument.type, argument.value, argument.conversion) == (PartialType.VALUE, "x", Conversion.INTEGER)
        assert (message.send, message.receive, message.connections) == (True, False, VEZER_CONNECTION)
        assert control.get("buttonType") == ButtonType.TOGGLE_PRESS


def test_vezer_toggles_sit_below_the_motors_in_rows_of_five():
    doc = build_layout(PROFILES, PORT, SCENES)
    [vezer] = [c for c in doc.walk() if c.get("name") == "vezer"]
    [motors] = [c for c in doc.walk() if c.get("name") == "motors"]
    assert vezer.frame.y >= motors.frame.y + motors.frame.h
    rows = [c for c in vezer.children if c.get("name", "").startswith("vezer_row_")]
    assert [len([b for b in row.walk() if b.control_type.value == "BUTTON"]) for row in rows] == [5, 4]


@pytest.mark.parametrize("count", [1, 5, 9])
def test_any_scene_count_gives_a_valid_layout(count):
    assert build_layout(PROFILES, PORT, SCENES[:count]).validate() == []
```

- [ ] **Step 2: Run them to verify they fail**

Run: `.venv/bin/pytest -q -W error tests/test_touchosc_layout.py`
Expected: FAIL with `TypeError: build_layout() takes 2 positional arguments but 3 were given` (and the ImportError for `VEZER_CONNECTION` if Task 1 didn't export it).

- [ ] **Step 3: Implement the Vezer block**

In `tools/touchosc_layout.py`:
- `SCENES_PER_ROW = 5`.
- `_scene_toggle(scene: str) -> py2tosc.Control`: `py2tosc.button(name=f"vezer_{_slug(scene)}", color=<a colour not used by a motor, e.g. a teal>, button_type=ButtonType.TOGGLE_PRESS, messages=[ui.osc(f"/vezer/{scene}/play", args=[ui.value("x", conversion=Conversion.INTEGER)], receive=False, connections=VEZER_CONNECTION)])`, wrapped in `ui.labelled(..., scene, size=16)`.
- `_vezer_rows(scenes: Sequence[str]) -> list[py2tosc.Control]`: chunk into `SCENES_PER_ROW`, each chunk a `ui.row(*toggles, *spacers, gap=8, name=f"vezer_row_{n}")` padded with `_spacer(f"vezer_spare_{n}_{i}")` to five slots.
- `build_layout(profiles, receive_port, scenes)`: `vezer = ui.column(*_vezer_rows(scenes), gap=8, name="vezer")`; root becomes `ui.column(header, motors, vezer, sizes=(1, 7, len(rows)), gap=12, pad=12, frame=FRAME, name="jack")`.
- `main`: `parser.add_argument("--scenes", type=Path, default=DEFAULT_SCENES, help="TOML file listing Vezer scenes")`; load with `load_scenes(args.scenes)` and pass to `build_layout`; a `ValueError` becomes `parser.error(str(error))`. Update the module docstring's usage lines and the "Wrote …" print to mention the scene count.

- [ ] **Step 4: Run the tests and lint**

Run: `.venv/bin/pytest -q -W error tests/test_touchosc_layout.py && .venv/bin/ruff check .`
Expected: all pass except `test_the_repo_layout_file_is_up_to_date` (stale file); ruff clean.

- [ ] **Step 5: Regenerate the committed layout**

Run: `.venv/bin/python -m tools.touchosc_layout`
Expected: `Wrote …/touchosc/jack.tosc (receive port 21601, 9 scenes)` or similar. Then `.venv/bin/pytest -q -W error tests/test_touchosc_layout.py` passes in full.

- [ ] **Step 6: Document**

README "### TouchOSC": in the "It has:" list add "two rows of Vezer scene toggles (`/vezer/<scene>/play`, 1 to start, 0 to stop), read from `touchosc/scenes.toml`". Replace the single connection sentence with connection 1 (Jack: host `10.10.0.54`, send port `9000`, receive port `21601`) and connection 2 (Vezer: host `127.0.0.1`, send port `9006`), and say the layout pins Jack's controls to connection 1 and Vezer's to connection 2, so neither sees the other's traffic. Mention regenerating after editing `scenes.toml`, and the `--scenes` flag.

SPEC.md "### TouchOSC support": add item 6, "Vezer scene toggles (Boss, 2026-12-10)": the generated layout carries toggles for the scenes in `touchosc/scenes.toml`, each sending `/vezer/<scene>/play` int 1/0 on TouchOSC connection 2 (127.0.0.1:9006); all Jack messages are on connection 1. Jack never receives these; no Vezer feedback is wired in.

- [ ] **Step 7: Full test run and commit**

Run: `.venv/bin/pytest -q -W error && .venv/bin/ruff check .`
Expected: all pass, pristine output.

```bash
git status --short   # only the files below should be changed
git commit -m "TouchOSC layout gets Vezer scene toggles on connection 2" -- tools/touchosc_layout.py tests/test_touchosc_layout.py touchosc/jack.tosc README.md SPEC.md
```
