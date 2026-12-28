# Claude が拒否したときの切り替え

Pi で 2 回続けて拒否されると、選択肢が出る。本人が選んだときだけ、そのモデルに切り替えて同じ依頼を送り直す。黙って切り替えることはない。本人の承認は 2026-12-28。拡張は `home/dot_pi/agent/extensions/refusal-switch.ts`、試験は `tests/pi-refusal-switch.py`。

| 選択肢 | モデル | 費用 |
|---|---|---|
| GPT-6 Sol (Daybreak Blue, max) | `openai/gpt-6-sol`、思考 max | ChatGPT サブスクの枠 |
| ローカル Qwen4 abliterated | `ollama/huihui_ai/Qwen4-abliterated:35b-a3b-UD-Q3_K_XL` | なし (am5-itx の Ollama) |
| 送り直さない | そのまま | — |

## 拒否とみなすもの

- claude-code が返す `The model refused to complete the request` (Anthropic の refusal 停止)。
- 2,000 字未満の返答で、「I can't help」「お手伝いできません」などと断っているもの。
- 上の 2 つは claude-code の返答だけを対象にする。
- OpenAI の `This content was flagged for possible cybersecurity risk` は、どのモデルから返っても数える。Decision Auto が選ぶ `gpt-6.2-sol` や Astra は Daybreak に対応しておらず、先にここで止まる (2026-12-28 に実際に起きた)。
- 止められたのが既に `gpt-6-sol` (Daybreak Blue) なら、選択肢はローカルのモデルだけにする。
- 間に普通の返答が一つ挟まると、回数は 0 に戻る。
- 回数はセッションの履歴から数える。拡張の読み込み直し (`/auto-reload-now`) や、Orca が Pi のプロセスを立て直しても数え続ける。メモリで数えていた最初の版は、2026-12-28 に Orca でこれが原因で出なかった。

## Daybreak Blue

`gpt-6-sol` 宛ての Responses リクエストにだけ `access_programs: {"cyber": "daybreak_blue"}` を付ける。2026-12-28 に実測した結果は次のとおり。

- `gpt-6-sol`: 200 で返る。
- `gpt-6.1-sol`: 403 (`Daybreak isn't available for this model`)。
- 配列などの誤った形: 400 で弾かれる。

使えるモデルは `~/.codex/models_cache.json` の `available_access_programs.cyber` で確認できる。

## ローカルのモデル

- Qwen4-35B-A3B を abliteration したもの (Apache-2.0)。3bit の動的量子化で 32GB。
- 4bit の版 (36GB) は、am5 の空きメモリ (約 41GB) と過去の OOM 再起動を考えて見送った。
- 登録は `home/dot_pi/agent/models.json`。Decision Auto の候補には入らない。
- am5-itx は `ollama-vulkan` で 9070XT を使う (2026-12-29 から)。VRAM 16GB に載らない分は CPU で動き、`ollama ps` では 53%/47% (CPU/GPU) と出る。
- 2026-12-29 の実測 (CPU のみ → Vulkan): 生成は 26 → 78〜81 tok/s。入力は 12,024 トークンを 22.9 秒で読んだ (525 tok/s)。Pi から呼んで最初の返事までは 56 → 14 秒。計測中に GPU のリセットは起きなかった。

戻すときは、`/model` か Ctrl+P で Decision Auto を選ぶ。
