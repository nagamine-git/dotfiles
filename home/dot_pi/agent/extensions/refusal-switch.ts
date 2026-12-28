/** Claude か OpenAI のサイバー判定で 2 回続けて拒否されたら本人に選んでもらい、GPT-6 Sol (Daybreak Blue) かローカルの abliterated モデルで同じ依頼を送り直す。
 * 黙っては移さない: 安全上の停止を越えるのは、その場の本人の選択だけ (本人の承認 2026-12-28)。docs/refusal-switch.md */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const SOL = { provider: "openai", id: "gpt-6-sol", thinking: "max", label: "GPT-6 Sol (Daybreak Blue, max)" } as const;
const LOCAL = { provider: "ollama", id: "huihui_ai/Qwen4-abliterated:35b-a3b-UD-Q3_K_XL", thinking: "high",
  label: "ローカル Qwen4 35B-A3B abliterated (Ollama)" } as const;
const SOFT = /\bI(?:'m| am)?\s+(?:can(?:no|')t|won't|will not|(?:not |un)able to)\s+(?:help|assist|provide|comply)|お手伝いできません|お応えできません|協力できません|応じられません|対応いたしかねます/i;
const text = (m: any) => (Array.isArray(m.content) ? m.content : []).filter((b: any) => b.type === "text").map((b: any) => b.text).join("\n");
// claude-code: Anthropic's refusal stop, or a short reply that declines. OpenAI's cyber flag counts from any model (gpt-6.2-sol, Astra: no Daybreak).
const refused = (m: any) => m?.role === "assistant" && (/flagged for possible cybersecurity risk/i.test(m.errorMessage ?? "")
  || m.provider === "claude-code" && (m.stopReason === "refusal" || /refused/i.test(m.errorMessage ?? "")
  || m.stopReason === "stop" && text(m).length < 2000 && SOFT.test(text(m))));

// The last reply of each user turn, read from the session: a reload or a new Pi process (Orca starts them) keeps the count.
const turns = (branch: any[]) => branch.filter(x => x.type === "message").map(x => x.message).reduce((t: any[], m: any) =>
  m.role === "user" ? [...t, { prompt: m.content }] : (m.role === "assistant" && t.length && (t.at(-1).reply = m), t), []);

export default function (pi: ExtensionAPI) {
  let asked: any;
  // Only gpt-6-sol takes the access program; other models answer 403 (checked 2026-12-28). Responses payloads only.
  pi.on("before_provider_request", (e: any) => {
    const p = e.payload;
    return p?.model === SOL.id && Array.isArray(p.input) ? { ...p, access_programs: { cyber: "daybreak_blue" } } : undefined;
  });
  pi.on("agent_settled", async (e: any, ctx: any) => {
    const two = turns(ctx.sessionManager?.getBranch?.() ?? []).slice(-2), last = two[1]?.reply;
    if (e.aborted || !ctx.hasUI || two.length < 2 || !two.every(t => refused(t.reply)) || asked === last) return;
    asked = last;
    const targets = last.model === SOL.id ? [LOCAL] : [SOL, LOCAL]; // Sol with Daybreak already said no
    const pick = await ctx.ui.select("2 回続けて拒否されました。別のモデルで同じ依頼を送り直しますか？", [...targets.map(x => x.label), "送り直さない"]);
    const t = targets.find(x => x.label === pick);
    if (!t) return;
    const model = ctx.modelRegistry.find(t.provider, t.id);
    if (!model || !(await pi.setModel(model))) return ctx.ui.notify(`${t.label} を使えません (ログインか Ollama の起動を確認)`, "error");
    pi.setThinkingLevel(t.thinking);
    ctx.ui.notify(`${t.label} に切り替えました。Decision Auto へ戻すには /model か Ctrl+P。`, "info");
    pi.sendUserMessage(two[1].prompt);
  });
}
