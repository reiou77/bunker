"""The controller's sticks and triggers for a mod's control program (mobile_bindings.h). Needs a host C compiler (cc)."""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CPP = ROOT / "android/app/src/main/cpp"

PROGRAM = """
#include <stdio.h>
#define BUNKER_REAL_TIME
#ifndef __APPLE__
#define __ANDROID__
#endif
#include "mobile_bindings.h"
%s
int main(void) {
    mb_game_pad(1, .5f, -1, 0, .25f, .75f, 1);
    mb_game_pad(0, 0, 0, 0, 0, 0, 0);
    printf("end");
    return 0;
}
"""

HOST = """
void rein_game_pad(int field, float lx, float ly, float rx, float ry, float lt, float rt, float dead) {
    printf("%d %g %g %g %g %g %g %g;", field, lx, ly, rx, ry, lt, rt, dead);
}
"""


def run(tmp_path, host, flags=()):
    cc = shutil.which("cc")
    assert cc, "a host C compiler is needed"
    source, program = tmp_path / "main.c", tmp_path / "pad"
    source.write_text(PROGRAM.replace("%s", host, 1), encoding="utf-8")
    subprocess.run(  # noqa: S603 - fixed test command
        [cc, "-std=c11", "-I", str(CPP), *flags, "-o", str(program), str(source), str(CPP / "controller_rules.c"), "-lm"],
        check=True,
    )
    return subprocess.run([str(program)], check=True, capture_output=True, text=True).stdout  # noqa: S603 - fixed test command


def test_the_sticks_and_triggers_reach_the_program(tmp_path):
    assert run(tmp_path, HOST) == "1 0.5 -1 0 0.25 0.75 1 0;0 0 0 0 0 0 0 0;end"


def test_a_player_without_the_program_host_ignores_them(tmp_path):
    flags = ["-Wl,-undefined,dynamic_lookup"] if sys.platform == "darwin" else []
    assert run(tmp_path, "", flags) == "end"


def test_both_phones_send_them_only_in_the_field():
    java = (ROOT / "android/app/src/main/java/org/veritr1x/bunker/PadInput.java").read_text(encoding="utf-8")
    assert "gamePad(scope == 0 && device >= 0, lx, -ly, rx, -ry, leftTrigger, rightTrigger);" in java
    assert "Java_org_veritr1x_bunker_PadInput_gamePad(" in (CPP / "controller_actions.c").read_text(encoding="utf-8")
    pad = (ROOT / "ios/launcher/LunarPad.m").read_text(encoding="utf-8")
    assert "mb_game_pad(p && scope == CB_FIELD, move.x, -move.y, aim.x, -aim.y," in pad


# A mod's controller layout (rein_game_map). A menus binding takes Confirm from X, to show that a layout
# replaces the player's bindings and that their bindings still hold without one.
BUTTONS = """
#include <stdio.h>
#define BUNKER_REAL_TIME
#ifndef __APPLE__
#define __ANDROID__
#endif
#include "mobile_bindings.h"
%s
int main(void) {
    static MobileBindings m;
    cb_parse(&m.bindings, "bind.2.013=001");
    unsigned pressed[] = {MB_BIT(PAD_BTN_A), MB_BIT(PAD_BTN_X), MB_BIT(MB_VIEW), MB_BIT(MB_CLICK)};
    for (int i = 0; i < 4; ++i) {
        printf("%x ", mb_sample(&m, CB_MENUS, pressed[i], 0, 0, 0));
        mb_sample(&m, CB_MENUS, 0, 0, 0, 0);
    }
    return 0;
}
"""

# Confirm and cancel swapped, the game's own button moved to R3, the right stick kept.
LAYOUT = """
int rein_game_map(int screen, unsigned held, unsigned *jobs, unsigned *sticks) {
    unsigned out = 0;
    if (screen != CB_MENUS) return 0;
    if (held & MB_BIT(PAD_BTN_A)) out |= MB_BIT(PAD_BTN_B);
    if (held & MB_BIT(PAD_BTN_B)) out |= MB_BIT(PAD_BTN_A);
    if (held & MB_BIT(PAD_BTN_X)) out |= MB_BIT(PAD_BTN_X);
    if (held & MB_BIT(MB_VIEW)) out |= MB_BIT(PAD_BTN_R3);
    if (held & MB_BIT(MB_CLICK)) out |= MB_BIT(MB_VIEW);
    *jobs = out;
    *sticks = 2;
    return 1;
}
"""


def buttons(tmp_path, host):
    cc = shutil.which("cc")
    # Parts of the program host that this program does not have stay unresolved, as in the launcher.
    flags = ["-Wl,-undefined,dynamic_lookup"] if sys.platform == "darwin" else []
    assert cc, "a host C compiler is needed"
    source, program = tmp_path / "buttons.c", tmp_path / "buttons"
    source.write_text(BUTTONS.replace("%s", host, 1), encoding="utf-8")
    subprocess.run(  # noqa: S603 - fixed test command
        [cc, "-std=c11", "-I", str(CPP), *flags, "-o", str(program), str(source), str(CPP / "controller_rules.c"), "-lm"],
        check=True,
    )
    out = subprocess.run([str(program)], check=True, capture_output=True, text=True).stdout  # noqa: S603 - fixed test command
    return [int(word, 16) for word in out.split()]


def bits(*numbers):
    return sum(1 << number for number in numbers)


def test_without_a_layout_the_players_bindings_hold(tmp_path):
    # A has no job (Confirm moved to X), X confirms, the Bunker button and the touchpad click are passed on.
    assert buttons(tmp_path, "") == [0, bits(13), bits(22), 0]


def test_a_layout_gives_every_button_its_job(tmp_path):
    laid, right_stick = 26, 25
    assert buttons(tmp_path, LAYOUT) == [
        bits(3, right_stick, laid),
        bits(1, right_stick, laid),
        bits(9, right_stick, laid),
        bits(22, right_stick, laid),
    ]


def test_both_phones_send_bunkers_own_button_and_sticks_through_the_layout():
    java = (ROOT / "android/app/src/main/java/org/veritr1x/bunker/PadInput.java").read_text(encoding="utf-8")
    assert "if (game && bit(pressed, VIEW)) { cancelTouches(); toggle.run(); return; }" in java
    assert "float lx = bit(logical, LEFT_STICK) ? 0 : this.lx" in java
    pad = (ROOT / "ios/launcher/LunarPad.m").read_text(encoding="utf-8")
    assert "_launcherButton.isPressed ? MB_BIT(MB_VIEW) : 0" in pad
    assert "tap ? MB_BIT(MB_CLICK) : 0" in pad
    assert "BOOL ownLeft = !(_mask & MB_BIT(MB_LEFT_STICK))" in pad
