# TouchOSC: Vezer scene toggles (design, 2026-12-10)

## Intent

Boss runs the show's cues in Vezer on the Mac and controls Jack from the generated TouchOSC panel
(`touchosc/jack.tosc`). Both should be driven from the one panel, so the panel gains a Vezer
section: one toggle per scene that starts (1) or stops (0) that Vezer composition.

## Goals

- Rows of momentary buttons under the motor columns, one per scene then STOP ALL, five per row.
- A scene press sends `/vezer/stopcomps` (no arguments) and then `/vezer/<scene>/play` with
  integer 1; the release sends nothing. STOP ALL sends `/vezer/stopcomps` alone.
- Revised during execution (Boss): the first cut used toggles (1 on, 0 off). Boss then asked for
  `stopcomps` ahead of every play, which left the previous scene's toggle lit after it had been
  stopped. Boss chose momentary buttons plus STOP ALL over documenting that quirk or building a
  radio group with TouchOSC local messages (unverifiable here, risk of stray `play 0`).
- Those messages go to Vezer only: TouchOSC connection 2, which Boss sets to host `127.0.0.1`,
  send port `9006` (Vezer runs on the same Mac as TouchOSC).
- Jack's existing messages go to Jack only: connection 1 (today `10.10.0.54:9000`). Today every
  message is marked "all connections", which would leak each side's traffic to the other once a
  second connection exists.
- Scene names live in `touchosc/scenes.toml`, read by the generator the way motors and poses are
  read from `poses.toml`. Initial scenes: beginningtolook, rockinaround, townmeeting,
  jackslament, whatsthis, somethingsupwithjack, merrychristmas, hollyjolly, thechristmassong.

## Non-goals

- No Jack-side code changes; Jack never sees these messages.
- No Vezer feedback into the buttons yet: a button lights only while pressed, so the panel doesn't
  show which scene is running. Vezer sends OSC feedback from 127.0.0.1 port 8000, so this can be
  added once its messages are known.

## Constraints

- The layout file stays generated: `python -m tools.touchosc_layout` must produce it from
  `poses.toml` and `scenes.toml`, and `test_the_repo_layout_file_is_up_to_date` keeps the
  committed `jack.tosc` in sync.
- `.tosc` files don't carry connection settings, so hosts and ports are TouchOSC configuration,
  documented in the README, not in `scenes.toml`.

## Approaches considered

1. **Scene list hardcoded in the generator**, like the header buttons. Simplest, but every new
   scene is a Python edit. Rejected by Boss.
2. **`touchosc/scenes.toml`** holding the list (chosen). One TOML array; the generator loads it
   with `tomllib` as `poses.py` does. Lives next to the generated layout because only the layout
   reads it.
3. **Scenes as CLI arguments.** Nothing committed records the show's scenes. Rejected.

## Design

- `touchosc/scenes.toml`: `[vezer]` table with `scenes = [ ... ]`, an array of strings. An
  empty or missing list is an error from the generator (a Vezer section with no buttons is a
  mistake, not a layout).
- `tools/touchosc_layout.py`:
  - `build_layout(profiles, receive_port, scenes)` adds a `vezer` block under `motors`: rows of
    five labelled toggle buttons (`py2tosc.button`, `ButtonType.TOGGLE_PRESS`, `receive=False`),
    message `ui.osc(f"/vezer/{scene}/play", args=[ui.value("x", conversion=INTEGER)],
    connections=VEZER_CONNECTION)`. The last row pads with spacers so buttons line up.
  - Constants `JACK_CONNECTION = "1000000000"` and `VEZER_CONNECTION = "0100000000"`; every
    existing `ui.osc(...)` gets `connections=JACK_CONNECTION`.
  - Root column sizes become `(1, 7, <rows>)` so each scene row matches the header's height.
  - `load_scenes(path)` reads the TOML; `main` reads `touchosc/scenes.toml` by default.
- Tests (`tests/test_touchosc_layout.py`): a `/vezer/<scene>/play` toggle per scene with an
  INTEGER `x` argument on connection 2 only; every Jack message on connection 1 only; the
  up-to-date test loads `scenes.toml` too; `load_scenes` rejects an empty list.
- Docs: README "TouchOSC" section gains the Vezer rows and connection 2 settings; SPEC.md's
  TouchOSC section gets a short note on the two connections and `scenes.toml`.
- Regenerate `touchosc/jack.tosc` and commit it with the rest.

## Left to the builder

Exact colour for the Vezer buttons, label sizes, and the row gap. Match the existing helpers.
