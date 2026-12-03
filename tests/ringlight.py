import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "home/dot_local/bin/executable_ringlight"
WAYBAR = ROOT / "home/private_dot_config/waybar"


class RinglightTest(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.trace = home / "trace"
        self.env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / "config"),
                        XDG_STATE_HOME=str(home / "state"), XDG_RUNTIME_DIR=str(home),
                        BASH_ENV=str(home / "mocks"), RINGLIGHT=str(SCRIPT))
        ringa = home / ".local/bin/ringa"
        ringa.parent.mkdir(parents=True)
        ringa.touch(mode=0o700)
        (home / "mocks").write_text('''
pgrep() {
  printf 'on\\n' >> "$HOME/trace"
  return 1
}
pkill() {
  [[ "$*" != '-x ringa' ]] || printf 'off\\n' >> "$HOME/trace"
}
setsid() { :; }
# Simulate a camera even on CI hosts with no /dev/video* devices.
function [ {
  if [[ "$1" == -e && "$2" == /dev/video* ]]; then return 0; fi
  builtin [ "$@"
}
fuser() { [[ "${camera_open:-1}" == 1 ]]; }
sleep() {
  [[ "$1" == 2 ]] || return 0
  tick=$((${tick:-0} + 1))
  case "$tick" in
    1) bash "$RINGLIGHT" auto on ;;   # Already-open camera should trigger on next poll.
    2) bash "$RINGLIGHT" auto off ;;  # Do not interrupt a camera cycle already in progress.
    3) camera_open=0 ;;
    4) camera_open=1 ;;          # Next camera cycle must not trigger auto-on.
    5) exit 0 ;;
  esac
  printf 'poll %s\\n' "$tick" >> "$HOME/trace"
}
''')

    def ringlight(self, *args):
        return subprocess.check_output(["bash", SCRIPT, *args], env=self.env, text=True, timeout=10)

    def test_setting_is_persistent_and_manual_control_still_works(self):
        def tooltip():
            return json.loads(self.ringlight("status"))["tooltip"]

        self.assertIn("自動点灯: ON", tooltip())
        self.ringlight("auto", "off")
        self.ringlight("auto", "off")
        self.assertIn("自動点灯: OFF", tooltip())
        self.trace.write_text("")
        self.ringlight("on")
        self.ringlight("off")
        self.assertEqual(self.trace.read_text().splitlines(), ["on", "off"])
        self.ringlight("auto", "on")
        self.ringlight("auto", "on")
        self.assertIn("自動点灯: ON", tooltip())

    def test_watcher_picks_up_changes_without_a_restart(self):
        self.ringlight("auto", "off")
        self.ringlight("watch")
        self.assertEqual(self.trace.read_text().splitlines(),
                         ["poll 1", "on", "poll 2", "poll 3", "off", "poll 4"])

    def test_menu_items_are_wired_to_commands(self):
        menu = ElementTree.parse(WAYBAR / "ringlight_menu.xml")
        config = (WAYBAR / "config.tmpl").read_text()
        for value in ("on", "off"):
            item = menu.find(f".//object[@id='auto_{value}']/property[@name='label']")
            self.assertIsNotNone(item)
            self.assertEqual(item.text, value.upper())
            self.assertIn(f'"auto_{value}": "~/.local/bin/ringlight auto {value}"', config)


if __name__ == "__main__":
    unittest.main()
