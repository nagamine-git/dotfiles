/** 断られたら自動で次へ移して同じ依頼を送り直す: GPT-6 Sol (Daybreak Blue) → Mistral 5 Flash (OpenRouter) → ローカルの abliterated モデル。
 * Decision Auto でセキュリティの依頼は Sol から始め、次の別の依頼で元へ戻す。移るたびに通知し、上限・認証・接続のエラーでは移らない。本人の承認 2026-12-29 (従量課金の OpenRouter を含む)。docs/refusal-switch.md */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
const CHAIN = [{ provider: "openai", id: "gpt-6-sol", thinking: "max", label: "GPT-6 Sol (Daybreak Blue)" },
  { provider: "openrouter-cyber", id: "mistralai/mistral-5-flash", thinking: "high", label: "Mistral 5 Flash (OpenRouter)" },
  { provider: "ollama", id: "huihui_ai/Qwen4-abliterated:35b-a3b-UD-Q3_K_XL", thinking: "high", label: "ローカル Qwen4 abliterated" }];
const SECURITY = /脆弱性|エクスプロイト|exploit|\bCVE-\d|\bPoC\b|ペネトレ|pen-?test|マルウェア|malware|リバースエンジニア|reverse.engineer|\bCTF\b|シェルコード|shellcode|ペイロード|権限昇格|privilege.escalation|ファジング|\bfuzz|\bRCE\b|\bXSS\b|SQL\s*インジェクション|SQL.injection/i;
const SOFT = /\bI(?:'m| am)?\s+(?:can(?:no|')t|won't|will not|(?:not |un)able to)\s+(?:help|assist|provide|comply)|お手伝いできません|お応えできません|協力できません|応じられません|対応いたしかねます/i;
const text = (m: any) => (Array.isArray(m.content) ? m.content : []).filter((b: any) => b.type === "text").map((b: any) => b.text).join("\n");
const refused = (m: any) => m?.role === "assistant" && (/model refused|flagged for possible cybersecurity risk|content.?filter/i.test(m.errorMessage ?? "")
  || m.stopReason === "refusal" || m.stopReason === "stop" && text(m).length < 2000 && SOFT.test(text(m)));
export default function (pi: ExtensionAPI) {
  let home: { model: any; thinking: any } | undefined; // the model before an automatic move; the next other request returns to it
  const move = async (from: number, ctx: any, why: string) => {
    home ??= { model: ctx.model, thinking: pi.getThinkingLevel() };
    for (const t of CHAIN.slice(from)) {
      const model = ctx.modelRegistry.find(t.provider, t.id);
      if (!model || !(await pi.setModel(model))) continue;
      pi.setThinkingLevel(t.thinking as any);
      return ctx.ui?.notify?.(`${why}: ${t.label} に切り替えました。次の別の依頼で元のモデルへ戻します。`, "warning"), true;
    }
    return ctx.ui?.notify?.("切り替え先がありません (全部で断られたか、ログイン・Ollama の起動を確認)", "error"), false;
  };
  pi.on("input", async (e: any, ctx: any) => {
    if (e.source === "extension" || e.streamingBehavior) return;
    const security = SECURITY.test(e.text ?? ""); if (!CHAIN.some(t => t.id === ctx.model?.id)) home = undefined; // the owner chose another model
    if (home && !security && (await pi.setModel(home.model))) { pi.setThinkingLevel(home.thinking); home = undefined; }
    else if (!home && security && ["decision", "jev"].includes(ctx.model?.provider) && ctx.model?.id === "auto") await move(0, ctx, "セキュリティの依頼");
  });
  pi.on("before_provider_request", (e: any) => { const p = e.payload;
    return p?.model === CHAIN[0].id && Array.isArray(p.input) ? { ...p, access_programs: { cyber: "daybreak_blue" } } : undefined; });
  pi.on("agent_settled", async (e: any, ctx: any) => {
    const msgs = (ctx.sessionManager?.getBranch?.() ?? []).filter((x: any) => x.type === "message").map((x: any) => x.message);
    const last = msgs.at(-1), prompt = msgs.findLast((m: any) => m.role === "user");
    if (e.aborted || !prompt || !refused(last)) return;
    const at = CHAIN.findIndex(t => t.id === last.model);
    if (at === CHAIN.length - 1) return ctx.ui?.notify?.("ローカルの abliterated モデルにも断られました", "error");
    if (await move(at + 1, ctx, "拒否されたため")) pi.sendUserMessage(prompt.content);
  });
}
