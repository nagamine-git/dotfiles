# Claude が拒否したときの切り替え

拒否されると、Pi は確認せずに次のモデルへ移り、同じ依頼を送り直す。移るたびに通知が出て、次の別の依頼で元のモデル (普通は Decision Auto) へ戻る。本人の承認は 2026-12-29 で、従量課金の OpenRouter を使うことも含む。2026-12-28 の最初の版は「2 回拒否されたら本人が選ぶ」形だった。拡張は `home/dot_pi/agent/extensions/refusal-switch.ts`、試験は `tests/pi-refusal-switch.py`。

| 順 | モデル | 費用 |
|---|---|---|
| 1 | GPT-6 Sol (Daybreak Blue)。`openai/gpt-6-sol`、思考 max | ChatGPT サブスクの枠 |
| 2 | Mistral 5 Flash。`openrouter-cyber/mistralai/mistral-5-flash`、思考 high | OpenRouter の従量課金。100 万トークンあたり入力 $0.084、出力 $0.24 (2026-12-29) |
| 3 | ローカル Qwen4 abliterated。`ollama/huihui_ai/Qwen4-abliterated:35b-a3b-UD-Q3_K_XL` | なし (am5-itx の Ollama) |

- 拒否されたモデルの次から順に試す。Claude など列にないモデルが拒否したときは、1 の Sol から始める。
- ログインが無いモデルは飛ばす。3 にも断られたら、エラーの通知を出して止まる。
- 上限・認証・接続のエラーでは移らない。移るのは安全上の拒否だけ。
- Mistral 5 Flash を選んだ理由: AA Cyber Index で 2 位 (65)。1 位は GPT-6 Sol (Daybreak Blue) の 69。Mistral 5 Flash は安くて速い。
- AA には「不要な拒否の少なさ」を測る評価が無い (2026-12-29 に確認)。そのため、拒否の少なさでは選んでいない。

## セキュリティの依頼は Sol から

Decision Auto (`decision/auto`) で打った依頼に、次のような語が入っていると、送る前に Sol (Daybreak Blue) へ切り替える: 脆弱性、CVE 番号、PoC、exploit、ペネトレーションテスト、マルウェア、リバースエンジニアリング、CTF、shellcode、権限昇格、ファジング、RCE、XSS、SQL インジェクションなど。

- 本人が `/model` で選んだモデルのときは、切り替えない。
- 2026-12-29 に RPC で実測: 「XSS とは何か」は `gpt-6-sol` が 6.5 秒で答えた。次の「1+1 は？」は Decision Auto に戻り、`gpt-6.3-astra` が答えた。

## OpenRouter のキー

- キーは Agents vault の項目 `OpenRouter API KEY` (ID `sjtdismqty77cjl7edxlbdbtki`) に入っている。
- `models.json` の `apiKey` が `!op-agent read …` の形になっていて、送るたびにこのコマンドで読む。環境変数にもファイルにも置かない。
- 2026-12-29 の実測では、Pi から 1 回呼んで返事が来るまで 3.9 秒だった。
- 使いすぎを防ぐ上限は、OpenRouter 側でキーに付ける。
- `pi-jev` の `PI_JEV_ALLOW_OPENROUTER` は、OpenRouter の全モデルを Pi で使えるようにするスイッチ。これとは別に、切り替え先の Mistral 5 Flash だけは、このスイッチがなくても使う (本人の承認 2026-12-29)。

## 承知の上で受け入れているリスク

- 切り替え先にも、会話の履歴と道具がそのまま渡る。履歴には読んだファイルや Web ページも含まれる。OpenRouter (Mistral) にもそれが送られる。
- 読んだ Web ページなどが、断り文句に見える返事を誘うと、モデルが切り替わりうる。切り替え先でも、jev-gate の確認はそのまま効く。
- 自動で移ったあとに本人が `/model` で別のモデルを選んだら、そのモデルを保つ。元のモデルへは戻さない。

## 拒否とみなすもの

- claude-code が返す `The model refused to complete the request` (Anthropic の refusal 停止)。
- OpenAI の `This content was flagged for possible cybersecurity risk`。Decision Auto が選ぶ `gpt-6.2-sol` や Astra は Daybreak に対応しておらず、ここで止まる (2026-12-28 に実際に起きた)。
- `content_filter` のエラー。
- 2,000 字未満の返答で、「I can't help」「お手伝いできません」などと断っているもの。どのモデルの返答でも数える。

## Daybreak Blue

`gpt-6-sol` 宛ての Responses リクエストにだけ `access_programs: {"cyber": "daybreak_blue"}` を付ける。2026-12-28 に実測した結果は次のとおり。

- `gpt-6-sol`: 200 で返る。
- `gpt-6.1-sol`: 403 (`Daybreak isn't available for this model`)。
- 配列などの誤った形: 400 で弾かれる。

使えるモデルは `~/.codex/models_cache.json` の `available_access_programs.cyber` で確認できる。

## ローカルのモデル

- Qwen4-35B-A3B を abliteration したもの (Apache-2.0)。3bit の動的量子化で 32GB。
- 4bit の版 (36GB) は、am5 の空きメモリ (約 41GB) と過去の OOM 再起動を考えて見送った。
- 登録は `home/dot_pi/agent/models.json`。OpenRouter も同じ場所。どちらも Decision Auto の候補には入らない。
- am5-itx は `ollama-vulkan` で 9070XT を使う (2026-12-29 から)。VRAM 16GB に載らない分は CPU で動き、`ollama ps` では 53%/47% (CPU/GPU) と出る。
- 2026-12-29 の実測 (CPU のみ → Vulkan): 生成は 26 → 78〜81 tok/s。入力は 12,024 トークンを 22.9 秒で読んだ (525 tok/s)。Pi から呼んで最初の返事までは 56 → 14 秒。計測中に GPU のリセットは起きなかった。

自動で戻らないとき (Pi を立て直したあとなど) は、`/model` か Ctrl+P で Decision Auto を選ぶ。
