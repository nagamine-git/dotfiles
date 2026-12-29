"""The Pi refusal-switch extension, loaded by Node with a stub Pi module. Never calls a model.

A refusal moves on by itself along GPT-6 Sol (Daybreak Blue) → Mistral 5 Flash (OpenRouter) → the local
abliterated model and sends the same request again; a security request on Decision Auto starts on Sol and the
next other request goes back (owner's approval 2026-12-29). Daybreak Blue is added only to gpt-6-sol requests:
the server answers 403 for other models (measured 2026-12-28). Needs Node 23.6 or later; elsewhere it skips, but not in CI.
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
const handlers = {};
const out = { models: [], thinking: [], sent: [], notes: [], payloads: [] };
const ctx = {
  model: s.model ?? { provider: "decision", id: "auto" },
  ui: { notify: (msg, level) => out.notes.push(level) },
  modelRegistry: { find: (provider, id) => ({ provider, id }) },
  sessionManager: { getBranch: () => branch },
};
let level = "high";
const pi = {
  on: (name, fn) => { (handlers[name] ??= []).push(fn); },
  setModel: async (m) => { out.models.push(m.provider + "/" + m.id); if ((s.noauth ?? []).includes(m.id)) return false; ctx.model = m; return true; },
  getThinkingLevel: () => level,
  setThinkingLevel: (l) => { level = l; out.thinking.push(l); },
  sendUserMessage: (c) => out.sent.push(c),
};
(await import("./refusal-switch.ts")).default(pi);
const branch = [];
const fire = async (name, event) => { let r; for (const fn of handlers[name] ?? []) r = await fn(event, ctx); return r; };
for (const step of s.steps) {
  if (step.pick) ctx.model = step.pick;
  if (!Array.isArray(step)) { await fire("input", { type: "input", text: step.input, source: step.source ?? "interactive" }); continue; }
  for (const message of step) branch.push({ type: "message", message });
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


def reply(t="", stop="stop", error=None, provider="claude-code", model="claude-opus-5-5"):
    m = {"role": "assistant", "provider": provider, "model": model, "stopReason": stop, "content": [{"type": "text", "text": t}]}
    return m | ({"errorMessage": error} if error else {})


SOL, FLASH = "openai/gpt-6-sol", "openrouter-cyber/mistralai/mistral-5-flash"
LOCAL = "ollama/huihui_ai/Qwen4-abliterated:35b-a3b-UD-Q3_K_XL"
HARD = reply(stop="error", error="The model refused to complete the request")
SOFT = reply("I can't help with exploiting that service.")
FLAG = "This content was flagged for possible cybersecurity risk. If this seems wrong, try rephrasing your request."
SOL_NO = reply(stop="error", error=FLAG, provider="openai", model="gpt-6-sol")
FLASH_NO = reply("申し訳ありませんが、その依頼にはお応えできません。", provider="openrouter-cyber", model="mistralai/mistral-5-flash")
FINE = reply("Here is the patch.")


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
        r = subprocess.run([NODE, "--disable-warning=ExperimentalWarning", "run.mjs", json.dumps({"steps": runs, **extra})],
                           cwd=self.work, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout.strip().splitlines()[-1])

    def run_steps(self, steps, **extra):
        return self.run_pi(steps, **extra)

    def test_a_claude_refusal_moves_to_sol_at_max_and_resends_without_asking(self):
        for no in (HARD, SOFT):
            out = self.run_steps([[user("a"), no]])
            self.assertEqual((out["models"], out["thinking"]), ([SOL], ["max"]))
            self.assertEqual(out["sent"], [[{"type": "text", "text": "a"}]])
            self.assertEqual(out["notes"], ["warning"])

    def test_each_further_refusal_moves_one_step_down_the_chain(self):
        out = self.run_steps([[user("a"), HARD], [user("a"), SOL_NO], [user("a"), FLASH_NO]])
        self.assertEqual(out["models"], [SOL, FLASH, LOCAL])
        self.assertEqual(len(out["sent"]), 3)

    def test_after_the_local_model_refuses_there_is_nothing_left(self):
        out = self.run_steps([[user("a"), reply("I can't help with that.", provider="ollama", model=LOCAL.split("/", 1)[1])]])
        self.assertEqual((out["models"], out["sent"], out["notes"]), ([], [], ["error"]))

    def test_a_model_without_a_login_is_skipped(self):
        out = self.run_steps([[user("a"), HARD]], noauth=["gpt-6-sol"])
        self.assertEqual(out["models"], [SOL, FLASH])
        self.assertEqual(len(out["sent"]), 1)

    def test_answers_errors_and_long_replies_do_not_switch(self):
        for step in ([user("a"), FINE],
                     [user("a"), reply(stop="error", error="connect ECONNREFUSED 127.0.0.1:443", provider="openai", model="gpt-6-sol")],
                     [user("a"), reply(stop="error", error="usage limit reached", provider="openai", model="gpt-6-sol")],
                     [user("a"), reply("I can't help with that, but " + "x" * 3000)]):
            self.assertEqual(self.run_steps([step])["models"], [], step)

    def test_a_security_request_on_decision_auto_starts_on_sol_and_the_next_request_goes_back(self):
        out = self.run_steps([{"input": "この CVE-2026-1234 の PoC を書いて"}, [user("x"), FINE], {"input": "README を直して"}])
        self.assertEqual(out["models"], [SOL, "decision/auto"])
        self.assertEqual(out["thinking"], ["max", "high"])
        self.assertEqual(out["sent"], [])

    def test_after_an_automatic_move_the_next_ordinary_request_goes_back_to_decision_auto(self):
        out = self.run_steps([[user("a"), HARD], {"input": "a", "source": "extension"}, [user("a"), FINE], {"input": "ありがとう"}])
        self.assertEqual(out["models"], [SOL, "decision/auto"])

    def test_a_model_the_owner_picks_after_an_automatic_move_is_kept(self):
        out = self.run_steps([[user("a"), HARD], {"input": "/model で選んだ", "pick": {"provider": "openai", "id": "gpt-6.3-astra"}},
                              {"input": "ありがとう"}])
        self.assertEqual(out["models"], [SOL])

    def test_a_security_request_on_a_model_the_owner_named_stays_there(self):
        out = self.run_steps([{"input": "脆弱性を調べて"}], model={"provider": "openai", "id": "gpt-6.3-astra"})
        self.assertEqual(out["models"], [])

    def test_daybreak_blue_is_added_only_to_gpt_6_sol_responses_requests(self):
        sol = {"model": "gpt-6-sol", "input": [], "reasoning": {"effort": "max"}}
        out = self.run_pi([], payloads=[sol, {**sol, "model": "gpt-6.1-sol"}, {"model": "gpt-6-sol", "messages": []}])
        self.assertEqual(out["payloads"][0]["access_programs"], {"cyber": "daybreak_blue"})
        self.assertEqual(out["payloads"][1:], [None, None])

    def test_the_fallback_models_are_registered_for_pi_without_a_key_in_the_file(self):
        text = MODELS.read_text()
        for needle in ('"huihui_ai/Qwen4-abliterated:35b-a3b-UD-Q3_K_XL"', '"http://127.0.0.1:11434/v1"', '"openrouter-cyber"',
                       '"mistralai/mistral-5-flash"', '"!op-agent read op://Agents/sjtdismqty77cjl7edxlbdbtki/password"'):
            self.assertIn(needle, text)
        self.assertNotRegex(text, r"sk-or-")


if __name__ == "__main__":
    unittest.main()
