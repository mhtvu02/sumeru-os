"""SUMERU Free-LLM Router - 开箱即用的多厂商 LLM 接入路由.

兑现"AI 时代 OS 应支持用户自选 AI 接入方式"：内置当前主流 OpenAI 兼容
厂商预设，用户通过 `llm` 命令自选 provider / 填入密钥 / 自定义端点，
即可让系统具备调用大模型的能力。

设计约束（与 SUMERU 全项目一致）：
  - 零第三方依赖：仅用标准库 urllib / json / ssl / os / time
  - 不硬编码任何密钥：密钥来自 llm.json 或环境变量，绝不入库
  - 可离线自检：self_test 不发起真实网络请求，保证可字节级复现

接入方式：所有预设均走 OpenAI 兼容的 POST /chat/completions，因此
Ollama / LM Studio / vLLM / 各类网关只需填 base_url 即可直连。
"""

import json
import os
import ssl
import time
import urllib.error
import urllib.request


# 仓库根：本文件位于 <root>/src/llm_router.py
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CONFIG_PATH = os.path.join(_ROOT, "llm.json")

# 环境变量 -> 配置键的覆盖映射（env 优先于文件，便于 CI / 临时注入）
ENV_MAP = {
    "provider": "SUMERU_LLM_PROVIDER",
    "api_key": "SUMERU_LLM_API_KEY",
    "model": "SUMERU_LLM_MODEL",
    "base_url": "SUMERU_LLM_BASE_URL",
    "timeout": "SUMERU_LLM_TIMEOUT",
}

# 主流 OpenAI 兼容厂商预设：name -> {base_url, model, note, free_tier}
# free_tier=True 表示该厂商提供可白嫖的免费额度/模型（开箱零成本体验）
PROVIDERS = {
    "deepseek": {
        "base_url": "https://api.deepseek.com",
        "model": "deepseek-chat",
        "note": "DeepSeek",
        "free_tier": True,
    },
    "zhipu": {
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-4-flash",
        "note": "智谱 GLM（glm-4-flash 免费）",
        "free_tier": True,
    },
    "dashscope": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-turbo",
        "note": "阿里通义千问（兼容模式）",
        "free_tier": True,
    },
    "moonshot": {
        "base_url": "https://api.moonshot.cn/v1",
        "model": "moonshot-v1-8k",
        "note": "月之暗面 Kimi",
        "free_tier": False,
    },
    "ark": {
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "model": "",
        "note": "火山方舟（model 需填接入点 ID ep-xxx）",
        "free_tier": False,
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "note": "OpenAI",
        "free_tier": False,
    },
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "model": "llama-3.3-70b-versatile",
        "note": "Groq（高速推理，有免费额度）",
        "free_tier": True,
    },
    "ollama": {
        "base_url": "http://localhost:11434/v1",
        "model": "",
        "note": "本地 Ollama（model 自定义，如 qwen2.5:7b）",
        "free_tier": True,
    },
    "lmstudio": {
        "base_url": "http://localhost:1234/v1",
        "model": "",
        "note": "本地 LM Studio（model 自定义）",
        "free_tier": True,
    },
    "vllm": {
        "base_url": "http://localhost:8000/v1",
        "model": "",
        "note": "本地 vLLM（model 自定义）",
        "free_tier": True,
    },
    "custom": {
        "base_url": "",
        "model": "",
        "note": "自定义 OpenAI 兼容端点（需手动设置 base_url 与 model）",
        "free_tier": False,
    },
}


def mask_key(key: str) -> str:
    """脱敏显示密钥：仅保留首尾，中间打码，防止日志/屏幕泄露。"""
    if not key:
        return "(未设置 / not set)"
    if len(key) <= 8:
        return "***"
    return "%s…%s" % (key[:4], key[-4:])


class LLMConfig:
    """LLM 接入配置：预设默认 <-- llm.json <-- 环境变量（后者覆盖前者）。"""

    def __init__(self, path: str = None):
        self.path = path or DEFAULT_CONFIG_PATH
        self.data = self._load()

    # ----- 加载：预设 -> 文件 -> 环境变量 ----- #
    def _load(self) -> dict:
        data = {"provider": "deepseek", "api_key": "", "model": "",
                "base_url": "", "timeout": 30, "insecure": False, "headers": {}}
        # 文件层
        try:
            if os.path.exists(self.path):
                with open(self.path, "r", encoding="utf-8") as f:
                    file_data = json.load(f)
                if isinstance(file_data, dict):
                    data.update({k: v for k, v in file_data.items()
                                 if k in data or k == "headers"})
        except (OSError, ValueError):
            pass  # 文件损坏时静默退回默认，不崩溃
        # 环境变量层（最高优先级）
        for key, env in ENV_MAP.items():
            val = os.environ.get(env)
            if val is not None and val != "":
                if key == "timeout":
                    try:
                        data[key] = int(val)
                    except ValueError:
                        pass
                else:
                    data[key] = val
        return data

    def get(self, key: str, default=None):
        return self.data.get(key, default)

    def provider_name(self) -> str:
        return self.data.get("provider") or "custom"

    def provider_info(self) -> dict:
        """解析出实际生效的 base_url / model（预设 + 覆盖）。"""
        name = self.provider_name()
        preset = PROVIDERS.get(name, PROVIDERS["custom"])
        base_url = self.data.get("base_url") or preset.get("base_url", "")
        model = self.data.get("model") or preset.get("model", "")
        return {"name": name, "base_url": base_url, "model": model,
                "note": preset.get("note", ""), "free_tier": preset.get("free_tier", False)}

    def is_configured(self) -> bool:
        """是否具备发起调用的最小条件：有 key + 有 base_url + 有 model。"""
        info = self.provider_info()
        return bool(self.data.get("api_key") and info["base_url"] and info["model"])

    # ----- 持久化 ----- #
    def save(self) -> bool:
        try:
            d = os.path.dirname(self.path)
            if d:
                os.makedirs(d, exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def update(self, **kwargs) -> None:
        for k, v in kwargs.items():
            if k == "headers" and isinstance(v, dict):
                self.data.setdefault("headers", {}).update(v)
            else:
                self.data[k] = v

    def unset_header(self, key: str) -> None:
        self.data.get("headers", {}).pop(key, None)

    def reset(self) -> bool:
        """删除配置文件（环境变量仍然生效）。"""
        try:
            if os.path.exists(self.path):
                os.remove(self.path)
            self.data = self._load()
            return True
        except OSError:
            return False

    def render(self, lang: str = "zh") -> str:
        """供 CLI 展示的脱敏配置概览。"""
        info = self.provider_info()
        key = mask_key(self.data.get("api_key", ""))
        src_env = any(os.environ.get(e) for e in ENV_MAP.values())
        if lang == "zh":
            lines = [
                "Free-LLM Router 配置（来源: %s）" % ("环境变量 + 文件" if src_env else "文件 llm.json"),
                "  provider : %s  (%s)" % (info["name"], info["note"]),
                "  model    : %s" % (info["model"] or "(未设置 / 需 llm set model <m>)"),
                "  base_url : %s" % (info["base_url"] or "(未设置 / 需 llm set base_url <url>)"),
                "  api_key  : %s" % key,
                "  timeout  : %ss" % self.data.get("timeout", 30),
                "  已就绪   : %s" % ("是 / ready" if self.is_configured() else "否 / 未配置（设置 key 后即可调用）"),
            ]
            return "\n".join(lines)
        lines = [
            "Free-LLM Router config (source: %s)" % ("env + file" if src_env else "file llm.json"),
            "  provider : %s  (%s)" % (info["name"], info["note"]),
            "  model    : %s" % (info["model"] or "(not set / use 'llm set model <m>')"),
            "  base_url : %s" % (info["base_url"] or "(not set / use 'llm set base_url <url>')"),
            "  api_key  : %s" % key,
            "  timeout  : %ss" % self.data.get("timeout", 30),
            "  ready    : %s" % ("yes" if self.is_configured() else "no / not configured (set a key to call)"),
        ]
        return "\n".join(lines)


def chat(config: LLMConfig, prompt: str, system: str = None,
         timeout: int = None) -> tuple:
    """调用已配置的 LLM。返回 (ok: bool, text: str)。

    未配置时直接返回失败说明，不发起网络请求，保证可离线复现。
    """
    if not prompt or not prompt.strip():
        return False, "empty prompt"
    if not config.is_configured():
        return False, ("LLM 未配置：请先 'llm set key <密钥>' 并确认 provider/model/base_url。"
                       if True else "")
    info = config.provider_info()
    url = info["base_url"].rstrip("/") + "/chat/completions"
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    payload = {
        "model": info["model"],
        "messages": messages,
        "temperature": 0.7,
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    headers = {"Content-Type": "application/json"}
    # 用户自定义头优先（可覆盖鉴权方式，如 Azure 的 api-key）
    for k, v in (config.data.get("headers") or {}).items():
        headers[k] = v
    api_key = config.data.get("api_key", "")
    if api_key and "Authorization" not in headers and "authorization" not in headers:
        headers["Authorization"] = "Bearer %s" % api_key

    to = timeout if timeout is not None else config.get("timeout", 30)
    ctx = ssl._create_unverified_context() if config.get("insecure") else None

    try:
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=to, context=ctx) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        data = json.loads(raw)
        content = data["choices"][0]["message"]["content"]
        return True, content
    except urllib.error.HTTPError as e:
        try:
            err_body = e.read().decode("utf-8", errors="replace")
            err = json.loads(err_body).get("error", {})
            msg = err.get("message") or err_body
        except Exception:
            msg = str(e)
        return False, "HTTP %d: %s" % (e.code, msg[:300])
    except urllib.error.URLError as e:
        return False, "网络错误 / network error: %s" % (e.reason if hasattr(e, "reason") else e)
    except Exception as e:
        return False, "调用异常 / error: %s" % e


# --------------------------------------------------------------------------- #
# 自检：不发起真实网络请求，仅验证配置加载 / 持久化 / 脱敏 / 未配置拒绝
# --------------------------------------------------------------------------- #
def self_test() -> list:
    checks = []

    # 1) 预设表健全：每个非 custom 预设都带 base_url
    checks.append(("providers_loaded", len(PROVIDERS) >= 8))
    checks.append(("presets_have_baseurl", all(
        PROVIDERS[n]["base_url"] for n in PROVIDERS if n != "custom")))

    # 2) 密钥脱敏
    checks.append(("mask_short", mask_key("abc") == "***"))
    checks.append(("mask_long", "…" in mask_key("sk-1234567890abcdef") and not "1234567890" in mask_key("sk-1234567890abcdef")))

    # 3) 配置加载 / 保存往返（临时文件，不污染仓库）
    import os as _os
    tmp = _os.path.join(_ROOT, "build", "selftest.llm.json")
    if _os.path.exists(tmp):
        _os.remove(tmp)
    c = LLMConfig(path=tmp)
    c.update(provider="ollama", model="qwen2.5:7b", api_key="ollama")
    ok_save = c.save()
    c2 = LLMConfig(path=tmp)
    checks.append(("config_roundtrip", ok_save and c2.get("provider") == "ollama"
                   and c2.get("model") == "qwen2.5:7b"))
    if _os.path.exists(tmp):
        _os.remove(tmp)

    # 4) 环境变量覆盖文件
    c3 = LLMConfig(path=tmp)
    c3.update(provider="deepseek", model="deepseek-chat")
    c3.save()
    _os.environ["SUMERU_LLM_MODEL"] = "env-override-model"
    c4 = LLMConfig(path=tmp)
    checks.append(("env_override", c4.get("model") == "env-override-model"))
    del _os.environ["SUMERU_LLM_MODEL"]
    if _os.path.exists(tmp):
        _os.remove(tmp)

    # 5) 未配置时 chat 拒绝且不联网（无 key）
    c5 = LLMConfig(path=tmp)
    c5.update(api_key="", provider="custom")
    ok, text = chat(c5, "hi")
    checks.append(("chat_unconfigured_denied", not ok and "未配置" in text))

    # 6) custom 端点必须由用户提供 base_url / model
    info = LLMConfig(path=tmp).provider_info()  # default provider=deepseek
    checks.append(("default_provider_sane", bool(info["base_url"]) and info["name"] == "deepseek"))

    # 7) 离线 mock chat：不联网，验证请求构造 / Authorization 头 / system 消息 /
    #    HTTP 错误与 URL 错误的兜底处理
    import os as _os
    chat_tmp = _os.path.join(_ROOT, "build", "selftest.llm.chat.json")
    if _os.path.exists(chat_tmp):
        _os.remove(chat_tmp)
    _orig_urlopen = urllib.request.urlopen
    calls = []

    class _FakeResp:
        def __init__(self, raw):
            self._raw = raw
        def read(self):
            return self._raw
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    def _fake_open(req, timeout=None, context=None):
        calls.append((req.full_url, req.data, dict(req.header_items())))
        body = json.loads(req.data) if req.data else {}
        prompt = (body.get("messages") or [{}])[-1].get("content", "")
        raw = json.dumps({"choices": [{"message": {"content": "echo:" + prompt}}]}).encode("utf-8")
        return _FakeResp(raw)

    urllib.request.urlopen = _fake_open
    try:
        cc = LLMConfig(path=chat_tmp)
        cc.update(provider="ollama", model="qwen2.5:7b", api_key="dummy-key-12345")
        cc.save()
        ok, text = chat(cc, "hello")
        chat_mock_ok = ok and text == "echo:hello" and len(calls) == 1 \
            and calls[0][0].rstrip("/").endswith("/chat/completions")
        auth_hdr = dict(calls[0][2]).get("Authorization", "")
        auth_ok = auth_hdr == "Bearer dummy-key-12345"
        ok2, text2 = chat(cc, "hi", system="you are moss")
        sys_ok = ok2 and text2 == "echo:hi" and b"you are moss" in calls[1][1]
    finally:
        urllib.request.urlopen = _orig_urlopen
        if _os.path.exists(chat_tmp):
            _os.remove(chat_tmp)

    def _raise_http(req, timeout=None, context=None):
        raise urllib.error.HTTPError("http://x/v1/chat/completions", 401, "Unauthorized", {}, None)

    urllib.request.urlopen = _raise_http
    try:
        cc2 = LLMConfig(path=chat_tmp)
        cc2.update(provider="ollama", model="qwen2.5:7b", api_key="k")
        cc2.save()
        ok3, text3 = chat(cc2, "hi")
        http_err_ok = (not ok3) and "HTTP 401" in text3
    finally:
        urllib.request.urlopen = _orig_urlopen

    def _raise_url(req, timeout=None, context=None):
        raise urllib.error.URLError("boom")

    urllib.request.urlopen = _raise_url
    try:
        cc3 = LLMConfig(path=chat_tmp)
        cc3.update(provider="ollama", model="qwen2.5:7b", api_key="k")
        cc3.save()
        ok4, text4 = chat(cc3, "hi")
        url_err_ok = (not ok4) and ("network error" in text4.lower() or "调用异常" in text4)
    finally:
        urllib.request.urlopen = _orig_urlopen

    checks.append(("chat_mock_request", chat_mock_ok and auth_ok and sys_ok))
    checks.append(("chat_mock_http_error", http_err_ok))
    checks.append(("chat_mock_url_error", url_err_ok))

    return checks
