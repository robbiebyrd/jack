from pathlib import Path

import py2tosc
import pytest
from py2tosc.enums import ButtonType, Conversion, PartialType, TriggerCondition

from jack.show.motion.motors import motor_spec
from tests.profiles import PROFILES
from tools.touchosc_layout import DEFAULT_SCENES, JACK_CONNECTION, VEZER_CONNECTION, build_layout, load_scenes

PORT = 21601
SCENES = (
    "beginningtolook",
    "rockinaround",
    "townmeeting",
    "jackslament",
    "whatsthis",
    "somethingsupwithjack",
    "merrychristmas",
    "hollyjolly",
    "thechristmassong",
)


def address(message) -> str:
    return "".join(partial.value for partial in message.path)


def bindings(doc):
    """(address, message, control) for every OSC binding in the layout."""
    return [
        (address(message), message, control)
        for control in doc.walk()
        for message in control.messages
        if isinstance(message, py2tosc.OscMessage)
    ]


def sent(doc):
    return {addr for addr, message, _ in bindings(doc) if message.send}


def received(doc):
    return {addr for addr, message, _ in bindings(doc) if message.receive}


def test_the_layout_is_valid_with_no_warnings():
    assert build_layout(PROFILES, PORT, SCENES).validate() == []


def test_every_command_has_a_control():
    doc = build_layout(PROFILES, PORT, SCENES)
    expected = {"/jack/subscribe", "/jack/ping", "/jack/rest", "/jack/mouth/mode/show"}
    for motor, profile in PROFILES.items():
        expected |= {f"/jack/{motor}", f"/jack/{motor}/rest"}
        expected |= {f"/jack/{motor}/pose/{pose}" for pose in profile.poses}
    assert expected <= sent(doc)


def test_every_feedback_message_has_a_control():
    doc = build_layout(PROFILES, PORT, SCENES)
    expected = {"/jack/mumble", "/jack/mouth/mode/show"}
    for motor in PROFILES:
        expected |= {f"/jack/{motor}", f"/jack/{motor}/volts", f"/jack/{motor}/max_hold"}
    assert expected <= received(doc)


def test_subscribe_sends_the_receive_port_as_an_integer_on_press_only():
    doc = build_layout(PROFILES, PORT, SCENES)
    [(_, message, _)] = [b for b in bindings(doc) if b[0] == "/jack/subscribe"]
    [argument] = message.arguments
    assert (argument.type, argument.conversion, argument.value) == (PartialType.CONSTANT, Conversion.INTEGER, str(PORT))
    assert [trigger.condition for trigger in message.triggers] == [TriggerCondition.RISE]


def test_buttons_fire_on_press_only():
    """Momentary buttons send once, on press; toggles must send both their 1 and their 0, so they are exempt."""
    doc = build_layout(PROFILES, PORT, SCENES)
    button_addresses = [a for a, m, c in bindings(doc) if m.send and c.control_type.value == "BUTTON"
                        and c.get("buttonType") != ButtonType.TOGGLE_PRESS]
    assert button_addresses
    for addr, message, _control in bindings(doc):
        if addr in button_addresses and message.send:
            assert [t.condition for t in message.triggers] == [TriggerCondition.RISE], addr


def test_the_pivot_fader_is_centred_and_spans_minus_one_to_one():
    doc = build_layout(PROFILES, PORT, SCENES)
    [(_, message, control)] = [b for b in bindings(doc) if b[0] == "/jack/pivot"]
    [argument] = message.arguments
    assert (argument.scale_min, argument.scale_max) == (-1.0, 1.0)
    assert control.get("centered") is True


def test_the_mouth_mode_control_is_a_toggle():
    doc = build_layout(PROFILES, PORT, SCENES)
    [(_, _, control)] = [b for b in bindings(doc) if b[0] == "/jack/mouth/mode/show"]
    assert control.get("buttonType") == py2tosc.enums.ButtonType.TOGGLE_PRESS


def test_the_saved_file_loads_back(tmp_path):
    path = tmp_path / "jack.tosc"
    build_layout(PROFILES, PORT, SCENES).save(path)
    assert sent(py2tosc.load(path)) == sent(build_layout(PROFILES, PORT, SCENES))


def test_the_repo_layout_file_is_up_to_date():
    from jack.adapters.system.deployment import POSES_PATHS
    from jack.show.motion.poses import load_profiles

    repo_file = Path(__file__).resolve().parent.parent / "touchosc" / "jack.tosc"
    profiles = load_profiles([POSES_PATHS[0]], 12.0)
    assert sent(py2tosc.load(repo_file)) == sent(build_layout(profiles, PORT, load_scenes(DEFAULT_SCENES)))


def test_released_faders_snap_back_to_rest():
    """TouchOSC doesn't resend a fader held still, so release must send rest: 0 to Jack, the centre for two-sided."""
    doc = build_layout(PROFILES, PORT, SCENES)
    for motor in PROFILES:
        [fader] = [control for control in doc.walk() if control.get("name") == f"{motor}_fader"]
        rest = 0.5 if motor_spec(motor).two_sided else 0.0
        x = fader.value("x")
        assert (motor, x.default, x.default_pull) == (motor, rest, 100)


def test_jack_messages_use_connection_one_only():
    doc = build_layout(PROFILES, PORT, SCENES)
    jack = [(a, m.connections) for a, m, _ in bindings(doc) if a.startswith("/jack/")]
    assert jack
    assert {connections for _, connections in jack} == {JACK_CONNECTION}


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
        ('vezer = "x"\n', "must be a table"),
        ('[vezer]\nscenes = "abc"\n', "must be a list"),
        ('[vezer]\nscenes = [""]\n', "empty"),
        ('[vezer]\nscenes = ["caf\u00e9"]\n', "printable ASCII"),
        ('[vezer]\nscenes = ["a\\tb"]\n', "printable ASCII"),
        ("[vezer\nscenes = ['a']\n", "not valid TOML"),
    ],
)
def test_load_scenes_rejects_bad_files(tmp_path, body, problem):
    with pytest.raises(ValueError, match=problem):
        load_scenes(write_scenes(tmp_path, body))


def test_load_scenes_reports_a_missing_file_as_a_value_error(tmp_path):
    with pytest.raises(ValueError, match="cannot read"):
        load_scenes(tmp_path / "absent.toml")


def test_the_generator_reports_a_bad_scenes_file_as_a_usage_error(tmp_path, capsys):
    from tools.touchosc_layout import main

    with pytest.raises(SystemExit) as exit_info:
        main(["--scenes", str(tmp_path / "absent.toml"), "--out", str(tmp_path / "out.tosc")])
    assert exit_info.value.code == 2
    assert "cannot read" in capsys.readouterr().err
    assert not (tmp_path / "out.tosc").exists()


def vezer_bindings(doc):
    return [(a, m, c) for a, m, c in bindings(doc) if a.startswith("/vezer/")]


def scene_buttons(doc):
    """(control, [addresses in message order]) for every scene toggle."""
    plays = {c.get("name"): c for a, _, c in vezer_bindings(doc) if a.endswith("/play")}
    return [(control, [address(m) for m in control.messages]) for control in plays.values()]


def test_every_scene_has_a_toggle_that_sends_and_follows_play_on_connection_two():
    """Vezer reports /vezer/<scene>/play 1|0 to local port 8000, so the toggle both commands and shows the state."""
    doc = build_layout(PROFILES, PORT, SCENES)
    plays = [b for b in vezer_bindings(doc) if b[0].endswith("/play")]
    assert {a for a, _, _ in plays} == {f"/vezer/{scene}/play" for scene in SCENES}
    for _, message, control in plays:
        [argument] = message.arguments
        assert (argument.type, argument.value, argument.conversion) == (PartialType.VALUE, "x", Conversion.INTEGER)
        assert (message.send, message.receive, message.feedback) == (True, True, False)
        assert message.connections == VEZER_CONNECTION
        # Both the 1 and the 0 must go out, so the play message fires on any change, not just the rise.
        assert [t.condition for t in message.triggers] == [TriggerCondition.ANY]
        assert control.get("buttonType") == ButtonType.TOGGLE_PRESS


def test_each_scene_toggle_stops_every_composition_before_playing_its_own():
    """Vezer plays one composition at a time, so turning a scene on sends /vezer/stopcomps (no arguments) first."""
    doc = build_layout(PROFILES, PORT, SCENES)
    assert scene_buttons(doc)
    for control, addresses in scene_buttons(doc):
        assert len(addresses) == 2 and addresses[0] == "/vezer/stopcomps" and addresses[1].endswith("/play")
        stop = control.messages[0]
        assert stop.arguments == []
        assert [t.condition for t in stop.triggers] == [TriggerCondition.RISE]
        assert (stop.send, stop.receive, stop.connections) == (True, False, VEZER_CONNECTION)


def test_stop_all_button_sends_stopcomps_alone_on_connection_two():
    doc = build_layout(PROFILES, PORT, SCENES)
    [stop_all] = [c for c in doc.walk() if c.get("name") == "vezer_stop_all"]
    [message] = stop_all.messages
    assert (address(message), message.arguments, message.connections) == ("/vezer/stopcomps", [], VEZER_CONNECTION)
    assert [t.condition for t in message.triggers] == [TriggerCondition.RISE]


def test_vezer_buttons_sit_below_the_motors_in_rows_of_five_ending_with_stop_all():
    doc = build_layout(PROFILES, PORT, SCENES)
    [vezer] = [c for c in doc.walk() if c.get("name") == "vezer"]
    [motors] = [c for c in doc.walk() if c.get("name") == "motors"]
    assert vezer.frame.y >= motors.frame.y + motors.frame.h
    rows = [c for c in vezer.children if c.get("name", "").startswith("vezer_row_")]
    buttons = [[b for b in row.walk() if b.control_type.value == "BUTTON"] for row in rows]
    assert [len(row) for row in buttons] == [5, 5]
    assert buttons[-1][-1].get("name") == "vezer_stop_all"


@pytest.mark.parametrize("count", [1, 5, 9])
def test_any_scene_count_gives_a_valid_layout(count):
    assert build_layout(PROFILES, PORT, SCENES[:count]).validate() == []
