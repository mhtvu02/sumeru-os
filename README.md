# SUMERU OS

**English** · [中文版（翻译）](#chinese)

> *Sumeru contains a mustard seed* — a minimal kernel carrying the vision of computing in the AI era.

SUMERU is a **zero-dependency, bootable, interactive** minimal operating-system prototype. The boot kernel is exactly 512 bytes; the disc image is 50 KB. Source code is stored as a proprietary "codeflow" stream, readable only by those holding the key. This project is also an executable statement of what an operating system should become in the AI era.

---

## I. What an OS Should Be in the AI Era

Since its inception, the operating system has been defined as *resource manager + application runtime*. That definition is being reshaped by three forces:

### 1. Subject Restructuring: from "human uses machine" to "human and agents coexist"

The traditional OS has one subject — the **human** — and processes are merely proxies. When agents become a persistent second subject, the OS must give them first-class abstractions:

- **Subject identity**: an agent should carry an auditable identity, not inherit the user's full privileges;
- **Delegation chain**: each tool call should carry a traceable authorization chain, not blanket privilege inheritance;
- **Capability boundary**: files, devices and networks visible to an agent should be declarable and revocable.

Current OS permission models are binary (user ↔ process) and cannot naturally express multi-level delegation — user delegates to agent, agent delegates to tool. This is a **primitive gap** that AI-era operating systems must close.

### 2. Interaction Restructuring: from commands and GUIs to intent-driven

The CLI requires the user to master syntax; the GUI requires the user to understand interface metaphors. Both assume the user knows *how*. The dominant interaction of the AI era is **intent-driven**: the user states *what*, and the system plans the path.

This does not mean the CLI disappears. On the contrary — because it is **composable, scriptable and verifiable**, the CLI becomes the preferred interface through which agents invoke system capabilities. SUMERU retains and strengthens the CLI for exactly this reason: natural language is the intent layer, the CLI is the execution layer, and the two collaborate rather than replace each other.

### 3. Form Restructuring: minimal, portable, composable on demand

AI-era workloads are highly distributed — from cloud compute clusters to edge sensors. The OS should shift from "large monolithic installer" to **a composable set of components**:

- **Minimalism**: the kernel handles only boot and scheduling; features load as modules on demand;
- **Portability**: the image is small enough to travel on a USB stick or embedded medium;
- **Self-description**: components carry their own capability declarations for automatic assembly.

SUMERU's 512-byte boot kernel and 50 KB image are the smallest verification of this thesis: not a feature-stripped OS, but a **proof that minimal form can still carry complete interaction**.

### Design Principles

| Principle | Implementation in this project |
|---|---|
| Subject generalization: agents as first-class citizens | the `agent` model gives auditable identity + capability boundary + delegation chain + append-only audit; `exec` and all actions funnel through one choke point so blacklists and permissions cannot be bypassed |
| Intent-driven: natural language → system calls | MOSS's zero-dependency rule engine resolves natural language to commands/intents (`understand()`); unrecognized input is interpreted before failing; `mission <goal>` auto-decomposes into a combinator DAG and executes step by step with narration |
| Minimal kernel: only essential abstractions | 512-byte real-mode boot sector with display and keyboard drivers only |
| Portable: free of toolchains | Pure Python, zero-dependency generation of ISO and boot sector; rebuildable anywhere |
| Source sovereignty: controlled code distribution | CodeFlow stream encoding; source stored as乱码-like bytes, key-holders only |
| AI integration: user-selectable LLM | Free-LLM Router (`llm_router.py`) ships presets for mainstream OpenAI-compatible providers; users pick provider / key / endpoint; zero-dependency, keys are masked and never logged, calls are gated by subject capability |

## Project Structure

```
G:\os\
├── README.md             this document (bilingual, anchor switch)
├── build.py              build / verify / selftest / control-layer entry
├── src\
│   ├── config.py         identity, version, codeflow key
│   ├── codeflow.py       proprietary codeflow codec
│   ├── bootloader.py     hand-written x86 real-mode boot sector in pure Python
│   ├── iso9660.py        ISO9660 + El Torito builder
│   ├── osctl.py          cross-platform CLI control layer (bilingual)
│   ├── control.py        combinatorial control engine (six combinators)
│   ├── agent.py          agent identity / capability boundary / delegation chain / audit
│   ├── moss.py           MOSS resident intelligence kernel: NL intent / voice / orchestration
│   └── llm_router.py     Free-LLM Router: multi-provider LLM access (zero-dep / key masked)
├── build\                intermediate artifacts (boot.bin, kernel.stream, audit.log)
└── dist\                 bootable images (SUMERU.iso, SUMERU.img)
```

## Quick Start

```bash
python build.py selftest    # codeflow + combinator + agent + MOSS self-tests
python build.py build       # build images
python build.py verify      # byte-level verification
python build.py ctl [zh|en] # enter CLI control layer (interactive REPL)
python build.py rebuild     # clean then rebuild
python build.py clean       # remove build/ and dist/
```

The boot image `dist\SUMERU.img` (512 bytes) can be written directly to a USB master boot record. The disc image `dist\SUMERU.iso` is El Torito no-emulation, suitable for virtual machines or burning.

## Bilingual CLI

The control layer is bilingual. Switch at runtime:

```
sumeru> help
sumeru> lang en      # switch to English
sumeru> lang zh      # switch to Chinese
```

All prompts, help text and system-information labels follow the selected language.

## Boot-Time Keys

The 512-byte boot sector uses symbol keys, language-neutral by design:

| Key | Function |
|---|---|
| `h` | help |
| `v` | version & kernel info |
| `c` | clear screen |
| `q` | halt |

## Innovative Combinatorial Control

SUMERU goes beyond mapping OS capabilities to commands — it makes commands **composable, reusable, conditional and fault-tolerant**. The core is `src/control.py`, a combinator engine with six combinators:

| Combinator | Semantics | CLI example |
|---|---|---|
| Sequence | run in order, all must succeed | `macro define boot os\|sysinfo` (bare `a\|b` defaults to sequence) |
| Pipe | feed previous output as `$PIPE` into next | `macro define p pipe os\|sysinfo` |
| Parallel | concurrent execution via thread pool | `macro define probe parallel os\|sysinfo\|help` |
| Conditional | predicate-driven branch (e.g. `os=windows`) | `macro define r if os=windows then sysinfo else os` |
| Retry | exponential-backoff retry on failure | `macro define rl retry ls 3` |
| Fallback | switch to alternate chain on primary failure | `macro define fb fallback badcmd\|os` |

All six combinators are constructible from the CLI via `macro define <name> <combinator DSL>` (`seq`/`pipe`/`parallel`/`if`/`retry`/`fallback`), not only through the engine API. Predicates support `os=`/`not_os=`/`contains=` (checks `$PIPE`)/`pipe_empty`/`pipe_nonempty`/`always`/`never`.

Built-in intent templates (natural-language intent → combinator flow): `inspect`, `report`, `probe`, `robust_ls`.

```
sumeru> combinators
sumeru> macro define probe os|sysinfo
sumeru> macro run probe
sumeru> intent list
sumeru> intent inspect
```

The engine ships a self-test covering all six combinators (`python build.py selftest`).

### Failure Modes and Anti-pattern Blacklist

The control layer explicitly encodes failure modes in a three-part form (trigger → first fix → last-resort fallback), and interposes a `guard()` checkpoint before every atom dispatch:

| Trigger | First fix | Last-resort fallback |
|---|---|---|
| Atom dispatch raises | `dispatch_atom` catches, returns failed Result | Retry retries or Fallback switches chain |
| All Retry attempts fail | return last failure Result | upper Fallback takes over or reports to user |
| Fallback primary fails | log and switch to alternate | alternate also fails -> overall failure |
| Parallel partial failure | collect all, `all()` decides | errors written to error field |

Dangerous commands are blocked at the checkpoint. Blacklist: `rm -rf`, `format`, `del /f`, `shutdown`, `mkfs`.

```
sumeru> failure-modes
sumeru> blacklist
```

## Agents as First-Class Citizens (Subject Generalization)

SUMERU turns the opening thesis into code: an agent no longer inherits the user's full privileges. It becomes a first-class subject with **identity, a capability boundary and a delegation chain**, and every governed action is written to an **append-only audit log** (`build/audit.log`).

All action commands (`os`/`sysinfo`/`ls`/`exec`, plus the atoms inside macros and intents) funnel through a single `dispatch_atom` choke point, in this order:

1. `guard()` blacklist interception (`rm -rf` / `format` / `del /f` / `shutdown` / `mkfs`);
2. capability check (is the current subject allowed this verb?);
3. execution;
4. audit entry (who, delegation chain, command, success, note).

So `exec` can no longer bypass the security checks — the key gap closed in v0.2.0.

### Default subjects

| Subject | Role | Capabilities |
|---|---|---|
| `user` | owner | all (still subject to the blacklist) |
| `agent` | assistant | read-only + orchestration (`os`/`sysinfo`/`ls`/`macro`/`intent`…), **`exec` denied** |
| `guest` | untrusted | `help`/`lang` only |

### Commands

```
sumeru> agent                       show current subject (identity / caps / chain)
sumeru> agent list                  list all subjects
sumeru> agent switch agent          switch the current subject
sumeru> agent create bot helper ls,os delegate user
                                    register bot: role helper, caps ls+os, delegated from user
sumeru> agent revoke bot os           revoke bot's permission on os (revoke a single capability)
sumeru> capabilities                show commands the current subject may run
sumeru> audit [n]                     show last n audit entries (default 20)
sumeru> audit agent bot               filter audit records by subject
sumeru> audit cmd ls                  filter audit records by command
sumeru> audit deny                    show only denied records
```

### Example: delegation chain + denial + audit

```
sumeru> agent create bot helper ls,os delegate user
Registered subject: bot (role=helper)
sumeru> agent switch bot
Switched to subject: bot
sumeru> exec echo hi
subject bot is not allowed to run: exec (type 'capabilities' to view permissions)
sumeru> ls .
...
sumeru> audit 5
[..] OK   user -> bot  ls .
[..] DENY user -> bot  exec echo hi  (denied: capability)
```

The `user -> bot` in each audit entry is the delegation chain — traceability for "the user delegated to an agent".

**What NOT to do** (anti-patterns): `exec` now goes through the `guard()` choke point and cannot bypass the blacklist; still, do not define non-recoverable destructive chains in macros, and do not apply `Retry` to non-idempotent operations. These are deliberate exclusions, not missing features.

## MOSS: the Resident Intelligence Kernel

Since v0.3.0, SUMERU ships a built-in resident AI subject, **MOSS**, turning "intent-driven" and "subject generalization" from claims into running code. MOSS lives in `src/moss.py` and is **zero third-party dependency, no external LLM** — intent understanding uses deterministic bilingual rules, so it is offline-capable, reproducible, and auditable.

### 1. Understanding intent: natural language → command / intent

The CLI no longer matches only fixed commands. Any unrecognized input is first sent to `Moss.understand()`. Once resolved, it still executes through the unified choke point (guard → capability → audit), so the security model is never compromised:

```
sumeru> show me the system info
MOSS: Intent understood, resolved to: sysinfo.
<system info output>
sumeru> what platform is this
MOSS: Intent understood, resolved to: os.
```

### 2. Autonomous decision & execution: `mission <goal>`

State a goal and MOSS decomposes it into a combinator DAG, then executes it step by step with narration — the core experience of "MOSS decides and acts on its own":

```
sumeru> mission do a full system check
MOSS: Execution plan generated (3 steps): seq os|sysinfo|ls .
MOSS: Performing detect platform adapter ...
Detected platform adapter: windows
MOSS: Performing read system information ...
...
MOSS: Performing list working directory ...
...
MOSS: Execution complete.
```

Advanced behaviors (still secure/offline-capable):
- `mission --dry-run <goal>`: show the plan only (writes an audited `PLAN ...` entry; no commands executed).
- If rules cannot decompose and LLM is configured, MOSS may request a **whitelisted plan line** (`intent=`/`spec=`/`steps=` with allowed verbs/DSL), which is still executed via the engine choke point (guard → capability → audit).
- **Ephemeral capability tokens**: `mission` temporarily grants only the verbs inferred from the plan and clears them after execution.

The planner also matches combinator patterns (conditional → `if`; retry → `retry`; fallback → `fallback`), otherwise falls back to generic verb extraction (chaining verbs in order of appearance into a sequence), and states clearly when a goal cannot be decomposed.

Combinator pattern examples:
```
sumeru> mission if windows then
MOSS: Execution plan generated (1 step): if os=windows then sysinfo else os
MOSS: Run platform conditional branch ...
<sysinfo or os output depending on platform>
MOSS: Execution complete.
sumeru> mission retry command
MOSS: Execution plan generated (1 step): retry os 3
MOSS: Run retry with backoff ...
MOSS: Execution complete.
sumeru> mission switch to alternate
MOSS: Execution plan generated (1 step): fallback os|sysinfo
MOSS: Run fallback alternate chain ...
MOSS: Execution complete.
```

### 3. Voice and situational awareness

- `moss <q>`: talk to MOSS (`moss who are you` / `moss what time` / `moss what can you do`);
- `status`: MOSS narrates a summary of platform / current subject / capabilities / recent audit — system posture at a glance;
- startup and key events are voiced in MOSS's consistent tone, so the AI subject is always present.

### 4. MOSS as a first-class subject

`moss` is a registered system-level subject by default (role `moss`, read-only + orchestration, **`exec` denied**), switchable via `agent switch moss`. Even running as MOSS, every step is still bound by the capability boundary and the audit log — an AI's power and accountability are symmetric and traceable:

```
sumeru> agent switch moss
sumeru> exec echo hi
subject moss is not allowed to run: exec (type 'capabilities' to view permissions)
sumeru> audit 3
[..] DENY moss  exec echo hi  (denied: capability)
```

### 5. Identity lit up at boot

The 512-byte boot sector stays strictly within budget; the boot banner now reads:

```
SUMERU OS 0.4.0 - MOSS ONLINE
resident intelligence kernel ready
```

## Free-LLM Router: user-selectable LLM access

Since v0.4.0, SUMERU ships an out-of-the-box **Free-LLM Router** ([`src/llm_router.py`](src/llm_router.py)) that gives the system the ability to call large models, while the user fully chooses which provider to use. **Zero third-party dependency**: it uses only the stdlib `urllib` to talk OpenAI-compatible `POST /chat/completions`, so mainstream cloud providers and local inference engines connect directly.

### 1. Out of the box: the `llm` command

```
sumeru> llm                # show current config (key masked)
sumeru> llm providers      # list all supported access methods
sumeru> llm set provider zhipu
sumeru> llm set model glm-4-flash
sumeru> llm set key <your API key>
sumeru> llm test           # connectivity test (sends a ping)
sumeru> llm ask explain an OS in one sentence
sumeru> llm reset          # clear config (env vars still apply)
```

### 2. Supported mainstream access methods

Every preset is an OpenAI-compatible endpoint; set `base_url` + `model` + `api_key` and you can call it. Built-in presets (`[free]` marks providers with a free tier/model for zero-cost trials):

| provider | Notes | default base_url | default model |
|---|---|---|---|
| `deepseek` | DeepSeek | `https://api.deepseek.com` | `deepseek-chat` [free] |
| `zhipu` | Zhipu GLM | `https://open.bigmodel.cn/api/paas/v4` | `glm-4-flash` [free] |
| `dashscope` | Alibaba Qwen (compat mode) | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-turbo` [free] |
| `moonshot` | Moonshot Kimi | `https://api.moonshot.cn/v1` | `moonshot-v1-8k` |
| `ark` | Volcengine Ark | `https://ark.cn-beijing.volces.com/api/v3` | (set endpoint id) |
| `openai` | OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |
| `groq` | Groq fast inference | `https://api.groq.com/openai/v1` | `llama-3.3-70b-versatile` [free] |
| `ollama` | local Ollama | `http://localhost:11434/v1` | (custom) |
| `lmstudio` | local LM Studio | `http://localhost:1234/v1` | (custom) |
| `vllm` | local vLLM | `http://localhost:8000/v1` | (custom) |
| `custom` | any OpenAI-compatible gateway | (set base_url / model manually) | — |

A provider not in the table? If it exposes an OpenAI-compatible API, pick `custom` then `llm set base_url <url>`. For non-Bearer auth (e.g. Azure's `api-key`), use `llm set header <k> <v>` to add custom request headers.

### 3. Config storage and key security

- Config persists at the repo root as **`llm.json`** (added to `.gitignore`, so **keys are never committed**);
- Environment variables override the file, precedence: preset defaults < `llm.json` < env vars:
  - `SUMERU_LLM_PROVIDER` / `SUMERU_LLM_API_KEY` / `SUMERU_LLM_MODEL` / `SUMERU_LLM_BASE_URL` / `SUMERU_LLM_TIMEOUT`
- Keys are **always masked** on screen and in the audit log (e.g. `sk-1…CRET`); `llm set key` records only `llm set key ***` in the audit. The `llm ask` prompt content is also not written to the audit (only its length), protecting privacy.

### 4. Relationship to the security model

`llm` is not a shell command, so it does **not** go through the generic `guard()` blacklist (otherwise a prompt containing `rm -rf` would be falsely blocked) — but it is still bound by two layers:
- **Capability boundary**: `llm` is a governed command verb; `moss` / `agent` subjects have it by default, `guest` does not; unauthorized calls are denied and audited;
- **Audit**: every `llm` action (masked) is written to the append-only audit log, fully traceable.

> Design trade-off: MOSS's `understand()` / `plan()` remain an **offline deterministic rule engine** and never call the LLM — keeping behavior reproducible and byte-level verifiable. `llm` is an opt-in, user-triggered capability. The two are layered: the rule layer handles stable system control, the LLM layer handles open-ended Q&A.

A note on Chinese text at boot time: BIOS text mode carries no Chinese font by default, and a 512-byte sector cannot embed a glyph set. Rendering Chinese there would require switching to graphics mode and loading a font — beyond the minimal-kernel boundary. This is a deliberate design limit, not an oversight.


## Version History

Full release notes are available at [GitHub Releases](https://github.com/mhtvu02/sumeru-os/releases).

| Version | Date | Codename | Key changes |
|---|---|---|---|
| v0.4.1 | 2026-12-16 | Mission Intelligence Update | `mission --dry-run`; whitelisted LLM-assisted planning; ephemeral capability tokens; combinator-pattern planning; 3 LLM mock tests; MIT License |
| v0.4.0 | 2026-12-13 | MOSS + Free-LLM Router | Free-LLM Router (user-selectable LLM); MOSS intent extended to meta commands; offline CLI self-tests |
| v0.3.0 | 2026-12-13 | MOSS ONLINE | MOSS resident kernel: NL intent, `mission` DAG, first-class subject, `status` posture |
| v0.2.0 | internal | Combinatorial Control | Combinator engine (six combinators); agent as first-class subject; guard checkpoint; failure modes & blacklist; bilingual CLI |
| v0.1.0 | 2026-12-12 | First Release | Initial release: 512B boot kernel, CodeFlow, pure-Python ISO, bilingual CLI |

## Technical Boundaries (objective)

- This is a **proof-of-concept prototype**, not a full general-purpose OS: no GUI, no disk filesystem driver, no modern memory management.
- "Compatible with any OS/file" is implemented in a limited sense via the **platform-adapter layer** and **standard ISO9660 filesystem**; it does not constitute byte-level compatibility with arbitrary proprietary systems.
- CodeFlow is **proprietary packaging and obfuscation**, not strong encryption against cryptanalysis.

## License

MIT — free to use, modify and distribute, provided the copyright notice is retained.

<a id="chinese"></a>

---

<details>
<summary>中文翻译（点击展开 / Chinese translation）</summary>

## SUMERU（须弥）OS

> 须弥纳芥子 —— 以极小内核，承载智能时代的计算想象。

SUMERU 是一个**零外部依赖、可引导、可交互**的最小操作系统原型。整套引导内核精确为 512 字节，光盘镜像 50 KB；源码以专有"代码流"编码存储，仅持密钥者可读。本项目同时是一份关于"AI 时代操作系统应当是什么"的可执行思考。

---

## 一、AI 时代，操作系统应当是什么

操作系统自诞生以来，其角色被定义为"硬件资源管理者 + 应用运行环境"。这一定义在 AI 时代正被三重力量重构：

### 1. 主体重构：从"人使用机器"到"人与智能体共存"

传统 OS 的唯一主体是**人**，进程只是人的代理。当智能体（Agent）成为常态化的第二主体，OS 需要为它提供一等公民抽象：

- **主体身份**：Agent 应有可审计的身份，而非复用用户的完整权限；
- **委托链**：一次工具调用应携带可追溯的授权链，而非继承用户的全部权能；
- **能力边界**：Agent 可见的文件、可调用的设备、可访问的网络应可声明、可撤销。

现有 OS 的权限模型是"用户—进程"二元结构，无法自然表达"用户委托给智能体，智能体再委托给工具"的多级委托。这是 AI 时代操作系统必须补齐的**原语缺口**。

### 2. 交互重构：从命令与图形到意图驱动

CLI 要求用户掌握语法，GUI 要求用户理解界面隐喻。二者都以"用户知道怎么做"为前提。AI 时代的主流交互将是**意图驱动**：用户描述目标，系统规划路径。

这并不意味着 CLI 消亡。相反，CLI 因其**可组合、可脚本化、可验证**的特性，会成为智能体调用系统能力的首选接口。SUMERU 保留并强化 CLI，正是基于这一判断：自然语言是意图层，CLI 是执行层，二者并非替代关系，而是分层协作。

### 二、形态重构：极小、可移植、按需组合

AI 时代的工作负载高度离散——从云端智算集群到端侧传感器，硬件形态差异巨大。操作系统的形态也应从"大而全的安装包"转向**按需组合的组件集**：

- **极小化**：内核只做引导与调度，功能以模块按需加载；
- **可移植**：镜像足够小，可随 U 盘、嵌入式介质随身携带；
- **自描述**：组件携带自身的能力声明，系统可自动装配。

SUMERU 的 512 字节引导核与 50 KB 镜像，是对这一主张的最小验证：不是功能精简版，而是**验证"极小形态仍可承载完整交互"的可行性证明**。

### 三、我们的设计主张

| 主张 | 本项目的对应实现 |
|---|---|
| 主体泛化：Agent 成为一等公民 | `agent` 模型提供可审计身份 + 能力边界 + 委托链 + append-only 审计；`exec` 等动作统一经 choke point，黑名单与权限不可绕过 |
| 意图驱动：自然语言 → 系统调用 | MOSS 零依赖规则引擎把自然语言解析为命令/意图（`understand()`）；未知输入不再直接报错而是先理解；`mission <目标>` 自动分解为组合子 DAG 并带旁白逐步执行 |
| 极小内核：只保留必要抽象 | 512 字节实模式引导扇区，仅含显示与键盘驱动 |
| 可移植：脱离特定工具链 | 全 Python 零依赖生成 ISO 与引导扇区，任意平台可重建 |
| 源码主权：代码以受控形态分发 | CodeFlow 流式编码，源码以乱码流存储，仅持密钥可还原 |
| AI 接入：用户自选大模型 | Free-LLM Router（`llm_router.py`）内置主流 OpenAI 兼容厂商预设，用户自选 provider / 密钥 / 端点；零依赖，密钥脱敏不落审计，调用受主体能力边界管控 |

## 项目结构

```
G:\os\
├── README.md             本文档（中英双语，锚点切换）
├── build.py              构建 / 校验 / 自检 / 控制层入口
├── src\
│   ├── config.py         系统身份、版本、代码流密钥
│   ├── codeflow.py       专有"代码流"编解码器
│   ├── bootloader.py     纯 Python 手写 x86 实模式引导扇区
│   ├── iso9660.py        ISO9660 + El Torito 打包器
│   ├── osctl.py          跨平台 CLI 控制层（中英双语）
│   ├── control.py        创新组合控制引擎（六类组合子）
│   ├── agent.py          Agent 身份 / 能力边界 / 委托链 / 审计
│   ├── moss.py           MOSS 常驻智能内核：NL 意图 / 人格旁白 / 自主编排
│   └── llm_router.py     Free-LLM Router：多厂商 LLM 接入（零依赖 / 密钥脱敏）
├── build\                中间产物（boot.bin, kernel.stream, audit.log）
└── dist\                 可引导镜像（SUMERU.iso, SUMERU.img）
```

## 快速开始

```bash
python build.py selftest    # 代码流 + 组合引擎 + Agent + MOSS 自检
python build.py build       # 构建镜像
python build.py verify      # 字节级校验
python build.py ctl [zh|en] # 进入 CLI 控制层（交互 REPL）
python build.py rebuild     # 清理后重新构建
python build.py clean       # 清理 build/ 与 dist/
```

引导镜像 `dist\SUMERU.img`（512 字节）可直接写入 U 盘主引导扇区。光盘镜像 `dist\SUMERU.iso` 为 El Torito no-emulation 格式，可用于虚拟机或刻录。

## 中英文双语

CLI 控制层支持运行时切换语言：

```
sumeru> help
sumeru> lang en      # 切换到英文
sumeru> lang zh      # 切换回中文
```

提示、帮助文本与系统信息标签均随所选语言变化。

## 创新组合控制

SUMERU 不止把系统能力映射为命令，更让命令可**组合、复用、条件化、容错编排**。核心是 `src/control.py` 的组合控制引擎，提供六类组合子：

| 组合子 | 语义 | CLI 示例 |
|---|---|---|
| Sequence 顺序 | 依次执行，全部成功才成功 | `macro define boot os\|sysinfo`（裸 `a\|b` 默认即顺序） |
| Pipe 管道 | 上一节点输出作为下一节点的 `$PIPE` 变量 | `macro define p pipe os\|sysinfo` |
| Parallel 并行 | 线程池并发执行，收集全部结果 | `macro define probe parallel os\|sysinfo\|help` |
| Conditional 条件 | 按谓词（如 `os=windows`）选择分支 | `macro define r if os=windows then sysinfo else os` |
| Retry 重试 | 失败后指数退避重试 | `macro define rl retry ls 3` |
| Fallback 回退 | 主链失败则切换备用链 | `macro define fb fallback badcmd\|os` |

六类组合子均可通过 `macro define <名称> <组合子 DSL>` 从命令行构造（`seq`/`pipe`/`parallel`/`if`/`retry`/`fallback`），不再限于引擎 API。谓词支持 `os=`/`not_os=`/`contains=`（检查 `$PIPE`）/`pipe_empty`/`pipe_nonempty`/`always`/`never`。

内置意图模板（自然语言意图 → 组合控制流）：`inspect`（探查系统）、`report`（平台报告）、`probe`（并发探针）、`robust_ls`（稳健列目录）。

```
sumeru> combinators        查看六类组合子
sumeru> macro define probe os|sysinfo
sumeru> macro run probe
sumeru> intent list
sumeru> intent inspect
```

组合控制引擎内置自检，逐一验证六类组合子：`python build.py selftest`。

### 失败模式与反例黑名单

组合控制层显式编码失败模式与危险动作拦截，遵循"触发条件 → 一线修复 → 仍失败兜底"三段式：

| 触发条件 | 一线修复 | 仍失败兜底 |
|---|---|---|
| 原子命令分发抛异常 | `dispatch_atom` 捕获并返回失败 Result | Retry 重试或 Fallback 切换备用链 |
| Retry 全部尝试失败 | 返回最后一次失败 Result | 上层 Fallback 接管或报告用户 |
| Fallback 主链失败 | 记录日志并切换备用链 | 备用链仍失败则整体失败 |
| Parallel 部分节点失败 | 收集全部结果，`all()` 判定整体 | 错误写入 error 字段供定位 |

危险命令在原子命令分发**之前**经 `guard()` 检查点拦截。黑名单：`rm -rf`、`format`、`del /f`、`shutdown`、`mkfs`。

```
sumeru> failure-modes    查看失败模式与兜底策略
sumeru> blacklist        查看危险命令黑名单
```

## Agent 一等公民（主体泛化）

SUMERU 把开篇的主张落到代码里：智能体不再复用用户的全部权限，而是成为带**身份、能力边界、委托链**的一等主体，每次受管控动作都写入 **append-only 审计日志**（`build/audit.log`）。

所有动作命令（`os`/`sysinfo`/`ls`/`exec`，以及宏、意图内部的原子命令）统一经过 `dispatch_atom` choke point，顺序为：

1. `guard()` 黑名单拦截（`rm -rf` / `format` / `del /f` / `shutdown` / `mkfs`）；
2. 能力边界检查（当前主体是否允许该命令动词）；
3. 执行；
4. 写入审计（谁、委托链、命令、是否成功、备注）。

因此 `exec` 已无法绕过安全检查——这是 v0.2.0 关闭的关键缺口。

### 默认主体

| 主体 | 角色 | 能力 |
|---|---|---|
| `user` | owner | 全权（仍受黑名单拦截） |
| `agent` | assistant | 只读 + 编排（`os`/`sysinfo`/`ls`/`macro`/`intent`…），**禁止 `exec`** |
| `guest` | untrusted | 仅 `help`/`lang` |

### 命令

```
sumeru> agent                 查看当前主体（身份 / 能力 / 委托链）
sumeru> agent list            列出所有主体
sumeru> agent switch agent    切换当前主体
sumeru> agent create bot helper ls,os delegate user
                              注册主体 bot：角色 helper，能力 ls+os，委托自 user
sumeru> agent revoke bot os   撤销主体 bot 的 os 权限（可撤销单项能力）
sumeru> capabilities          查看当前主体可执行的命令
sumeru> audit [n]             查看最近 n 条审计（默认 20）
sumeru> audit agent bot       按主体过滤审计记录
sumeru> audit cmd ls          按命令过滤审计记录
sumeru> audit deny            仅显示被拒绝的记录
```

### 示例：委托链 + 越权拒绝 + 审计

```
sumeru> agent create bot helper ls,os delegate user
已注册主体: bot (角色=helper)
sumeru> agent switch bot
已切换到主体: bot
sumeru> exec echo hi
主体 bot 无权执行命令: exec（输入 capabilities 查看权限）
sumeru> ls .
...
sumeru> audit 5
[..] OK   user -> bot  ls .
[..] DENY user -> bot  exec echo hi  (拦截: 越权)
```

审计条目里的 `user -> bot` 即委托链，实现了"用户委托给智能体"的可追溯性。

**不要做的事**（反例）：`exec` 已接入 `guard()` choke point，无法绕过黑名单；但仍不要在宏中定义无法回退的破坏性链，不要把 `Retry` 用于非幂等操作。这些是刻意排除的反模式，非功能缺失。

## MOSS 常驻智能内核

v0.3.0 起，SUMERU 内置常驻 AI 主体 **MOSS**，把"意图驱动"与"主体泛化"从主张落成可运行代码。MOSS 由 `src/moss.py` 实现，**零第三方依赖、不调用外部大模型**——意图理解采用确定性双语规则，可离线、可复现、可审计。

### 1. 听懂意图：自然语言 → 命令 / 意图

CLI 不再只匹配固定命令。任何未识别的输入都会先交给 `Moss.understand()` 解析，解析命中后仍统一经 choke point（guard → 能力 → 审计）执行，安全模型不打折：

```
sumeru> 帮我看看系统信息
MOSS: 指令已理解，解析为：sysinfo。
<系统信息输出>
sumeru> 现在是什么平台
MOSS: 指令已理解，解析为：os。
```

### 2. 自主决策执行：`mission <目标>`

描述一个目标，MOSS 自动分解为组合子 DAG 并带旁白逐步执行——这是"MOSS 自己决策并行动"的核心体验：

```
sumeru> mission 全面检查系统
MOSS: 已生成执行计划（3 步）：seq os|sysinfo|ls .
MOSS: 正在识别平台适配器……
检测到平台适配器: windows
MOSS: 正在读取系统信息……
...
MOSS: 正在列出工作目录……
...
MOSS: 执行完毕。
```

支持 **计划预演**与**可选 LLM 辅助规划**（均不破坏离线/安全模型）：

- `mission --dry-run <目标>`：仅展示规划结果与将要执行的组合子/步骤，**不实际执行任何命令**，但会写入审计记录 `PLAN ...`（可追溯）。
- 当规则引擎无法分解且已配置 LLM（`llm set ...`）时，MOSS 会尝试让 LLM 返回**受限计划行**（仅允许 `os/sysinfo/ls .` 与 `seq/pipe/parallel/if/retry/fallback` 白名单），解析后仍由组合引擎经 `guard → 能力边界 → 审计` 执行。
- 任务最小权限令牌：`mission` 执行前会根据计划临时授予所需动词（如 `os, sysinfo, ls`），执行结束后自动回收，避免“长期全权残留”。

示例（预演）：
```
sumeru> mission --dry-run 全面检查系统
MOSS: 已生成执行计划（3 步）：seq os|sysinfo|ls .
（预演模式：不执行任何命令，仍受 guard/capability 审计约束）
  -> spec: seq os|sysinfo|ls .
  -> steps: os | sysinfo | ls .
```

规划器先匹配富模式（全面检查 → 三步体检；报告 → `report` 意图；探针 → `probe` 意图；稳健 → `robust_ls` 意图），也匹配组合子模式（条件分支 → `if`；重试 → `retry`；备用回退 → `fallback`），否则退化为通用动词抽取（按目标中动词出现顺序串成顺序链），无法分解则明确告知。

组合子模式示例：
```
sumeru> mission 如果是 windows 则
MOSS: 已生成执行计划（1 步）：if os=windows then sysinfo else os
MOSS: 执行平台条件分支……
<按平台输出 sysinfo 或 os>
MOSS: 执行完毕。
sumeru> mission 多次尝试
MOSS: 已生成执行计划（1 步）：retry os 3
MOSS: 执行失败重试……
MOSS: 执行完毕。
sumeru> mission 切换备用
MOSS: 已生成执行计划（1 步）：fallback os|sysinfo
MOSS: 执行备用回退链……
MOSS: 执行完毕。
```

### 3. 人格与态势

- `moss <问>`：与 MOSS 对话（`moss 你是谁` / `moss 现在几点` / `moss 能做什么`）；
- `status`：MOSS 旁白汇总 平台 / 当前主体 / 能力 / 最近审计，一眼掌握系统态势；
- 启动与关键事件均以 MOSS 统一嗓音输出，AI 主体始终在场。

### 4. MOSS 作为一等主体

`moss` 是默认注册的系统级主体（角色 `moss`，只读 + 编排，**禁止 `exec`**），可 `agent switch moss` 切换。即便以 MOSS 身份运行，每一步仍受能力边界与审计约束——AI 的权力与责任对等、可追溯：

```
sumeru> agent switch moss
sumeru> exec echo hi
主体 moss 无权执行命令: exec（输入 capabilities 查看权限）
sumeru> audit 3
[..] DENY moss  exec echo hi  (拦截: 越权)
```

### 5. 开机即亮身份

512 字节引导扇区仍严格不越界，开机 banner 已更新为：

```
SUMERU OS 0.4.0 - MOSS ONLINE
resident intelligence kernel ready
```

## Free-LLM Router：用户自选大模型接入

v0.4.0 起，SUMERU 提供开箱即用的 **Free-LLM Router**（[`src/llm_router.py`](src/llm_router.py)），让系统具备调用大模型的能力，而接入哪家模型完全由用户自选。**零第三方依赖**：仅用标准库 `urllib` 走 OpenAI 兼容的 `POST /chat/completions`，因此当前主流厂商与本地推理引擎均可直连。

### 1. 开箱：`llm` 命令

```
sumeru> llm                # 查看当前配置（密钥脱敏显示）
sumeru> llm providers      # 列出全部支持的接入方式
sumeru> llm set provider zhipu
sumeru> llm set model glm-4-flash
sumeru> llm set key <你的API密钥>
sumeru> llm test           # 连通性测试（发送 ping）
sumeru> llm ask 用一句话解释什么是操作系统
sumeru> llm reset          # 清除配置（环境变量仍生效）
```

### 2. 支持的主流接入方式

所有预设均为 OpenAI 兼容端点，填好 `base_url` + `model` + `api_key` 即可调用。内置预设（标 `[免费/free]` 为有免费额度/模型，可零成本体验）：

| provider | 说明 | 默认 base_url | 默认 model |
|---|---|---|---|
| `deepseek` | DeepSeek | `https://api.deepseek.com` | `deepseek-chat` [免费] |
| `zhipu` | 智谱 GLM | `https://open.bigmodel.cn/api/paas/v4` | `glm-4-flash` [免费] |
| `dashscope` | 阿里通义千问（兼容模式） | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-turbo` [免费] |
| `moonshot` | 月之暗面 Kimi | `https://api.moonshot.cn/v1` | `moonshot-v1-8k` |
| `ark` | 火山方舟 | `https://ark.cn-beijing.volces.com/api/v3` | （填接入点 ID） |
| `openai` | OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |
| `groq` | Groq 高速推理 | `https://api.groq.com/openai/v1` | `llama-3.3-70b-versatile` [免费] |
| `ollama` | 本地 Ollama | `http://localhost:11434/v1` | （自定义） |
| `lmstudio` | 本地 LM Studio | `http://localhost:1234/v1` | （自定义） |
| `vllm` | 本地 vLLM | `http://localhost:8000/v1` | （自定义） |
| `custom` | 任意 OpenAI 兼容网关 | （手动设置 base_url / model） | — |

不在表中的厂商？只要它提供 OpenAI 兼容接口，选 `custom` 后 `llm set base_url <url>` 即可。需要非 Bearer 鉴权（如 Azure 的 `api-key`）时用 `llm set header <k> <v>` 自定义请求头。

### 3. 配置存储与密钥安全

- 配置持久化在仓库根 **`llm.json`**（已加入 `.gitignore`，**密钥绝不入库**）；
- 同时支持环境变量覆盖，优先级：预设默认 < `llm.json` < 环境变量：
  - `SUMERU_LLM_PROVIDER` / `SUMERU_LLM_API_KEY` / `SUMERU_LLM_MODEL` / `SUMERU_LLM_BASE_URL` / `SUMERU_LLM_TIMEOUT`
- 屏幕与审计日志中密钥**始终脱敏**（如 `sk-1…CRET`），`llm set key` 在审计里只记录 `llm set key ***`；`llm ask` 的提示词内容也不写入审计（仅记长度），保护隐私。

### 4. 与安全模型的关系

`llm` 不是 shell 命令，因此**不走通用 `guard()` 黑名单**（否则提示词里出现 `rm -rf` 会被误拦），但仍受两层约束：
- **能力边界**：`llm` 是受管控的命令动词，`moss` / `agent` 主体默认拥有，`guest` 没有；越权调用被拒并审计；
- **审计**：每次 `llm` 动作（含脱敏）写入 append-only 审计日志，可追溯。

> 设计取舍：MOSS 的 `understand()` / `plan()` 仍保持**离线确定性规则引擎**，不调用 LLM——保证可复现、可字节级验证。`llm` 是用户显式触发的可选能力，二者分层：规则层负责稳定的系统控制，LLM 层负责开放式问答。

## 引导后交互

引导扇区使用符号化单键命令，天然与语言无关：

| 按键 | 功能 |
|---|---|
| `h` | 帮助 |
| `v` | 版本与内核信息 |
| `c` | 清屏 |
| `q` | 停机 |

关于引导阶段的中文：BIOS 文本模式默认不含中文字库，512 字节扇区亦无法内嵌字模；渲染中文需切换图形模式并加载字库，超出最小内核边界。这是有意的设计取舍，而非疏漏。


## 版本历史

完整发布说明见 [GitHub Releases](https://github.com/mhtvu02/sumeru-os/releases)。

| 版本 | 日期 | 代号 | 关键变化 |
|---|---|---|---|
| v0.4.1 | 2026-12-16 | Mission Intelligence Update | `mission --dry-run` 预演；LLM 辅助规划（白名单）；临时能力令牌；组合子模式识别；3 项 LLM mock 测试；MIT License |
| v0.4.0 | 2026-12-13 | MOSS + Free-LLM Router | Free-LLM Router 用户自选大模型；MOSS 意图扩展至 meta 命令；CLI 离线自检 |
| v0.3.0 | 2026-12-13 | MOSS ONLINE | MOSS 常驻智能内核：NL 意图、`mission` DAG、一等主体、`status` 态势 |
| v0.2.0 | 内部迭代 | Combinatorial Control | 组合控制引擎（六组合子）；Agent 一等公民；guard 检查点；失败模式与黑名单；双语 CLI |
| v0.1.0 | 2026-12-12 | 须弥初版 | 首个发布版：512B 引导核、CodeFlow、纯 Python ISO、双语 CLI |

## 技术边界（客观说明）

- 本项目为**概念验证原型**，不是完整的通用操作系统：无图形界面、无磁盘文件系统驱动、无现代内存管理。
- "兼容任意系统/文件"以**平台适配器层**与**标准 ISO9660 文件系统**作有限实现，不构成对任意专有系统的字节级兼容。
- CodeFlow 属于**专有封装与混淆**，不是对抗密码分析的强加密。

## 许可证

MIT — 可自由使用、修改与分发，需保留版权声明。

---

</details>
