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
