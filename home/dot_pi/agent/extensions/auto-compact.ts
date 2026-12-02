/**
 * auto-compact — compact near 400K on 1M-context models, like Claude Code's `auto` since v2.1.334 (2026-12-01).
 *
 * Pi reads compaction.modelOverrides for the selected model (jev/auto) but the window of the routed one, so no
 * single reserve fits 1M Claude and 272K GPT. Here, when a TUI or RPC run settles idle on a window above WINDOW
 * and the context passed WINDOW minus Pi's default reserve, Pi compacts once. Smaller windows keep Pi's own check.
 * Measured 2026-12-02 on 30 days of Pi sessions: 62.6% of Claude requests ran above 400K, and a replay with
 * compaction at this point read 58% fewer input tokens. The effect on answer quality is not measured.
 */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

export const WINDOW = 400_000;
const RESERVE = 16_384; // Pi's default compaction.reserveTokens

export default function (pi: ExtensionAPI) {
  let running = false;
  pi.on("agent_settled", (event, ctx) => {
    if (running || event.aborted || (ctx.mode !== "tui" && ctx.mode !== "rpc") || !ctx.isIdle()) return;
    if ((pi.getSettings() as any)?.compaction?.enabled === false) return;
    const u = ctx.getContextUsage();
    if (!u || u.tokens === null || u.contextWindow <= WINDOW || u.tokens <= WINDOW - RESERVE) return;
    running = true;
    const done = () => { running = false; };
    ctx.compact({ onComplete: done, onError: done });
  });
}
