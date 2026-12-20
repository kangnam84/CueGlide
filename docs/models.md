# Model routing, registered endpoints, and context health

## Integration API
- `registry(policy=None, subscriptions=None, refresh=False, settings=None, secret_getter=None) -> list[ModelSpec]`
- `get(id, policy=None, settings=None, emit=None, session_id=None, secret_getter=None, pool=None) -> Model`
- `config_for(id, policy=None, settings=None, secret_getter=None)` (`_config` compatibility alias): OpenAI endpoint tuple `(base_url, key, model)`. **Never serialize or log this tuple**; it is for internal transport only.
- `allowed_hosts(policy)` (`_allowed_hosts` alias), `trusted_vision_hosts(policy)`.
- `probe(endpoint, policy=None, secret_getter=None)` returns `{ok, models:[str], max_model_len, latency_ms, error:{code,message_key}|null}`. Probe performs no generation. ACP is not launched by probe; its first explicitly requested chat performs the handshake.
- `resolve_id(old_id)` migrates saved family IDs: codex-local → codex-astra, gemini-lite → gemini-hydrogen, versioned model names → stable family IDs. CORE should normalize saved selections before validating against the picker.

`Model.chat(messages, tools=None, cancel=None, depth='balanced')` returns `{content, tool_calls, _reasoning}`. `_reasoning` is internal-only and must never enter SSE, history, summaries, or logs. HTTP tool proposals retain OpenAI schema; subscription CLI proposals use the shared JSON action adapter. ACP returns text with tool_calls=[] only.

## Registered endpoints — no built-in servers
The source contains no company endpoint, private URL, internal model URL, or default vLLM installation lookup. Empty settings starts with no registered endpoint. Example only:
```json
{"endpoints":[{"id":"example-server","name":"My server","kind":"openai","base_url":"https://vllm.example.invalid/v1","model":"","vision":false,"enabled":true}]}
```
For OpenAI/vLLM, base_url includes `/v1` if the server requires it. Probe appends `/models`; chat appends `/chat/completions`. An empty model selects the first returned model. `/models` max_model_len feeds context_window. API keys come only from `secret_getter(endpoint_id)` supplied by CORE's secret store; never settings.json. Probe and registry never return keys or raw provider errors.

Administrator-configured endpoints override user endpoints, including an explicit empty administrator list. `policy.model_hosts_for` supplies allowed hosts. Missing host policy derives from registered enabled endpoints; explicit host lists, including empty, remain exact. Registered vision=true HTTP endpoint hosts are the default trusted vision hosts; an explicit trusted list replaces them. Host policy and cloud_vision apply on every HTTP send. Redirects are never followed. HTTP and HTTPS are supported for user-registered URLs; URL credentials, query secrets, fragments, and non-HTTP schemes are rejected by registration validation. Built-in public Gemini uses its public provider endpoint only; an explicit admin host list must permit it.

Picker groups: ModelSpec.kind is `openai` or `acp` for "내 서버", `subscription` for 구독, `cloud` for 클라우드. Disabled entries cannot be invoked. IDs beginning claude-/codex-/gemini-/gpt- are reserved for family selectors. CORE should reject those IDs at registration.

## Latest supported model families
One rank table, `FAMILY_RANK`, controls exposure. Rank0 is hidden; unranked families are hidden. Claude: haiku0 < sonnet1 < opus2 < fable3. Codex: luna/terra/reserve/auto-review0 < sol1 < astra2. Gemini: flash-lite0 < hydrogen1 < carbon2. Add future reviewed families only to this table, and add verified pricing before enabling paid models.

Claude invokes aliases sonnet/opus/fable, independent of depth. Concrete version labels come from CLI model-catalog metadata or successful modelUsage output. Unknown versions show only the family. Codex uses the newest numeric version for Sol/Astra in the CLI model catalogue and passes that concrete ID via --model. Gemini queries paginated models.list when a key exists and selects newest ranked families supporting generateContent. Without a key, Hydrogen appears disabled as "Gemini 4 Hydrogen · 클라우드" per the UI contract.

Catalogue metadata is cached in the settings directory's model-catalog.json with updated/attempted timestamps. Startup loads it; on use after24h it refreshes. A failed refresh retains the last successful model list and retries after24h. This is refresh-on-access, not a background timer. CLI catalogues are local provider metadata snapshots, so freshness depends on the CLI updating them; aliases still resolve at invocation. Registry reads labels at render time. Subscription opt-in remains required via subscriptions.claude/codex.

Gemini key precedence: DOKKAEBI_GEMINI_KEY, then GEMINI_API_KEY in local secrets.env. The generic GEMINI_API_KEY environment variable is intentionally ignored. Standard prices verified from [Google pricing](https://aistudio.google.com/docs/pricing): gemini-4-hydrogen input$1.50/output$7.50 per million tokens; gemini-4-carbon input$4/output$20. Unknown version prices fail closed. The$100 cumulative cap remains. Request reservation uses the full supported1,048,576 input allowance plus requested output allowance; actual usage settles it. On uncertain failure, retain the reservation as estimated cost but release pending/lock. This may overestimate cost. It is not an account-wide provider budget.

## CLI isolation and AccountPool
CLI children receive an environment copy without CLAUDECODE, CLAUDE_*, ANTHROPIC_*, CODEX_*, OPENAI_*, or BB_*. Explicit DOKKAEBI_CLAUDE_CONFIG_DIR / DOKKAEBI_CODEX_HOME may supply a standalone profile; an AccountPool-selected config_dir overrides it only for that child. `_subscription_env(provider, account=None)` is the seam. No global configuration is edited and no token values are logged.

CORE injects one shared pool. Each request calls has_accounts/select once; no registered accounts means the normal default CLI login. All registered accounts unavailable is an error, not a fallback to an unregistered login. After each attempt record outcome. Only rate_limited/exhausted permits one account failover; auth errors never fail over. Unknown CLI failures fail closed. Usage-window parsing is owned by AccountPool; this adapter currently records outcomes without inferred quota percentages.

Claude: no CLI tools, no MCP server config, no project settings, max-turns1. Codex: read-only sandbox, never approval escalation, ephemeral run, no user config or subagents, major shell/browser/computer/app tool features disabled. Direct tool execution events cause response rejection; this post-event check alone cannot prove no tool ran. Revalidate CLI capabilities on upgrades. Both have a90s timeout and no vision.

## Limited model fallback
Registered OpenAI transient unavailable/timeout may switch once to an explicitly enabled subscription: Sonnet > Opus > Astra. Auth/spend/context_exceeded and generic errors do not trigger model fallback. Images never fall back to text-only CLIs. An emit callback is required to avoid invisible fallback.

Before fallback, estimate messages+tool-schema+512 framing+16384 output headroom against the destination working_window; oversize raises ContextExceeded **before** sending or emitting a switch. This conservative allowance can reject small context budgets. No same-provider automatic HTTP retry occurs. Cancellation/session_id changes stop the next attempt and discard late results.

`emit('fallback', {from_model,to_model,reason:'unavailable'|'timeout',session_id,created:ISO-UTC})` occurs immediately before the candidate request. This reports an attempted switch, not guaranteed completion. CORE binds emit/session_id and handles notification expiry. `last_model_id` records the successful model. Context-exceeded propagates to BLUE's handoff/retry-once logic.

## ACP text-only client
`cueglide/hud/acp.py` implements newline JSON-RPC ACPv1: initialize → session/new → session/prompt. Only a registered enabled ACP command is spawned, as an argv list with shell=False, sanitized env and a temporary cwd. No client filesystem or terminal capability, no MCP servers. All session/request_permission requests receive a cancelled outcome; other client requests are rejected. tool_call/tool_call_update notifications terminate the request. Only agent_message_chunk text is collected; thought chunks are not returned. Timeout/cancel kills the spawned child and waits for it.

A custom ACP agent is an executable trusted by the user who registers it. Standard ACP capabilities prevent action **through this client**, but do not OS-sandbox that executable or guarantee it cannot run independent tools or child processes. The direct ACP child is killed; arbitrary descendants are not guaranteed to terminate. Configure a text-only agent and its own sandbox. No live external ACP agent was executed in verification.

Sources: [ACP initialization](https://agentclientprotocol.com/protocol/v1/initialization), [session setup](https://agentclientprotocol.com/protocol/v1/session-setup). No bb source was copied.

## Context interface and output limits
`context_window(model_id)` uses observed provider max_model_len/inputTokenLimit or CLI catalogue context_window; unobserved models fall back to32768, labelled conservative_fallback. `working_window(model_id, context_budget=65536)` is min(provider limit,effective budget). CORE/BLUE resolve administrator precedence before passing the budget.

`estimate_tokens(messages)` approximates ASCII/3 +2/non-ASCII + structure overhead; each image reserves4096. It is not a tokenizer and has no bounded-error guarantee. Include system/schema/history when assessing health. `ContextExceeded(ModelError).code == 'context_exceeded'` maps explicit HTTP/CLI provider length errors to a fixed safe message. No provider body is exposed.

Registered Qwen models use temperature0, fast/balanced thinking=false, deep=true; image requests thinking=false. Output caps1024/4096/12000. Other OpenAI models receive standard compatible fields. Prior confirmatory synthetic comparison was A59/60,p50.439s versus B59/60,p50.357s; B was accepted by the lead's rule. Those measurements predate configurable endpoints and do not validate an arbitrary new server. The historical private-address fixtures/raw logs were removed from this public document and tests.

F10: legacy agent.py Model.__call__ had max_tokens1200. Prior n60 used4096 with no truncations, so it did not demonstrate risk at1200. No ownership-violating edit was made.

## Verification and handoff
Tests use example.invalid addresses, a loopback fake HTTP server, fake CLI output, fake ACP messages and an inert Python subprocess for timeout/cancel. No desktop input or real secret is used. Registry tests assert group/version labels and hidden low-tier families. The lead explicitly reserved live HUD access and picker screenshots for integration; this child does not access the user's HUD token/settings.

Command:
```powershell
python -m pytest tests/test_hud_models.py -q -p no:asyncio
```
Most recent result before final integration checks:
```text
......................................................                   [100%]
54 passed in 1.20s
```

## Final integration results
Latest local CLI metadata (read-only, no generation): Claude Sonnet5.5 / Opus5.5 / Fable5.2; GPT-6.2 Sol / GPT-6.3 Astra. Gemini key absent in this check: Hydrogen disabled. A temporary catalogue directory was used so this check did not alter user settings. Owned-file scan against the lead's untracked local denylist returned no matches. The repository-wide review remains REVIEW ownership.

Commands and raw final lines:
```text
python -m pytest tests/test_hud_models.py tests/test_hud_accounts.py tests/test_hud_sessions.py tests/test_sessions_handoff.py -q -p no:asyncio
79 passed in 1.74s

python -m pytest tests/test_hud_server.py -q -p no:asyncio
84 passed in 35.49s
```
Model-only current contract suite earlier in this round:
```text
python -m pytest tests/test_hud_models.py -q -p no:asyncio
54 passed in 1.20s
```
Owned changed files: cueglide/hud/models.py, cueglide/hud/acp.py, tests/test_hud_models.py, docs/models.md. No commit/push, global hook/settings changes, real desktop inputs, or bb source copies. Picker screenshot remains the lead's integration step by explicit instruction; registry group/version/hidden-family assertions passed.

## Legacy endpoint isolation correction
`models.normalize_endpoint(row)` is the single shared copy-only normalizer, also imported by CORE. It removes only openai command=null and args=[]; for ACP it removes base_url=null. Nonempty conflicts, empty-string command and args=null are not silently accepted. No user settings file is modified by MODELS.

User rows are validated independently. A malformed or duplicate row is excluded from `endpoints()` and host/vision derivation, but registry includes a safe placeholder ModelSpec with enabled=false, available=false, reason_key=endpoints.bad_endpoint. It does not block valid endpoints or Gemini/Claude/Codex rows. Labels/errors never echo malformed field values. Administrator rows still validate as one strict set and raise ModelError(code=bad_endpoint) on errors. probe uses the same normalization and does not silently drop nonempty transport conflicts.

Verification command and raw output:
```text
python -m pytest tests/test_hud_models.py -q -p no:asyncio
..............................................................           [100%]
62 passed in 1.21s
```
CORE is separately running the combined server/model regression after adopting the shared helper.

## Gemini native authentication correction (2026-12-20)
Native `/v1beta/models?pageSize=1000` uses `x-goog-api-key`; OpenAI-compatible `/v1beta/openai/chat/completions` retains Bearer authentication, as documented at https://aistudio.google.com/docs/openai. Both transports share the header selector; redirects remain forbidden. Defensive pagination keeps pageSize=1000 on subsequent pages. registry(refresh=True) forces a catalogue refresh, including recovery from an earlier failed authentication cache.

Rank groups now cover Hydrogen/Helium (1), Argon/Neon (2), Carbon (3), with Flash-Lite (0, hidden). These are product tier groups, not benchmark scores. Source: https://aistudio.google.com/docs/choosing-a-model (Hydrogen -> Helium and Argon -> Carbon/Neon upgrade paths). Unknown families stay hidden. Exact priced IDs remain gemini-4-hydrogen and gemini-4-carbon: standard input/output USD per million tokens 1.50/7.50 and 4.00/20.00, confirmed at https://aistudio.google.com/docs/pricing. No price is inferred for another ID. Helium/Argon/Neon catalogue entries are visible but unavailable with `최신 모델 단가 검증 필요` pending exact-ID price review. The $100 ledger and pre-call reservation remain enforced.

Live registry: Gemini 4 Hydrogen and Gemini 4 Carbon available; Gemini 4 Helium, Gemini 4 Argon, Gemini 4 Neon unavailable for price verification. Catalogue-only check used a temporary cache. A first chat attempt stopped before network due to the prior failed catalogue cache (`unavailable`, 0.002s); after registry(refresh=True), one short Hydrogen chat succeeded in 2.025s with content present. This used the existing usage ledger. No key, response body, or user settings were printed/modified. Runtime catalogue and usage records were updated by their ordinary APIs.

Command and raw result:
```text
python -m pytest tests/test_hud_models.py -q -p no:asyncio
................................................................         [100%]
64 passed in 1.20s
```
New fake-HTTP assertions cover native header, compatible chat header, no key in URL, page size/pagination, tier filtering, forced refresh and unpriced-ID denial.

## Empty catalogue recovery and server-path regression
The real stored Gemini entry was an empty dict with no error code. Replaying HUDServer.model_list with its exact kwargs (policy, subscriptions, settings(for_models=True), secret_getter) against a temporary catalogue and read-only user settings successfully listed Hydrogen and Carbon. Registered-endpoint probes were faked; Gemini discovery was real. The settings-derived-host hypothesis did not reproduce: the loaded administrator host list was unspecified, so the cloud host was correctly permitted.

Production _provider_catalog raises on an empty result. A separate reproducible contamination path existed in server tests: _provider_catalog was mocked to return {}, while _home and the catalogue cache were not isolated. The old cache accepted that empty response as a fresh success and wrote it to the user profile. This explains the observed shape and stale-cache behaviour; the historical writer is not independently attributable from that file alone. CORE has now isolated the server fixture's catalogue storage and key lookup.

_catalog now validates loaded and fetched catalogues. A legacy empty success is retried immediately; empty/invalid fetch results are failures, never fresh successes. Failure preserves the last good list and successful update timestamp, records error_code, and retries on the next access after 60 seconds. Explicit refresh bypasses backoff. Gemini key changes bypass backoff as well: a SHA-256 fingerprint is held only in memory, never persisted or logged; the first access in each process also verifies the current key. Successful discovery retains the 24-hour refresh period. Logs contain only an allowlisted provider and fixed error code (including auth, empty_catalog, host_not_allowed), never exception text, URLs, response bodies or credentials. Administrator host restrictions remain exact.

Regression coverage in tests/test_hud_models.py uses the actual HUDServer.model_list and settings reader with a registered synthetic endpoint, fake Gemini HTTP and a poisoned cache ({} and []). Both Hydrogen and Carbon must be available without force-refresh. Other tests cover empty-result rejection, 60-second backoff, preservation of last good data, immediate key-change recovery, secret-free logs/cache, and explicit administrator host denial. No real HUD interaction or paid generation was performed in this round.

Verification command and raw final line (after CORE test isolation):
```text
python -m pytest tests/test_hud_models.py tests/test_hud_server.py -q -p no:asyncio
167 passed in 41.73s
```
Model-only run before adding the specific host-denial code:
```text
python -m pytest tests/test_hud_models.py -q -p no:asyncio
.......................................................................  [100%]
71 passed in 2.36s
```
MODELS changed only models.py, test_hud_models.py and this document. The remaining live integration step belongs to the lead: restart the HUD so the corrected cache loader repairs the empty success entry automatically. No manual cache deletion or user settings edit is needed.

## Suite-wide credential and network isolation
The leaking test was `tests/test_hud_tools.py::test_find_uia_survives_forbidden_vision_and_zero_width_window_titles`. With a synthetic key and external sockets blocked before connection, its background `hud-vision-find` worker reproduced this path: `_ensure_vision` -> `check_vision_policy` -> `model_host` -> `models.config_for` -> Gemini catalogue -> native models GET. No real credentials or external transmission were used for this reproduction. The original catalogue discovery consumes API requests; paid generation was not observed in this trace.

The authorized new `tests/conftest.py` autouse fixture redirects LOCALAPPDATA and models._home to a separate temporary runtime directory, stubs _gemini_key to empty (tests may explicitly override), clears catalogue/registry/credential/HTTP caches, and closes pooled HTTP connections at teardown. Socket create_connection, connect and connect_ex permit only localhost and numeric loopback addresses. Denied attempts are recorded and fail teardown even if a background thread catches or obscures the original exception. CORE retained its additional server fixture isolation. This fixture applies to tests/; benchmark/regressions is also included in validation but is outside its directory scope.

The first complete run found one fixture interference: a dry-run test requires its tmp_path to stay empty. Moving model runtime storage to tmp_path_factory resolved that issue without changing the dry-run test or product files.

Final commands and raw result lines:
```text
python -X dev -W error::ResourceWarning -m pytest tests benchmark/regressions -q -p no:asyncio
1293 passed, 19 skipped in 83.35s (0:01:23)

python -m pytest tests/test_no_internal_hosts.py -q -p no:asyncio
22 passed in 1.52s
```
Changed files for this round: tests/conftest.py (new, explicitly authorized), docs/models.md. No changes to other owners' tests, real settings, or model implementation. The synthetic-key diagnostic intentionally exposed a background-thread warning; the final isolated full run emitted no warning summary.
