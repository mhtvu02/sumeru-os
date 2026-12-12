# SUMERU OS

English edition · [中文版](README.md)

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
| Subject generalization: agents as first-class citizens | CLI control layer exposes a platform-neutral `exec` primitive for safe agent calls |
| Intent-driven: natural language → system calls | `dispatch()` maps structured intents to platform commands with unified returns |
| Minimal kernel: only essential abstractions | 512-byte real-mode boot sector with display and keyboard drivers only |
| Portable: free of toolchains | Pure Python, zero-dependency generation of ISO and boot sector; rebuildable anywhere |
| Source sovereignty: controlled code distribution | CodeFlow stream encoding; source stored as乱码-like bytes, key-holders only |

## Project Structure

```
G:\os\
├── README.md             Chinese edition
├── README_EN.md          English edition
├── build.py              build / verify / selftest / control-layer entry
├── src\
│   ├── config.py         identity, version, codeflow key
│   ├── codeflow.py       proprietary codeflow codec
│   ├── bootloader.py     hand-written x86 real-mode boot sector in pure Python
│   ├── iso9660.py        ISO9660 + El Torito builder
│   └── osctl.py          cross-platform CLI control layer (bilingual)
├── build\                intermediate artifacts (boot.bin, kernel.stream)
└── dist\                 bootable images (SUMERU.iso, SUMERU.img)
```

## Quick Start

```bash
python build.py selftest    # codeflow self-test
python build.py build       # build images
python build.py verify      # byte-level verification
python build.py ctl         # enter CLI control layer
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

| Combinator | Semantics | Example |
|---|---|---|
| Sequence | run in order, all must succeed | `macro define boot os\|sysinfo` |
| Pipe | feed previous output as `$PIPE` into next | API: `engine.pipe("a","b")` |
| Parallel | concurrent execution via thread pool | API: `engine.parallel("os","help")` |
| Conditional | predicate-driven branch (e.g. `os=windows`) | built-in intent `report` |
| Retry | exponential-backoff retry on failure | built-in intent `robust_ls` |
| Fallback | switch to alternate chain on primary failure | built-in intent `robust_ls` |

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

**What NOT to do** (anti-patterns): do not use `exec` to bypass `guard()` with a blacklisted command; do not define non-recoverable destructive chains in macros; do not apply `Retry` to non-idempotent operations. These are deliberate exclusions, not missing features.

A note on Chinese text at boot time: BIOS text mode carries no Chinese font by default, and a 512-byte sector cannot embed a glyph set. Rendering Chinese there would require switching to graphics mode and loading a font — beyond the minimal-kernel boundary. This is a deliberate design limit, not an oversight.

## Technical Boundaries (objective)

- This is a **proof-of-concept prototype**, not a full general-purpose OS: no GUI, no disk filesystem driver, no modern memory management.
- "Compatible with any OS/file" is implemented in a limited sense via the **platform-adapter layer** and **standard ISO9660 filesystem**; it does not constitute byte-level compatibility with arbitrary proprietary systems.
- CodeFlow is **proprietary packaging and obfuscation**, not strong encryption against cryptanalysis.

## License

MIT — free to use, modify and distribute, provided the copyright notice is retained.
