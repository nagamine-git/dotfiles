"""auto-compact: an idle Pi on a 1M window compacts near 400K, like Claude Code's auto. Stub Pi, no network."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
EXTENSION = ROOT / "home/dot_pi/agent/extensions/auto-compact.ts"
NODE = shutil.which("node")
HARNESS = r'''
const s = JSON.parse(process.argv[2]);
let handler, compactions = 0, pending = [];
const pi = { on: (n, f) => { if (n === "agent_settled") handler = f; }, getSettings: () => s.settings ?? {} };
(await import("./auto-compact.ts")).default(pi);
for (const step of s.steps) {
  if (step.finish) { pending.shift()?.(); continue; }
  const ctx = { mode: step.mode ?? "tui", isIdle: () => step.idle ?? true,
    getContextUsage: () => ({ tokens: step.tokens ?? null, contextWindow: step.window ?? 1000000, percent: null }),
    compact: (o) => { compactions++; pending.push(o.onComplete); } };
  handler({ aborted: step.aborted ?? false }, ctx);
}
console.log(JSON.stringify({ compactions }));
'''


def supports_types():
    if not NODE:
        return False
    v = subprocess.run([NODE, "--version"], capture_output=True, text=True).stdout.lstrip("v")
    return tuple(map(int, v.split(".")[:2])) >= (23, 6)


@unittest.skipUnless(supports_types() or os.environ.get("CI"), "Node 23.6 以上が必要")
class AutoCompact(unittest.TestCase):
    def setUp(self):
        if not supports_types():
            self.fail("CI requires Node 23.6+")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        (self.work / "package.json").write_text('{"type":"module"}')
        shutil.copyfile(EXTENSION, self.work / "auto-compact.ts")
        (self.work / "run.mjs").write_text(HARNESS)

    def count(self, steps, **s):
        out = subprocess.run([NODE, "run.mjs", json.dumps(dict(s, steps=steps))], cwd=self.work,
                             env={"PATH": "/usr/bin:/bin", "HOME": str(self.work)}, capture_output=True, text=True, timeout=20)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)["compactions"]

    def test_a_1m_window_compacts_past_384k_once_until_it_finishes(self):
        self.assertEqual(self.count([{"tokens": 383_616}]), 0)
        self.assertEqual(self.count([{"tokens": 383_617}]), 1)
        self.assertEqual(self.count([{"tokens": 500_000}, {"tokens": 500_000}]), 1)  # one at a time
        self.assertEqual(self.count([{"tokens": 500_000}, {"finish": True}, {"tokens": 500_000}]), 2)
        self.assertEqual(self.count([{"tokens": 500_000, "mode": "rpc"}]), 1)

    def test_small_windows_busy_aborted_print_unknown_or_disabled_runs_are_left_to_pi(self):
        for step in ({"tokens": 260_000, "window": 272_000}, {"tokens": 500_000, "idle": False},
                     {"tokens": 500_000, "aborted": True}, {"tokens": 500_000, "mode": "print"}, {"tokens": None}):
            with self.subTest(step=step):
                self.assertEqual(self.count([step]), 0)
        self.assertEqual(self.count([{"tokens": 500_000}], settings={"compaction": {"enabled": False}}), 0)


if __name__ == "__main__":
    unittest.main()
