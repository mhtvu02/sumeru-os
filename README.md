# SUMERU OS

**English** · [中文翻译 / Chinese](README_CN.md)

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
SUMERU/
├── README.md             this document (English)
├── README_CN.md          Chinese translation
├── build.py              build / verify / selftest / test / control-layer entry
├── .editorconfig         UTF-8 editor defaults
├── src/
│   ├── config.py         identity, version, codeflow key
│   ├── console.py        cross-platform UTF-8 console/stream fix
│   ├── codeflow.py       proprietary codeflow codec
│   ├── bootloader.py     hand-written x86 real-mode boot sector in pure Python
│   ├── iso9660.py        ISO9660 + El Torito builder
│   ├── osctl.py          cross-platform CLI control layer (bilingual)
│   ├── control.py        combinatorial control engine (six combinators)
│   ├── agent.py          agent identity / scoped capabilities / delegation / audit
│   ├── moss.py           MOSS resident kernel: NL intent / voice / DAG orchestration
│   └── llm_router.py     Free-LLM Router: multi-provider LLM access (zero-dep / key masked)
├── tests/
│   └── test_system.py    stdlib unittest regression suite
├── build/                intermediate artifacts (boot.bin, kernel.stream, audit.log)
└── dist/                 bootable images (SUMERU.iso, SUMERU.img)
```

## Quick Start

```bash
python build.py selftest    # codeflow + combinator + agent + MOSS + LLM self-tests
python build.py test        # stdlib unittest regression suite in tests/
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

On Windows, startup automatically switches the console code page and standard streams to UTF-8 (see src/console.py), so Chinese prompts, build/verify output and interactive input no longer render as mojibake.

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

1. `guard()` blacklist interception (`rm -rf` / `rm -fr` / `format` / `del /f` / `shutdown` / `mkfs` / PowerShell recursive delete);
2. capability check (verb + resource scope such as `ls:.`);
3. execution;
4. audit entry (who, delegation chain, command, success, note, decision) with a SHA-256 hash chain.

So `exec` can no longer bypass the security checks — the key gap closed in v0.2.0; v0.5.0 adds **resource scopes** and **delegation attenuation**, so a child can never gain authority its delegator does not hold.

### Default subjects

| Subject | Role | Capabilities |
|---|---|---|
| `user` | owner | all (still subject to the blacklist) |
| `agent` | assistant | read-only + orchestration (`os`/`sysinfo`/`ls`/`macro`/`intent`…), **`exec` denied** |
| `guest` | untrusted | `help`/`lang` only |

### Scoped capabilities and delegation attenuation

A capability item may be written as `verb:scope`. For path verbs (`ls`/`dir`/`cat`…), the scope is checked by directory containment; for `exec`, it is the allowed program name:

```
sumeru> agent create reader helper ls:./src delegate user
sumeru> agent switch reader
sumeru> ls ./src              # allowed: inside src
sumeru> ls .                  # denied: outside the granted directory
sumeru> agent create echoer helper exec:echo delegate user
sumeru> exec echo hi          # allowed: program echo
sumeru> exec calc             # denied: program outside the scope
```

Delegation follows a **no-escalation** rule: a child cannot hold more than its delegator, the parent must exist, and cycles are rejected. Revoking a parent capability cascades to all descendants; even the all-powerful `user` can explicitly revoke one verb with `agent revoke user exec` (ephemeral tokens cannot override an explicit revocation).

### Verifiable audit

Each new audit entry carries `seq`/`prev`/`hash` (SHA-256 chained), and a tail anchor is kept at `build/audit.log.head`. `audit verify` detects modified, reordered or truncated new records; legacy entries without hashes remain readable and are counted separately.

### Commands

`
sumeru> agent                       show current subject (identity / caps / chain)
sumeru> agent list                  list all subjects and their delegation chains
sumeru> agent tree                  show the delegation tree
sumeru> agent switch agent          switch the current subject
sumeru> agent create bot helper ls,os delegate user
                                    register bot: role helper, caps ls+os, delegated from user
sumeru> agent grant bot sysinfo     append capabilities (still bounded by the parent)
sumeru> agent revoke bot os         revoke os (cascades to descendants)
sumeru> agent restore bot os        restore an explicitly revoked capability
sumeru> capabilities                show commands the current subject may run
sumeru> audit [n]                   show last n audit entries (default 20)
sumeru> audit verify                verify the audit hash chain and tail anchor
sumeru> audit stats                 totals / ok / failed / denied / by subject
sumeru> audit agent bot             filter audit records by subject
sumeru> audit cmd ls                filter audit records by command prefix
sumeru> audit deny                  show only denied records
`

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
- **Explicit DAG**: plan steps carry node ids and dependencies; independent read-only checks (e.g. `os`, `sysinfo`, `ls .`) run concurrently by topological layer, while conditional/retry/fallback plans stay single combinator specs.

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
SUMERU OS 0.5.0 - MOSS ONLINE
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
| v0.5.0 | 2026-12-19 | Trusted Delegation Update | Scoped capabilities (`ls:dir`/`exec:prog`); no-escalation delegation + cascading revocation; verifiable audit hash chain + tail anchor; `audit verify/stats`, `agent tree/grant/restore`; plan whitelist against injection; Windows UTF-8 output fix |
| v0.5.0 | 2026-12-19 | Trusted Delegation Update | Scoped capabilities (`ls:dir`/`exec:prog`); no-escalation delegation + cascading revocation; verifiable audit hash chain + tail anchor; `audit verify/stats`, `agent tree/grant/restore`; plan whitelist against injection; Windows UTF-8 output fix |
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
