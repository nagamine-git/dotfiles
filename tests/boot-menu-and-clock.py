"""管理者権限で動く system/boot-menu-and-clock.sh を、偽の pacman・systemctl・hwclock などだけで動かす。"""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "system/boot-menu-and-clock.sh"
# 呼ばれた引数を log に残す。$D/fail-<名前> があればその処理だけ失敗する。rtc は本体の時計の遅れ (秒)
FAKE = r"""#!/bin/bash
echo "${0##*/} $*" >> "$D/log"
case "${0##*/} $*" in
  "id -u") echo 0;;
  "pacman -U"*) [ ! -e "$D/fail-pacman" ] && : > "$D/bin/inotifywait" && chmod +x "$D/bin/inotifywait";;
  "systemctl is-active"*) [ -e "$D/bin/inotifywait" ];;
  "systemctl daemon-reload") [ ! -e "$D/fail-reload" ];;
  "systemctl start hwclock-save.service") [ ! -e "$D/fail-clock" ] && echo 0 > "$D/rtc";;
  "hwclock --show") date -d "-$(<"$D/rtc") seconds" "+%F %T.%6N%:z";;
  timedatectl*) cat "$D/ntp";;
  install*) cat > "$D/hwclock-save.service";;
esac
"""


class BootMenuAndClock(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        (self.d / "bin").mkdir()
        for tool in ("date", "cat", "chmod"):
            (self.d / "bin" / tool).symlink_to(shutil.which(tool))
        for tool in ("id", "pacman", "systemctl", "hwclock", "timedatectl", "install", "sleep"):
            (self.d / "bin" / tool).write_text(FAKE)
            (self.d / "bin" / tool).chmod(0o755)
        (self.d / "rtc").write_text("570")
        (self.d / "ntp").write_text("yes\n")

    def run_script(self, *failures):
        for name in failures:
            (self.d / f"fail-{name}").touch()
        (self.d / "log").write_text("")
        res = subprocess.run([shutil.which("bash"), str(SCRIPT)], capture_output=True, text=True,
                             env={"PATH": str(self.d / "bin"), "D": str(self.d), "LANG": "C.UTF-8"})
        self.log = (self.d / "log").read_text()
        for never in ("pacman -S", "dracut", "grub-mkconfig", "reboot", "set-local-rtc"):
            self.assertNotIn(never, self.log)
        return res.returncode, res.stdout.partition("結果\n")[2]

    def test_fixes_both_and_repeats_safely(self):
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r": 入っている\n.*: 動いている\n.*差 [01] 秒 \(直す前 57[01] 秒\)\n.*なし")
        self.assertIn("pacman -U --noconfirm https://archive.archlinux.org/", self.log)
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertNotIn("pacman -U", self.log)

    def test_one_failure_does_not_stop_the_other(self):
        code, out = self.run_script("pacman")
        self.assertEqual(code, 1)
        self.assertRegex(out, r"差 [01] 秒")
        self.assertIn("inotify-tools を入れられなかった", out)
        self.assertIn("grub-btrfsd が動いていない", out)
        (self.d / "fail-pacman").unlink()
        (self.d / "rtc").write_text("570")
        code, out = self.run_script("clock")
        self.assertEqual(code, 1)
        self.assertIn(": 動いている", out)
        self.assertRegex(out, r"残り.*今の時刻と 57[01] 秒ずれている")
        (self.d / "rtc").write_text("0")  # ずれが無くても、書き込みの失敗は残りに出す
        code, out = self.run_script()
        self.assertEqual(code, 1)
        self.assertRegex(out, r"残り.*書き込めなかった")

    def test_reports_a_unit_that_could_not_be_enabled(self):
        code, out = self.run_script("reload")
        self.assertEqual(code, 1)
        self.assertRegex(out, r"残り.*有効にできなかった")

    def test_does_not_write_an_unsynchronized_time(self):
        (self.d / "ntp").write_text("no\n")
        code, out = self.run_script()
        self.assertEqual(code, 1)
        self.assertNotIn("systemctl start hwclock-save", self.log)
        self.assertIn("書き込まなかった", out)

    @unittest.skipUnless(shutil.which("systemd-analyze") and os.path.exists("/usr/bin/hwclock"), "systemd と hwclock が必要")
    def test_unit_is_valid(self):
        self.run_script()
        res = subprocess.run(["systemd-analyze", "verify", str(self.d / "hwclock-save.service")], capture_output=True, text=True)
        self.assertEqual((res.returncode, res.stderr), (0, ""))


if __name__ == "__main__":
    unittest.main()
