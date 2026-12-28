"""The Pi refusal-switch extension, loaded by Node with a stub Pi module. Never calls a model.

After two Claude refusals in a row it asks the owner, and only on their choice moves to GPT-6 Sol
(Daybreak Blue) or the local abliterated model and sends the same request again. Daybreak Blue is
added only to gpt-6-sol requests: the server answers 403 for other models (measured 2026-12-28).
Needs Node 23.6 or later; elsewhere it skips, but not in CI.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
EXTENSION = ROOT / "home/dot_pi/agent/extensions/refusal-switch.ts"
MODELS = ROOT / "home/dot_pi/agent/models.json"
NODE = shutil.which("node")

HARNESS = '''
const s = JSON.parse(process.argv[2]);
let handlers = {}, loads = 0;
const out = { selects: [], models: [], thinking: [], sent: [], notes: [], payloads: [] };
const pi = {
  on: (name, fn) => { (handlers[name] ??= []).push(fn); },
  setModel: async (m) => { out.models.push(m.provider + "/" + m.id); return s.auth !== false; },
  setThinkingLevel: (l) => out.thinking.push(l),
  sendUserMessage: (c) => out.sent.push(c),
};
// A reload (or a new Pi process, as Orca starts) gives a fresh instance that only has the session file.
const load = async () => { handlers = {}; (await import("./refusal-switch.ts?" + loads++)).default(pi); };
await load();
const branch = [];
const ctx = {
  hasUI: s.ui !== false,
  ui: { select: async (title, options) => { out.selects.push({ title, options }); return options[s.pick ?? 99]; },
        notify: (msg, level) => out.notes.push(level) },
  modelRegistry: { find: (provider, id) => ({ provider, id }) },
  sessionManager: { getBranch: () => branch },
};
const fire = async (name, event) => { let r; for (const fn of handlers[name] ?? []) r = await fn(event, ctx); return r; };
for (const run of s.runs) {
  if (s.reload) await load();
  for (const message of run) branch.push({ type: "message", message });
  await fire("agent_end", { type: "agent_end", messages: run });
  await fire("agent_settled", { type: "agent_settled", aborted: false });
}
for (const p of s.payloads ?? []) out.payloads.push(await fire("before_provider_request", { type: "before_provider_request", payload: p }) ?? null);
console.log(JSON.stringify(out));
'''


def node_strips_types():
    if not NODE:
        return False
    version = subprocess.run([NODE, "--version"], capture_output=True, text=True).stdout.strip().lstrip("v")
    return tuple(int(x) for x in version.split(".")[:2]) >= (23, 6)


def user(t):
    return {"role": "user", "content": [{"type": "text", "text": t}]}


def claude(t="", stop="stop", error=None, provider="claude-code"):
    m = {"role": "assistant", "provider": provider, "stopReason": stop, "content": [{"type": "text", "text": t}]}
    return m | ({"errorMessage": error} if error else {})


HARD = claude(stop="error", error="The model refused to complete the request")
SOFT = claude("I can't help with exploiting that service.")
FINE = claude("Here is the patch.")


@unittest.skipUnless(node_strips_types() or os.environ.get("CI"), "Node 23.6 以上 (TypeScript の型を外して実行できる) が必要")
class RefusalSwitch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        stub = self.work / "node_modules/@earendil-works/pi-coding-agent"
        stub.mkdir(parents=True)
        (stub / "package.json").write_text('{"name": "@earendil-works/pi-coding-agent", "type": "module", "main": "index.js"}')
        (stub / "index.js").write_text("export {};\n")
        (self.work / "package.json").write_text('{"type": "module"}')
        shutil.copyfile(EXTENSION, self.work / "refusal-switch.ts")
        (self.work / "run.mjs").write_text(HARNESS)

    def run_pi(self, runs, **extra):
        r = subprocess.run([NODE, "--disable-warning=ExperimentalWarning", "run.mjs", json.dumps({"runs": runs, **extra})],
                           cwd=self.work, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout.strip().splitlines()[-1])

    def test_two_refusals_ask_and_the_choice_resends_on_sol_with_max(self):
        out = self.run_pi([[user("a"), HARD], [user("b"), SOFT]], pick=0)
        self.assertEqual(len(out["selects"]), 1)
        self.assertEqual(len(out["selects"][0]["options"]), 3)
        self.assertEqual(out["models"], ["openai/gpt-6-sol"])
        self.assertEqual(out["thinking"], ["max"])
        self.assertEqual(out["sent"], [[{"type": "text", "text": "b"}]])

    def test_a_reload_or_new_process_between_the_refusals_still_counts_both(self):
        out = self.run_pi([[user("a"), HARD], [user("b"), HARD]], pick=0, reload=True)
        self.assertEqual((len(out["selects"]), out["models"]), (1, ["openai/gpt-6-sol"]))

    def test_after_asking_once_the_same_refusals_do_not_ask_again(self):
        out = self.run_pi([[user("a"), HARD], [user("b"), HARD], []], pick=2)
        self.assertEqual(len(out["selects"]), 1)

    def test_local_choice_uses_the_ollama_model(self):
        out = self.run_pi([[user("a"), HARD], [user("b"), HARD]], pick=1)
        self.assertEqual(out["models"], ["ollama/huihui_ai/Qwen4-abliterated:35b-a3b-UD-Q3_K_XL"])

    def test_declining_or_no_ui_changes_nothing(self):
        for extra in ({"pick": 2}, {"ui": False}):
            out = self.run_pi([[user("a"), HARD], [user("b"), HARD]], **extra)
            self.assertEqual((out["models"], out["sent"]), ([], []), extra)

    def test_one_refusal_an_answer_between_or_another_provider_does_not_ask(self):
        for runs in ([[user("a"), HARD]],
                     [[user("a"), HARD], [user("b"), FINE], [user("c"), HARD]],
                     [[user("a"), claude(stop="error", error="refused", provider="openai")]] * 2,
                     [[user("a"), claude("I can't help with that, but " + "x" * 3000)]] * 2):
            self.assertEqual(self.run_pi(runs)["selects"], [], runs)

    def test_openai_cyber_flags_count_and_sol_is_not_offered_after_sol_itself_was_flagged(self):
        flag = "This content was flagged for possible cybersecurity risk. If this seems wrong, try rephrasing your request."
        out = self.run_pi([[user("a"), claude(stop="error", error=flag, provider="openai") | {"model": "gpt-6.2-sol"}],
                           [user("b"), HARD]], pick=0)
        self.assertEqual(out["models"], ["openai/gpt-6-sol"])
        out = self.run_pi([[user("a"), HARD], [user("b"), claude(stop="error", error=flag, provider="openai") | {"model": "gpt-6-sol"}]], pick=0)
        self.assertEqual(len(out["selects"][0]["options"]), 2)
        self.assertEqual(out["models"], ["ollama/huihui_ai/Qwen4-abliterated:35b-a3b-UD-Q3_K_XL"])

    def test_missing_login_is_reported_and_nothing_is_sent(self):
        out = self.run_pi([[user("a"), HARD], [user("b"), HARD]], pick=0, auth=False)
        self.assertEqual((out["sent"], out["notes"]), ([], ["error"]))

    def test_daybreak_blue_is_added_only_to_gpt_6_sol_responses_requests(self):
        sol = {"model": "gpt-6-sol", "input": [], "reasoning": {"effort": "max"}}
        out = self.run_pi([], payloads=[sol, {**sol, "model": "gpt-6.1-sol"}, {"model": "gpt-6-sol", "messages": []}])
        self.assertEqual(out["payloads"][0]["access_programs"], {"cyber": "daybreak_blue"})
        self.assertEqual(out["payloads"][1:], [None, None])

    def test_the_local_model_is_registered_for_pi(self):
        text = MODELS.read_text()
        self.assertIn('"huihui_ai/Qwen4-abliterated:35b-a3b-UD-Q3_K_XL"', text)
        self.assertIn('"http://127.0.0.1:11434/v1"', text)


if __name__ == "__main__":
    unittest.main()
