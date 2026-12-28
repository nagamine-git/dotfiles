/** Claude が 2 回続けて拒否したら本人に選んでもらい、GPT-6 Sol (Daybreak Blue) かローカルの abliterated モデルで同じ依頼を送り直す。
 * 黙っては移さない: 安全上の停止を越えるのは、その場の本人の選択だけ (本人の承認 2026-12-28)。docs/refusal-switch.md */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const SOL = { provider: "openai", id: "gpt-6-sol", thinking: "max", label: "GPT-6 Sol (Daybreak Blue, max)" } as const;
const LOCAL = { provider: "ollama", id: "huihui_ai/Qwen4-abliterated:35b-a3b-UD-Q3_K_XL", thinking: "high",
  label: "ローカル Qwen4 35B-A3B abliterated (Ollama)" } as const;
const SOFT = /\bI(?:'m| am)?\s+(?:can(?:no|')t|won't|will not|(?:not |un)able to)\s+(?:help|assist|provide|comply)|お手伝いできません|お応えできません|協力できません|応じられません|対応いたしかねます/i;
const text = (m: any) => (Array.isArray(m.content) ? m.content : []).filter((b: any) => b.type === "text").map((b: any) => b.text).join("\n");
// claude-code reports Anthropic's refusal stop as an error with this message; a short reply that declines counts too.
const refused = (m: any) => m?.role === "assistant" && m.provider === "claude-code" && (m.stopReason === "refusal"
  || /refused/i.test(m.errorMessage ?? "") || m.stopReason === "stop" && text(m).length < 2000 && SOFT.test(text(m)));

export default function (pi: ExtensionAPI) {
  let streak = 0, prompt: any;
  // Only gpt-6-sol takes the access program; other models answer 403 (checked 2026-12-28). Responses payloads only.
  pi.on("before_provider_request", (e: any) => {
    const p = e.payload;
    return p?.model === SOL.id && Array.isArray(p.input) ? { ...p, access_programs: { cyber: "daybreak_blue" } } : undefined;
  });
  pi.on("agent_end", (e: any) => {
    const messages: any[] = e.messages ?? [];
    prompt = messages.findLast(m => m.role === "user")?.content ?? prompt;
    streak = refused(messages.findLast(m => m.role === "assistant")) ? streak + 1 : 0;
  });
  pi.on("agent_settled", async (e: any, ctx: any) => {
    if (e.aborted || streak < 2 || !ctx.hasUI || !prompt) return;
    streak = 0;
    const pick = await ctx.ui.select("Claude が 2 回続けて拒否しました。別のモデルで同じ依頼を送り直しますか？", [SOL.label, LOCAL.label, "送り直さない"]);
    const t = [SOL, LOCAL].find(x => x.label === pick);
    if (!t) return;
    const model = ctx.modelRegistry.find(t.provider, t.id);
    if (!model || !(await pi.setModel(model))) return ctx.ui.notify(`${t.label} を使えません (ログインか Ollama の起動を確認)`, "error");
    pi.setThinkingLevel(t.thinking);
    ctx.ui.notify(`${t.label} に切り替えました。Decision Auto へ戻すには /model か Ctrl+P。`, "info");
    pi.sendUserMessage(prompt);
  });
}
