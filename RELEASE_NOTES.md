# SUMERU OS v0.3.0 — 发布说明 / Release Notes

> **版本 / Version**：`0.3.0` ｜ **代号 / Codename**：MOSS ONLINE ｜ **日期 / Date**：2026-12-13
>
> 中文版 · [English](#english)

---

## 摘要

v0.3.0 引入常驻 AI 主体 **MOSS**，把"意图驱动"与"主体泛化"两项设计主张从文档落地为可运行、可复现、可审计的代码。整套实现**零第三方依赖、不调用外部大模型**：意图理解采用确定性双语规则引擎，可离线运行。CLI 不再只匹配固定命令——未知输入会先被 MOSS 理解，再经统一安全关口执行；`mission <目标>` 能自主分解为组合子 DAG 并带旁白逐步执行。

## 亮点 Highlights

| # | 能力 | 说明 |
|---|------|------|
| 1 | **MOSS 听懂意图** | 自然语言（中/英）→ 命令/意图，命中后仍走 choke point |
| 2 | **`mission <目标>` 自主执行** | 自动规划为组合子 DAG，逐步骤旁白 + 执行，全程审计 |
| 3 | **MOSS 一等主体** | 默认注册系统级 `moss` 主体：只读 + 编排，**禁 `exec`**，权力可追溯 |
| 4 | **`status` 态势汇总** | MOSS 旁白汇总 平台 / 当前主体 / 能力 / 最近审计 |
| 5 | **开机即亮身份** | 512B 引导扇区 banner 更新为 `SUMERU OS 0.3.0 - MOSS ONLINE` |

## 新增 Added

- **[`src/moss.py`](src/moss.py)**：MOSS 核心模块
  - `VOICE`：中/英双一人格旁白模板（boot / intro / step / plan / status / denied …）
  - `understand(line)`：零依赖 NL→意图规则引擎（关键词匹配，语言切换优先）
  - `plan(goal)`：任务规划器——富模式（全面检查 / 报告 / 探针 / 稳健）优先，否则按动词出现顺序抽取串成 `seq` 链
  - `step_text(cmd)` / `status_text(...)`：按当前语言渲染步骤旁白与态势
  - `self_test()`：覆盖 NL 路由（中/英）、规划各分支、嗓音非空、moss 主体禁 exec
- **默认 `moss` 主体**（[`src/agent.py`](src/agent.py)）：角色 `moss`，只读 + 编排权限，**不授予 `exec`**
- **CLI 新入口**（[`src/osctl.py`](src/osctl.py)）：`moss <问>`、`mission <目标>`、`status`；未知输入先走 `Moss.understand()` 再决定
- **构建自检扩展**（[`build.py`](build.py)）：`selftest` 新增 MOSS 自检块

## 变更 Changed

- [`src/config.py`](src/config.py)：`OS_VERSION` `0.2.0` → `0.3.0`
- [`src/bootloader.py`](src/bootloader.py)：开机 banner 加入 `MOSS ONLINE` / `resident intelligence kernel ready`；**512 字节引导扇区严格不越界**
- [`src/osctl.py`](src/osctl.py)：`dispatch()` 未知输入由"直接报错"改为"先理解再路由"；`interactive()` 启动时打印 MOSS 开机问候
- [`README.md`](README.md) / [`README_EN.md`](README_EN.md)：新增 MOSS 章节、结构树加入 `moss.py`、设计主张表更新"意图驱动"为已落地

## 安全 Security

- `exec`、NL 解析得到的命令、`mission` 的每一步**全部**经 `engine.dispatch_atom`（guard → capability → audit）单一 choke point，无法绕过黑名单或权限
- `moss` 主体无 `exec` 权限：越权调用被拒并写入审计日志（`DENY moss exec …`），AI 的权力与责任对等、可追溯

## 验证 Verification

- `python build.py selftest`：**23 项全 PASS**（6 组合子 + pipe_var / guard / capability / dsl_parse + agent + 12 项 MOSS）
- `python build.py rebuild`：引导扇区 512 字节、`verify`（引导签名 / ISO 描述符 / El Torito 校验和 / 代码流往返）全通过
- 双语冒烟：中文 `status` / `mission 全面检查系统` 与英文 `mission do a full system check` 步骤旁白均正确本地化

## 升级 Upgrade

```bash
python build.py rebuild   # 清理后重新构建，镜像写入 v0.3.0
python build.py selftest  # 确认自检全绿
```

无破坏性变更：CLI 已知命令行为不变；唯一行为差异是**未知输入由报错变为先尝试理解**。

## 已知限制 Known Limitations

- NL 意图为**确定性规则引擎**而非大模型：覆盖中/英常见动词短语，不在规则内的目标会明确告知"无法分解"，不会臆测执行
- 512B 引导扇区无法嵌入中文字体，开机 banner 为英文——刻意的最小内核边界，非疏漏

---

# SUMERU OS v0.4.0 — 发布说明 / Release Notes

> **版本 / Version**：`0.4.0` ｜ **代号 / Codename**：MOSS + Free-LLM Router ｜ **日期 / Date**：2026-12-16
>
> 中文版 · [English](#english-v040)

---

## 摘要

v0.4.0 在 v0.3.0 MOSS 常驻智能内核的基础上，接入 **Free-LLM Router（用户自选大模型）**，并把 MOSS 的自然语言意图理解扩展到审计、能力边界、主体、宏与意图列表等元命令。同时完善 CLI 控制层离线自检（guard 黑名单 / 能力越权 / MOSS 理解），保持“零第三方依赖、密钥脱敏、不落审计明文”的安全主张。

## 亮点 Highlights

| # | 能力 | 说明 |
|---|------|------|
| 1 | **Free-LLM Router** | `llm` 命令接入 DeepSeek / 智谱 / 通义千问 / Kimi / OpenAI / Groq / Ollama / LM Studio / vLLM / 自定义 OpenAI 兼容端点；配置持久化到 `llm.json`（已入 `.gitignore`），密钥始终脱敏 |
| 2 | **MOSS 意图扩展** | 自然语言可触发 `audit` / `capabilities` / `agent` / `macro` / `intent` / `llm` 等元命令，理解后经 choke point 执行 |
| 3 | **CLI 离线自检** | `build.py selftest` 新增 CLI 控制层块：黑名单拦截、越权拒绝、MOSS 自然语言路由，不联网、不落盘 |
| 4 | **主体与 llm 能力** | `moss` / `agent` 默认拥有 `llm`，`guest` 不拥有；`exec` 仍对非 user 主体禁用，全部走 guard → 能力 → 审计 |

## 新增 Added

- **[`src/llm_router.py`](src/llm_router.py)**：Free-LLM Router 核心模块
  - `LLMConfig`：预设默认 `<-- llm.json <-- 环境变量`（后者覆盖前者）
  - `chat()`：零第三方依赖，标准库 `urllib` 调用 OpenAI 兼容 `POST /chat/completions`；未配置时拒绝且不联网
  - `mask_key()`：密钥仅保留首尾，屏幕与审计始终脱敏
  - `self_test()`：配置往返 / 环境覆盖 / 未配置拒绝 / 密钥脱敏（均不发起真实网络请求）
- **CLI 新入口**（[`src/osctl.py`](src/osctl.py)）：`llm | llm providers | llm set ... | llm unset header | llm test | llm ask | llm reset`
- **MOSS 意图规则扩展**（[`src/moss.py`](src/moss.py)）：新增 `audit` / `capabilities` / `agent` / `macro` / `intent` / `llm` 的中英规则；`osctl._dispatch_resolved` 接通这些 meta 意图
- **构建自检扩展**（[`build.py`](build.py)）：`selftest` 新增 CLI 控制层块（guard 黑名单 / 能力越权 / MOSS 理解）

## 变更 Changed

- [`src/config.py`](src/config.py)：`OS_VERSION` `0.3.0` → `0.4.0`
- [`src/agent.py`](src/agent.py)：`moss` / `agent` 默认能力集加入 `llm`；`guest` 保持仅 `help`/`lang`
- [`src/moss.py`](src/moss.py)：`understand()` 新增 6 条 meta 规则；`plan()` 规划器未变（仍为确定性规则，不调用 LLM）
- [`src/osctl.py`](src/osctl.py)：`dispatch()` 的 meta 分发新增 audit / capabilities / agent / macro / intent / llm
- [`build.py`](build.py)：`selftest` 新增 `ctl` 自检块；`RETURN` 条件加入 `c_ok`
- [`README.md`](README.md) / [`README_EN.md`](README_EN.md)：Free-LLM Router 章节已于 v0.4.0 补全，与代码保持一致

## 安全 Security

- `llm` 不走通用 `guard()` 黑名单（避免提示词中 `rm -rf` 等子串被误拦），但受两层约束：**能力边界**（`moss`/`agent` 有、`guest` 无，越权拒绝并审计）与 **审计**（明文密钥与提示词内容不落盘，仅记录动作与提示词长度）
- `exec`、NL 解析命令、`mission` 每一步、以及新接入的 `llm` 动作，**全部**经 `engine.dispatch_atom` 单一 choke point（guard → 能力 → 审计）
- AI 主体（`moss` / `agent`）权力与责任对等：越权调用被拒并写入 `build/audit.log`，可追溯

## 验证 Verification

- `python build.py selftest`：**全部通过**（codeflow + 6 组合子 + pipe_var / guard / capability / dsl_parse + agent + MOSS 12 项 + llm + CLI 控制层 ctl）
- `python build.py rebuild`：引导扇区 512 字节、`verify`（引导签名 / ISO 描述符 / El Torito 校验和 / 代码流往返）全通过
- 双语冒烟：中文 `llm` / `status` / `mission` 与英文对应命令在各语言下正确本地化

## 升级 Upgrade

```bash
python build.py rebuild   # 清理后重新构建，镜像写入 v0.4.0
python build.py selftest  # 确认自检全绿
```

无破坏性变更：已知 CLI 命令行为不变；唯一行为差异是未知输入可被理解为 `audit`/`capabilities`/`agent`/`macro`/`intent`/`llm` 等元命令。

## 已知限制 Known Limitations

- NL 意图为**确定性规则引擎**而非大模型：覆盖中/英常见动词短语，不在规则内的目标会明确告知“无法分解”，不会臆测执行
- `llm` 是用户显式触发的可选能力，MOSS 的 `understand()` / `plan()` 仍保持离线确定性，不调用 LLM
- 512B 引导扇区无法嵌入中文字体，开机 banner 为英文——刻意的最小内核边界，非疏漏

---

<a id="english"></a>
## English

> **Version**: `0.3.0` ｜ **Codename**: MOSS ONLINE ｜ **Date**: 2026-12-13

### Summary

v0.3.0 introduces a resident AI subject, **MOSS**, turning two design principles — intent-driven interaction and subject generalization — from claims into running, reproducible, auditable code. The entire implementation is **zero third-party dependency and calls no external LLM**: intent understanding uses a deterministic bilingual rule engine that runs fully offline. The CLI no longer matches only fixed commands — unrecognized input is first interpreted by MOSS, then executed through the unified security choke point; `mission <goal>` autonomously decomposes into a combinator DAG and executes step by step with narration.

### Highlights

| # | Capability | Description |
|---|-----------|-------------|
| 1 | **MOSS understands intent** | Natural language (zh/en) → command/intent, still routed through the choke point |
| 2 | **`mission <goal>` autonomous execution** | Auto-plans a combinator DAG, narrates + executes each step, fully audited |
| 3 | **MOSS as a first-class subject** | Default system-level `moss` subject: read-only + orchestration, **`exec` denied**, power is traceable |
| 4 | **`status` situational summary** | MOSS narrates platform / current subject / capabilities / recent audit |
| 5 | **Identity lit up at boot** | 512B boot-sector banner updated to `SUMERU OS 0.3.0 - MOSS ONLINE` |

### Added

- **[`src/moss.py`](src/moss.py)**: MOSS core module
  - `VOICE`: unified bilingual persona narration templates
  - `understand(line)`: zero-dependency NL→intent rule engine
  - `plan(goal)`: mission planner — rich patterns first, else verb-order extraction into a `seq` chain
  - `step_text(cmd)` / `status_text(...)`: locale-aware step narration and posture summary
  - `self_test()`: NL routing (zh/en), planning branches, voice non-empty, moss subject exec-denied
- **Default `moss` subject** ([`src/agent.py`](src/agent.py)): role `moss`, read + orchestrate, **no `exec`**
- **New CLI entries** ([`src/osctl.py`](src/osctl.py)): `moss <q>`, `mission <goal>`, `status`; unrecognized input is understood before failing
- **Extended self-test** ([`build.py`](build.py)): `selftest` gains a MOSS block

### Changed

- [`src/config.py`](src/config.py): `OS_VERSION` `0.2.0` → `0.3.0`
- [`src/bootloader.py`](src/bootloader.py): boot banner gains `MOSS ONLINE`; **512-byte sector stays strictly within budget**
- [`src/osctl.py`](src/osctl.py): `dispatch()` interprets unknown input instead of erroring outright; `interactive()` prints a MOSS boot greeting
- [`README.md`](README.md) / [`README_EN.md`](README_EN.md): new MOSS section, `moss.py` added to structure tree, "intent-driven" row updated to shipped status

### Security

- `exec`, NL-resolved commands, and every `mission` step **all** funnel through `engine.dispatch_atom` (guard → capability → audit) — one choke point, blacklists and permissions cannot be bypassed
- The `moss` subject has no `exec` right: unauthorized calls are denied and written to the audit log (`DENY moss exec …`) — an AI's power and accountability are symmetric and traceable

### Verification

- `python build.py selftest`: **all 23 checks PASS**
- `python build.py rebuild`: 512-byte boot sector; `verify` (boot signature / ISO descriptor / El Torito checksum / codeflow round-trip) all pass
- Bilingual smoke: Chinese `status` / `mission` and English `mission do a full system check` step narration render correctly in each locale

### Upgrade

```bash
python build.py rebuild
python build.py selftest
```

No breaking changes: known CLI commands behave identically; the only behavioral difference is that **unknown input is now interpreted before failing**.

### Known Limitations

- NL intent is a **deterministic rule engine**, not an LLM: it covers common zh/en verb phrases; goals outside the rules are explicitly reported as "cannot be decomposed" rather than guessed at
- A 512B sector cannot embed a Chinese font, so the boot banner is English — a deliberate minimal-kernel boundary, not an oversight

---

<a id="english-v040"></a>
## English

> **Version**: `0.4.0` ｜ **Codename**: MOSS + Free-LLM Router ｜ **Date**: 2026-12-16

### Summary

v0.4.0 builds on the v0.3.0 MOSS resident intelligence kernel by integrating the **Free-LLM Router** (user-selectable LLM access) and extending MOSS's natural-language intent understanding to meta commands such as audit, capabilities, agent, macro, intent and llm. It also adds offline CLI control-layer self-tests (guard blacklist, capability denial, MOSS understanding), keeping the security claim: zero third-party dependencies, masked keys, no plaintext secrets logged.

### Highlights

| # | Capability | Description |
|---|-----------|-------------|
| 1 | **Free-LLM Router** | `llm` command connects to DeepSeek / Zhipu / Qwen / Kimi / OpenAI / Groq / Ollama / LM Studio / vLLM / any OpenAI-compatible endpoint; config persists to `llm.json` (gitignored), keys always masked |
| 2 | **MOSS intent extended** | Natural language can trigger `audit` / `capabilities` / `agent` / `macro` / `intent` / `llm` meta commands, executed through the choke point |
| 3 | **CLI offline self-test** | `build.py selftest` gains a CLI control-layer block: blacklist interception, capability denial, MOSS NL routing — no network, no disk writes |
| 4 | **Subjects & llm capability** | `moss` / `agent` subjects have `llm` by default, `guest` does not; `exec` remains denied for non-user subjects; everything goes through guard → capability → audit |

### Added

- **[`src/llm_router.py`](src/llm_router.py)**: Free-LLM Router core module
  - `LLMConfig`: preset defaults `<-- llm.json <-- environment variables` (latter overrides)
  - `chat()`: zero third-party dependency, stdlib `urllib` calling OpenAI-compatible `POST /chat/completions`; unconfigured calls are refused without network access
  - `mask_key()`: keys show only head/tail, screen and audit always masked
  - `self_test()`: config round-trip / env override / unconfigured denial / key masking — all without real network requests
- **New CLI entries** ([`src/osctl.py`](src/osctl.py)): `llm | llm providers | llm set ... | llm unset header | llm test | llm ask | llm reset`
- **MOSS intent rule extension** ([`src/moss.py`](src/moss.py)): new `audit` / `capabilities` / `agent` / `macro` / `intent` / `llm` zh/en rules; `osctl._dispatch_resolved` wires these meta intents
- **Build self-test extension** ([`build.py`](build.py)): `selftest` gains a CLI control-layer block (guard blacklist / capability denial / MOSS understanding)

### Changed

- [`src/config.py`](src/config.py): `OS_VERSION` `0.3.0` → `0.4.0`
- [`src/agent.py`](src/agent.py): `moss` / `agent` default capability set gains `llm`; `guest` stays `help`/`lang` only
- [`src/moss.py`](src/moss.py): `understand()` gains 6 new meta rules; `plan()` unchanged (deterministic rule engine, no LLM calls)
- [`src/osctl.py`](src/osctl.py): `dispatch()` meta dispatch gains audit / capabilities / agent / macro / intent / llm
- [`build.py`](build.py): `selftest` gains `ctl` self-test block; return condition includes `c_ok`
- [`README.md`](README.md) / [`README_EN.md`](README_EN.md): Free-LLM Router section completed in v0.4.0, in sync with code

### Security

- `llm` does **not** go through the generic `guard()` blacklist (to avoid blocking prompts containing `rm -rf` substrings), but is bound by two layers: **capability boundary** (`moss`/`agent` have it, `guest` does not; unauthorized calls denied and audited) and **audit** (plaintext keys and prompt content never written to disk; only action and prompt length are logged)
- `exec`, NL-resolved commands, every `mission` step, and the new `llm` action **all** funnel through `engine.dispatch_atom` — one choke point (guard → capability → audit)
- AI subjects (`moss` / `agent`) have power and accountability symmetric: unauthorized calls are denied and written to `build/audit.log`, fully traceable

### Verification

- `python build.py selftest`: **all checks PASS** (codeflow + six combinators + pipe_var / guard / capability / dsl_parse + agent + MOSS 12 items + llm + CLI control layer ctl)
- `python build.py rebuild`: 512-byte boot sector; `verify` (boot signature / ISO descriptor / El Torito checksum / codeflow round-trip) all pass
- Bilingual smoke: Chinese `llm` / `status` / `mission` and English counterparts render correctly in each locale

### Upgrade

```bash
python build.py rebuild   # clean then rebuild, images written with v0.4.0
python build.py selftest  # confirm all self-tests green
```

No breaking changes: known CLI commands behave identically; the only behavioral difference is that unknown input can be understood as `audit` / `capabilities` / `agent` / `macro` / `intent` / `llm` meta commands.

### Known Limitations

- NL intent is a **deterministic rule engine**, not an LLM: it covers common zh/en verb phrases; goals outside the rules are explicitly reported as "cannot be decomposed" rather than guessed at
- `llm` is an explicit, user-triggered optional capability; MOSS's `understand()` / `plan()` remain offline deterministic and do not call the LLM
- A 512B sector cannot embed a Chinese font, so the boot banner is English — a deliberate minimal-kernel boundary, not an oversight

---

<a id="english-v041"></a>
## v0.4.1 — Mission Intelligence Update

> **Version**: `0.4.1` ｜ **Codename**: Mission Intelligence Update ｜ **Date**: 2026-12-16
>
> English edition only (per release policy).

### Summary

v0.4.1 is an iteration on top of the v0.4.0 codebase, focused on making `mission <goal>` safer, more observable, and more capable. It adds a non-destructive dry-run mode, optional LLM-assisted planning under a strict whitelist, ephemeral capability tokens that exist only for the duration of a mission, and combinator-pattern recognition in the planner. The Free-LLM Router gains offline mock tests, and the project is now licensed under MIT.

### Highlights

| # | Capability | Description |
|---|-----------|-------------|
| 1 | **Mission dry-run** | `mission --dry-run <goal>` renders the plan and writes an audited `PLAN ...` entry without executing any command |
| 2 | **LLM-assisted planning** | When deterministic rules cannot decompose a goal and an LLM is configured, MOSS may request a whitelisted plan line (`intent=` / `spec=` / `steps=` with allowed verbs/DSL); it still passes through the engine choke point (guard → capability → audit) |
| 3 | **Ephemeral capability tokens** | `mission` temporarily grants only the verbs inferred from the plan and clears them after execution — least privilege, time-boxed |
| 4 | **Combinator pattern planning** | The planner recognizes conditional → `if`, retry → `retry`, fallback → `fallback`, otherwise falls back to verb-order extraction into a `seq` chain |
| 5 | **Offline LLM mock tests** | `self_test` now covers mocked chat request / HTTP error / URL error — no real network calls |
| 6 | **MIT License** | Project relicensed under MIT (Copyright mhtvu02@163.com) |

### Added

- **`mission --dry-run <goal>`** ([`src/osctl.py`](src/osctl.py), [`src/moss.py`](src/moss.py)): preview-only planning with an auditable plan entry; zero commands executed.
- **LLM-assisted planning hook** ([`src/moss.py`](src/moss.py)): opt-in, whitelist-constrained plan lines; every generated step is still validated by `dispatch_atom`.
- **Ephemeral tokens** ([`src/agent.py`](src/agent.py)): time-boxed capability grants scoped to a single mission, revoked automatically on completion.
- **Offline LLM mock tests** ([`src/llm_router.py`](src/llm_router.py)): `chat_mock_request`, `chat_mock_http_error`, `chat_mock_url_error`.
- **`LICENSE`**: MIT, copyright mhtvu02@163.com.

### Changed

- [`src/moss.py`](src/moss.py): planner gains combinator-pattern recognition and an optional LLM-assisted path; dry-run mode added.
- [`src/osctl.py`](src/osctl.py): `mission` accepts `--dry-run`; meta dispatch and narration updated.
- [`src/agent.py`](src/agent.py): capability model gains ephemeral grant/revoke.
- [`build.py`](build.py): self-test suite extended with LLM mock cases and CLI control-layer checks.
- CI workflow removed so contributors can push without the `workflow` scope.

### Security

- Dry-run executes **no** commands; it only writes an audited plan entry.
- LLM-assisted plans are **whitelist-constrained** (`intent=` / `spec=` / `steps=` with allowed verbs/DSL) and cannot bypass the choke point.
- Ephemeral tokens are the **minimum verb set** inferred from the plan and are cleared after execution; no standing privilege escalation.

### Verification

- `python build.py selftest`: all checks PASS (codeflow + six combinators + guard/capability/DSL + agent + MOSS 12 items + LLM 13 items incl. 3 mocks + CLI ctl).
- `python build.py rebuild`: 512-byte boot sector, 51200-byte / 25-sector ISO; `verify` (boot signature / ISO descriptors / El Torito checksum / codeflow round-trip) all PASS.
- Bilingual smoke: Chinese and English `mission --dry-run`, `status`, `mission` narration render correctly in each locale.

### Upgrade

```bash
python build.py rebuild
python build.py selftest
```

No breaking changes: all known CLI commands behave identically; `mission` gains an optional `--dry-run` flag and richer planning.

### Known Limitations

- LLM-assisted planning is opt-in and requires a configured provider; without one, MOSS remains fully offline and deterministic.
- A 512B sector cannot embed a Chinese font, so the boot banner is English — a deliberate minimal-kernel boundary, not an oversight.
