"""
AI Client Module: Multi-Model Hybrid Router.

Implements a parallel-split architecture:
  Tier 1a (Vision): Gemini 2.5 Flash (free, 20 req/day)
  Tier 1b (Text):   OpenRouter free models (free, ~200 req/day)
  Tier 2  (Paid):   AWS Bedrock (cascades independently per task type)

Each provider's quota is tracked independently. Vision and text tasks
fail over to Bedrock separately — exhausting Gemini does NOT affect
OpenRouter, and vice versa.

Daily quota counters reset at midnight UTC automatically.
"""
import os
import sys
import json
import base64
import time
import datetime
import threading
from dotenv import load_dotenv

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

load_dotenv()

# ---------------------------------------------------------------------------
# Task-to-provider routing configuration
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Task-to-provider routing configuration (Multi-Model Parallel Division of Labor)
# ---------------------------------------------------------------------------
TASK_ROUTING = {
    # Vision tasks (Charts & OCR) → Gemini 2.5 Flash primary
    "vision_ocr":     {"tier1": "gemini",    "tier2_model": "us.anthropic.claude-haiku-4-5-20251001-v1:0", "tier2_api": "anthropic"},
    "vision_extract": {"tier1": "gemini",    "tier2_model": "us.anthropic.claude-haiku-4-5-20251001-v1:0", "tier2_api": "anthropic"},

    # VPA Synthesis → Groq Llama 3.3 70B (14.4k/day free)
    "core_vpa":       {"tier1": "groq",      "tier2_model": "us.anthropic.claude-sonnet-4-6",  "tier2_api": "anthropic"},

    # Trade Retrospective Evaluation → Mistral AI Platform (Mistral Small/Medium)
    "trade_eval":     {"tier1": "mistral",   "tier2_model": "us.meta.llama4-maverick-17b-instruct-v1:0", "tier2_api": "meta"},

    # News & Audio Sentiment Analysis → SambaNova RDU (Meta-Llama 3.3 70B)
    "text_only":      {"tier1": "sambanova", "tier2_model": "us.amazon.nova-micro-v1:0",      "tier2_api": "nova"},
}

# OpenRouter model preferences (best free models)
OPENROUTER_TEXT_MODEL = "nvidia/nemotron-3-ultra-550b-a55b:free"
OPENROUTER_VISION_MODEL = "google/gemma-4-31b-it:free"

# Gemini model
GEMINI_MODEL = "models/gemini-2.5-flash"

# Output budget per call. The VPA synthesis schema is large and the free
# OpenRouter model is a *reasoning* model that spends tokens thinking before
# answering, so 4096 truncated the JSON mid-string. Keep this generous.
MAX_OUTPUT_TOKENS = int(os.getenv("MAX_OUTPUT_TOKENS", "8192"))

# Bedrock read timeout. The VPA synthesis prompt is large and can generate up to
# MAX_OUTPUT_TOKENS, which regularly exceeds botocore's 60s default and surfaced
# as "Read timeout on endpoint URL" — silently pushing the paid reserve into the
# emergency fallback path.
BEDROCK_READ_TIMEOUT = int(os.getenv("BEDROCK_READ_TIMEOUT", "180"))
BEDROCK_CONNECT_TIMEOUT = int(os.getenv("BEDROCK_CONNECT_TIMEOUT", "15"))


def _bedrock_config():
    """botocore config with timeouts sized for long generations."""
    from botocore.config import Config
    return Config(
        read_timeout=BEDROCK_READ_TIMEOUT,
        connect_timeout=BEDROCK_CONNECT_TIMEOUT,
        retries={"max_attempts": 2, "mode": "standard"},
    )

# Shared quota-state file so the live agent process and the dashboard web
# server (separate processes) agree on which lanes are exhausted. Without
# this, the dashboard's fresh router instance would report a lane LIVE even
# after the agent exhausted it.
QUOTA_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "quota_state.json")

# Rolling "brain trace" of recent model calls (prompt + output snippets, any
# provider/task) so the dashboard can stream what each model actually saw and
# said — OCR, chart vision, and the VPA reasoning — not just token counts.
MODEL_TRACE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "model_trace.json")
MODEL_TRACE_MAX = 24


def read_model_trace(limit=24):
    """Return recent brain-trace events, newest first (for the dashboard)."""
    try:
        if os.path.exists(MODEL_TRACE_FILE):
            with open(MODEL_TRACE_FILE, "r", encoding="utf-8") as f:
                events = json.load(f)
            if isinstance(events, list):
                return list(reversed(events))[:limit]
    except Exception:
        pass
    return []


MANDATORY_VPA_SYSTEM_INSTRUCTION = (
    "You are the Alpha Syndicate Trading AI Engine, an institutional financial intelligence system.\n"
    "CRITICAL MANDATE FOR VPA DEFINITION:\n"
    "1. 'VPA' stands STRICTLY and ONLY for Volume Price Analysis based on Anna Coulling's institutional methodology (Candle Spread vs Volume, Effort vs Result, Accumulation, Distribution, Stopping Volume, No Demand/No Supply tests).\n"
    "2. NEVER define or refer to VPA as 'Valuation and Price Analysis', 'Volatility Percentage Analysis', or 'Volume Profile Analysis'.\n"
    "3. Always analyze price structure using Weinstein Stages (Stage 1 Accumulation, Stage 2 Markup, Stage 3 Distribution, Stage 4 Markdown), Wyckoff phases, and Volume-Spread relationship."
)

class AlphaSyndicateAI:
    """
    Unified AI client with per-task-type independent cascading.

    Usage:
        ai = AlphaSyndicateAI()
        result = ai.generate_content(
            task_type="vision_ocr",
            prompt="Extract text from this image",
            images=[image_bytes_dict],
            system_instruction="You are an OCR expert."
        )
    """

    def __init__(self):
        self._lock = threading.Lock()

        # API keys
        self.gemini_api_key = os.getenv("GOOGLE_API_KEY")
        self.openrouter_api_key = os.getenv("OPENROUTER_API_KEY")
        self.groq_api_key = os.getenv("GROQ_API_KEY")
        self.cerebras_api_key = os.getenv("CEREBRAS_API_KEY")
        self.sambanova_api_key = os.getenv("SAMBANOVA_API_KEY")
        self.mistral_api_key = os.getenv("MISTRAL_API_KEY")
        self.bedrock_region = os.getenv("AWS_BEDROCK_REGION", "us-east-1")

        # Per-provider daily quota tracking
        self._quota_state = {
            "gemini":     {"exhausted": False, "reset_date": None, "requests_today": 0},
            "groq":       {"exhausted": False, "reset_date": None, "requests_today": 0},
            "cerebras":   {"exhausted": False, "reset_date": None, "requests_today": 0},
            "sambanova":  {"exhausted": False, "reset_date": None, "requests_today": 0},
            "mistral":    {"exhausted": False, "reset_date": None, "requests_today": 0},
            "openrouter": {"exhausted": False, "reset_date": None, "requests_today": 0},
            "bedrock":    {"exhausted": False, "reset_date": None, "requests_today": 0},
        }

        # Last used provider/model (for dashboard reporting)
        self.last_provider = None
        self.last_model = None
        self.last_task_type = None

        # Lazy-loaded clients
        self._bedrock_client = None
        self._genai_configured = False

        try:
            from groq_bridge import GroqClient
            self._groq_client = GroqClient()
        except Exception:
            self._groq_client = None

        try:
            from cerebras_bridge import CerebrasClient
            self._cerebras_client = CerebrasClient()
        except Exception:
            self._cerebras_client = None

        try:
            from sambanova_bridge import SambaNovaClient
            self._sambanova_client = SambaNovaClient()
        except Exception:
            self._sambanova_client = None

        try:
            from mistral_bridge import MistralClient
            self._mistral_client = MistralClient()
        except Exception:
            self._mistral_client = None

        # Hydrate quota state from the shared file (cross-process visibility)
        self._load_quota_state()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def generate_content(self, task_type, prompt, images=None, system_instruction="", prefer_tier2=False):
        """
        Route an AI request and record a brain-trace snippet of the call.
        """
        if not system_instruction:
            system_instruction = MANDATORY_VPA_SYSTEM_INSTRUCTION
        elif "Volume Price Analysis" not in system_instruction:
            system_instruction = MANDATORY_VPA_SYSTEM_INSTRUCTION + "\n\n" + system_instruction

        result = self._route(task_type, prompt, images, system_instruction, prefer_tier2=prefer_tier2)
        try:
            self._record_trace(task_type, prompt, images, result)
        except Exception as e:
            print(f"[AI ROUTER] Trace record failed: {e}")
        return result

    @staticmethod
    def _record_lane(lane, ok, error=""):
        """Feed a lane outcome to the health circuit breakers (never raises)."""
        try:
            import agent_health
            agent_health.record_lane_result(lane, ok, error)
        except Exception:
            pass

    def _route(self, task_type, prompt, images=None, system_instruction="", prefer_tier2=False):
        """Core routing across providers based on task type and quota state."""
        if task_type not in TASK_ROUTING:
            raise ValueError(f"Unknown task_type: {task_type}. Valid: {list(TASK_ROUTING.keys())}")

        routing = TASK_ROUTING[task_type]
        tier1_provider = routing["tier1"]

        # Reset daily quotas if date has changed
        self._check_quota_reset()

        if prefer_tier2:
            print(f"[AI ROUTER] Escalating task '{task_type}' straight to Tier 2 (Bedrock) by request.")

        # --- TIER 1: Try the free provider ---
        # Skip when the health circuit breaker has tripped this lane: repeated
        # *unusable* output (truncated/non-JSON) is a failure mode quota
        # tracking never caught, and retrying it just wastes cycles.
        lane_tripped = False
        try:
            import agent_health
            lane_tripped = agent_health.is_lane_open(tier1_provider)
            if lane_tripped:
                print(f"[AI ROUTER] Lane '{tier1_provider}' breaker OPEN — routing to Tier 2 for '{task_type}'.")
        except Exception:
            pass

        if not prefer_tier2 and not lane_tripped and not self._is_exhausted(tier1_provider):
            try:
                if tier1_provider == "gemini":
                    result = self._call_gemini(prompt, images, system_instruction)
                elif tier1_provider == "groq" and self._groq_client and self._groq_client.is_configured():
                    result = self._groq_client.generate_content(prompt, images, system_instruction)
                elif tier1_provider == "sambanova" and self._sambanova_client and self._sambanova_client.is_configured():
                    result = self._sambanova_client.generate_content(prompt, images, system_instruction)
                elif tier1_provider == "mistral" and self._mistral_client and self._mistral_client.is_configured():
                    result = self._mistral_client.generate_content(prompt, images, system_instruction)
                elif tier1_provider == "cerebras" and self._cerebras_client and self._cerebras_client.is_configured():
                    result = self._cerebras_client.generate_content(prompt, images, system_instruction)
                elif tier1_provider == "openrouter":
                    has_images = images and len(images) > 0
                    model = OPENROUTER_VISION_MODEL if has_images else OPENROUTER_TEXT_MODEL
                    result = self._call_openrouter(prompt, images, system_instruction, model)
                else:
                    raise ValueError(f"Tier1 provider '{tier1_provider}' not available or unconfigured")

                self._increment_counter(tier1_provider)
                self._redeem_exhaustion(tier1_provider)
                result["provider"] = tier1_provider
                self.last_provider = tier1_provider
                self.last_model = result.get("model", "unknown")
                self.last_task_type = task_type

                self._record_lane(tier1_provider, bool((result.get("text") or "").strip()),
                                  "empty completion")
                return result

            except QuotaExhaustedError:
                print(f"[AI ROUTER] {tier1_provider.upper()} quota exhausted for task '{task_type}'. Cascading...")
                self._mark_exhausted(tier1_provider)
            except Exception as e:
                print(f"[AI ROUTER] {tier1_provider.upper()} failed for task '{task_type}': {e}. Cascading...")
                self._record_lane(tier1_provider, False, str(e))

        # --- TIER 1.2: Try Groq API (14,400 Free Daily Calls - Llama 3.3 70B) for text tasks ---
        if not prefer_tier2 and not images and self._groq_client and self._groq_client.is_configured() and not self._is_exhausted("groq"):
            try:
                print(f"[AI ROUTER] Attempting Groq API (Llama 3.3 70B) for task '{task_type}'...")
                result = self._groq_client.generate_content(prompt, images, system_instruction)
                if result and (result.get("text") or "").strip():
                    self._increment_counter("groq")
                    result["provider"] = "groq"
                    self.last_provider = "groq"
                    self.last_model = result.get("model", "groq/llama-3.3-70b-versatile")
                    self.last_task_type = task_type
                    return result
            except Exception as e:
                print(f"[AI ROUTER] Groq API failed for task '{task_type}': {e}. Cascading...")
                self._mark_exhausted("groq")

        # --- TIER 1.3: Try Cerebras Cloud API (1M Free Daily Tokens - GPT-OSS 120B / Gemma 4 31B) ---
        if not prefer_tier2 and self._cerebras_client and self._cerebras_client.is_configured() and not self._is_exhausted("cerebras"):
            try:
                print(f"[AI ROUTER] Attempting Cerebras Cloud (2,000+ tok/s) for task '{task_type}'...")
                result = self._cerebras_client.generate_content(prompt, images, system_instruction)
                if result and (result.get("text") or "").strip():
                    self._increment_counter("cerebras")
                    result["provider"] = "cerebras"
                    self.last_provider = "cerebras"
                    self.last_model = result.get("model", "cerebras/gpt-oss-120b")
                    self.last_task_type = task_type
                    return result
            except Exception as e:
                print(f"[AI ROUTER] Cerebras API failed for task '{task_type}': {e}. Cascading...")
                self._mark_exhausted("cerebras")

        # --- TIER 1.4: Try SambaNova Cloud API (DeepSeek V3.1 / Llama 3.3 70B) for text tasks ---
        if not prefer_tier2 and not images and self._sambanova_client and self._sambanova_client.is_configured() and not self._is_exhausted("sambanova"):
            try:
                print(f"[AI ROUTER] Attempting SambaNova Cloud (DeepSeek V3.1) for task '{task_type}'...")
                result = self._sambanova_client.generate_content(prompt, images, system_instruction)
                if result and (result.get("text") or "").strip():
                    self._increment_counter("sambanova")
                    result["provider"] = "sambanova"
                    self.last_provider = "sambanova"
                    self.last_model = result.get("model", "sambanova/DeepSeek-R1-Distill-Llama-70B")
                    self.last_task_type = task_type
                    return result
            except Exception as e:
                print(f"[AI ROUTER] SambaNova API failed for task '{task_type}': {e}. Cascading...")
                self._mark_exhausted("sambanova")

        # --- TIER 1.5: Try Mistral AI Cloud API (Mistral Medium / Codestral) for text tasks ---
        if not prefer_tier2 and not images and self._mistral_client and self._mistral_client.is_configured() and not self._is_exhausted("mistral"):
            try:
                print(f"[AI ROUTER] Attempting Mistral AI Cloud for task '{task_type}'...")
                result = self._mistral_client.generate_content(prompt, images, system_instruction)
                if result and (result.get("text") or "").strip():
                    self._increment_counter("mistral")
                    result["provider"] = "mistral"
                    self.last_provider = "mistral"
                    self.last_model = result.get("model", "mistral/mistral-medium-2505")
                    self.last_task_type = task_type
                    return result
            except Exception as e:
                print(f"[AI ROUTER] Mistral API failed for task '{task_type}': {e}. Cascading...")
                self._mark_exhausted("mistral")

        # --- TIER 2: AWS Bedrock fallback ---
        tier2_model = routing["tier2_model"]
        tier2_api = routing["tier2_api"]

        try:
            result = self._call_bedrock(prompt, images, system_instruction, tier2_model, tier2_api)
            self._increment_counter("bedrock")
            result["provider"] = "bedrock"
            self.last_provider = "bedrock"
            self.last_model = tier2_model.split("/")[-1] if "/" in tier2_model else tier2_model
            self.last_task_type = task_type
            return result

        except Exception as e:
            print(f"[AI ROUTER] Bedrock ALSO failed for task '{task_type}': {e}")
            self._record_lane("bedrock", False, str(e))

        # --- EMERGENCY: Cross-provider fallback ---
        emergency_provider = "openrouter" if tier1_provider == "gemini" else "gemini"
        print(f"[AI ROUTER] EMERGENCY: Attempting {emergency_provider.upper()} as last resort for '{task_type}'...")

        try:
            if emergency_provider == "gemini":
                result = self._call_gemini(prompt, images, system_instruction)
            else:
                has_images = images and len(images) > 0
                model = OPENROUTER_VISION_MODEL if has_images else OPENROUTER_TEXT_MODEL
                result = self._call_openrouter(prompt, images, system_instruction, model)

            result["provider"] = emergency_provider
            self.last_provider = emergency_provider
            self.last_model = result.get("model", "unknown")
            return result
        except Exception as final_err:
            print(f"[AI ROUTER] ALL PROVIDERS FAILED for task '{task_type}': {final_err}")
            return {"text": "", "provider": "none", "model": "none", "usage": {}, "error": str(final_err)}

    def get_provider_status(self):
        """Returns current status of each provider for dashboard display."""
        self._check_quota_reset()
        return {
            "gemini": {
                "status": "EXHAUSTED" if self._is_exhausted("gemini") else ("LIVE" if self.gemini_api_key else "NOT_CONFIGURED"),
                "requests_today": self._quota_state["gemini"]["requests_today"],
                "role": "Vision (Charts, OCR)"
            },
            "groq": {
                "status": "EXHAUSTED" if self._is_exhausted("groq") else ("LIVE" if (self._groq_client and self._groq_client.is_configured()) else "NOT_CONFIGURED"),
                "requests_today": self._quota_state["groq"]["requests_today"],
                "role": "Groq Llama 3.3 70B (14,400 Free Req/Day)"
            },
            "cerebras": {
                "status": "EXHAUSTED" if self._is_exhausted("cerebras") else ("LIVE" if (self._cerebras_client and self._cerebras_client.is_configured()) else "NOT_CONFIGURED"),
                "requests_today": self._quota_state["cerebras"]["requests_today"],
                "role": "Cerebras (1M Free Tokens/Day - GPT-OSS 120B / Gemma 4)"
            },
            "sambanova": {
                "status": "EXHAUSTED" if self._is_exhausted("sambanova") else ("LIVE" if (self._sambanova_client and self._sambanova_client.is_configured()) else "NOT_CONFIGURED"),
                "requests_today": self._quota_state["sambanova"]["requests_today"],
                "role": "SambaNova (DeepSeek V3.1 - Unlimited SN40L Speed)"
            },
            "mistral": {
                "status": "EXHAUSTED" if self._is_exhausted("mistral") else ("LIVE" if (self._mistral_client and self._mistral_client.is_configured()) else "NOT_CONFIGURED"),
                "requests_today": self._quota_state["mistral"]["requests_today"],
                "role": "Mistral AI (Mistral Medium / Codestral - 1M tok/min)"
            },
            "openrouter": {
                "status": "EXHAUSTED" if self._is_exhausted("openrouter") else ("LIVE" if self.openrouter_api_key else "NOT_CONFIGURED"),
                "requests_today": self._quota_state["openrouter"]["requests_today"],
                "role": "Text Reasoning (VPA, Eval)"
            },
            "bedrock": {
                "status": "ACTIVE" if (self._is_exhausted("gemini") or self._is_exhausted("openrouter")) else "STANDBY",
                "requests_today": self._quota_state["bedrock"]["requests_today"],
                "role": "Paid Fallback ($140 credits)"
            },
            "last_provider": self.last_provider,
            "last_model": self.last_model,
            "last_task_type": self.last_task_type,
        }

    # ------------------------------------------------------------------
    # Provider Backends
    # ------------------------------------------------------------------
    def _call_gemini(self, prompt, images, system_instruction):
        """Call Google Gemini 2.5 Flash with native SDK & urllib REST API fallback."""
        if not self.gemini_api_key:
            raise Exception("GOOGLE_API_KEY not configured")

        # Try native genai SDK first if installed
        try:
            import warnings
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", category=FutureWarning)
                import google.generativeai as genai
            if not self._genai_configured:
                genai.configure(api_key=self.gemini_api_key)
                self._genai_configured = True

            contents = [prompt]
            if images:
                for img in images:
                    contents.append(img)

            model_kwargs = {"model_name": GEMINI_MODEL}
            if system_instruction:
                model_kwargs["system_instruction"] = system_instruction

            model = genai.GenerativeModel(**model_kwargs)
            response = model.generate_content(contents, request_options={"timeout": 120})
            
            usage = {}
            if hasattr(response, 'usage_metadata') and response.usage_metadata:
                usage = {
                    "prompt_tokens": response.usage_metadata.prompt_token_count,
                    "completion_tokens": response.usage_metadata.candidates_token_count,
                    "total_tokens": response.usage_metadata.total_token_count,
                    "cached_prompt_tokens": getattr(response.usage_metadata, 'cached_content_token_count', 0),
                }

            return {"text": response.text, "model": GEMINI_MODEL, "usage": usage}

        except QuotaExhaustedError:
            raise
        except Exception as sdk_err:
            if "429" in str(sdk_err) or "quota" in str(sdk_err).lower():
                raise QuotaExhaustedError(f"Gemini quota exhausted: {sdk_err}")

            # Fallback to direct HTTP REST API via urllib (zero third-party dependencies)
            # Try multiple Gemini model endpoints if one hits rate-limit (429)
            gemini_model_candidates = [
                "gemini-2.5-flash",
                "gemini-2.0-flash",
                "gemini-2.5-flash-lite",
            ]
            last_err = None
            for g_model in gemini_model_candidates:
                try:
                    import urllib.request
                    import json
                    import base64

                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{g_model}:generateContent?key={self.gemini_api_key}"
                    parts = [{"text": prompt}]
                    
                    if images:
                        for img in images:
                            if isinstance(img, dict) and "data" in img:
                                parts.append({
                                    "inline_data": {
                                        "mime_type": img.get("mime_type", "image/png"),
                                        "data": base64.b64encode(img["data"]).decode('utf-8') if isinstance(img["data"], bytes) else img["data"]
                                    }
                                })

                    payload_dict = {"contents": [{"parts": parts}]}
                    if system_instruction:
                        payload_dict["system_instruction"] = {"parts": [{"text": system_instruction}]}

                    req = urllib.request.Request(url, data=json.dumps(payload_dict).encode('utf-8'), headers={'Content-Type': 'application/json'})
                    with urllib.request.urlopen(req, timeout=60) as resp:
                        res_data = json.loads(resp.read().decode('utf-8'))

                    candidates = res_data.get("candidates", [])
                    text_out = ""
                    if candidates:
                        text_parts = candidates[0].get("content", {}).get("parts", [])
                        text_out = "".join([p.get("text", "") for p in text_parts])

                    usage_meta = res_data.get("usageMetadata", {})
                    usage = {
                        "prompt_tokens": usage_meta.get("promptTokenCount", 0),
                        "completion_tokens": usage_meta.get("candidatesTokenCount", 0),
                        "total_tokens": usage_meta.get("totalTokenCount", 0)
                    }

                    return {"text": text_out, "model": f"models/{g_model}", "usage": usage}

                except urllib.error.HTTPError as http_err:
                    err_body = http_err.read().decode('utf-8', errors='replace')
                    last_err = f"Gemini REST ({g_model}) HTTP Error {http_err.code}: {err_body}"
                    if http_err.code == 429 or "quota" in err_body.lower():
                        print(f"[AI ROUTER] {g_model} rate-limited, trying next Gemini model candidate...")
                        continue
                except Exception as rest_err:
                    last_err = str(rest_err)

            raise QuotaExhaustedError(f"All Gemini model candidates rate-limited: {last_err}")

    def _call_openrouter(self, prompt, images, system_instruction, model):
        """Call OpenRouter via the OpenAI-compatible SDK."""
        if not self.openrouter_api_key:
            raise Exception("OPENROUTER_API_KEY not configured")

        from openai import OpenAI

        client = OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=self.openrouter_api_key
        )

        # Build messages
        messages = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})

        # Build user message content
        user_content = []

        # Add images if present
        if images:
            for img in images:
                if isinstance(img, dict) and "data" in img:
                    mime = img.get("mime_type", "image/png")
                    b64 = base64.b64encode(img["data"]).decode("ascii") if isinstance(img["data"], bytes) else img["data"]
                    user_content.append({
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime};base64,{b64}"}
                    })

        # Add text prompt
        user_content.append({"type": "text", "text": prompt})
        messages.append({"role": "user", "content": user_content})

        try:
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                max_tokens=MAX_OUTPUT_TOKENS,
                extra_headers={"HTTP-Referer": "https://saxon-vpa.local", "X-Title": "Saxon VPA Agent"}
            )
        except Exception as e:
            error_msg = str(e)
            if "429" in error_msg or "rate" in error_msg.lower() or "quota" in error_msg.lower():
                raise QuotaExhaustedError(f"OpenRouter quota exhausted: {error_msg}")
            raise

        # Extract token usage
        usage = {}
        try:
            if hasattr(response, 'usage') and response.usage is not None:
                usage = {
                    "prompt_tokens": getattr(response.usage, 'prompt_tokens', 0) or 0,
                    "completion_tokens": getattr(response.usage, 'completion_tokens', 0) or 0,
                    "total_tokens": getattr(response.usage, 'total_tokens', 0) or 0,
                }
        except Exception:
            pass

        text = ""
        if response.choices and len(response.choices) > 0:
            msg = response.choices[0].message
            if msg and msg.content:
                text = msg.content
        return {"text": text, "model": model, "usage": usage}

    def _call_bedrock(self, prompt, images, system_instruction, model_id, api_format):
        """Call AWS Bedrock via boto3 invoke_model."""
        import boto3

        if self._bedrock_client is None:
            region = os.getenv("AWS_BEDROCK_REGION") or os.getenv("AWS_DEFAULT_REGION") or os.getenv("AWS_REGION", "us-east-1")
            boto_kwargs = {
                "service_name": "bedrock-runtime",
                "region_name": region,
                "config": _bedrock_config(),
            }
            aws_key = os.getenv("AWS_ACCESS_KEY_ID")
            aws_sec = os.getenv("AWS_SECRET_ACCESS_KEY")
            aws_tok = os.getenv("AWS_SESSION_TOKEN")
            if aws_key and aws_sec:
                boto_kwargs["aws_access_key_id"] = aws_key
                boto_kwargs["aws_secret_access_key"] = aws_sec
                if aws_tok:
                    boto_kwargs["aws_session_token"] = aws_tok

            self._bedrock_client = boto3.client(**boto_kwargs)

        if api_format == "anthropic":
            return self._call_bedrock_anthropic(prompt, images, system_instruction, model_id)
        elif api_format == "nova":
            return self._call_bedrock_nova(prompt, images, system_instruction, model_id)
        elif api_format == "meta":
            return self._call_bedrock_meta(prompt, images, system_instruction, model_id)
        else:
            raise ValueError(f"Unknown Bedrock API format: {api_format}")

    def _call_bedrock_anthropic(self, prompt, images, system_instruction, model_id):
        """Anthropic Claude Messages API format for Bedrock."""
        # Build content blocks
        content_blocks = []

        if images:
            for img in images:
                if isinstance(img, dict) and "data" in img:
                    mime = img.get("mime_type", "image/png")
                    b64 = base64.b64encode(img["data"]).decode("ascii") if isinstance(img["data"], bytes) else img["data"]
                    content_blocks.append({
                        "type": "image",
                        "source": {"type": "base64", "media_type": mime, "data": b64}
                    })

        content_blocks.append({"type": "text", "text": prompt})

        payload = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": MAX_OUTPUT_TOKENS,
            "messages": [{"role": "user", "content": content_blocks}]
        }

        if system_instruction:
            payload["system"] = system_instruction

        response = self._bedrock_client.invoke_model(
            modelId=model_id,
            contentType="application/json",
            accept="application/json",
            body=json.dumps(payload)
        )

        result = json.loads(response["body"].read())
        text = result["content"][0]["text"]
        usage = {
            "prompt_tokens": result.get("usage", {}).get("input_tokens", 0),
            "completion_tokens": result.get("usage", {}).get("output_tokens", 0),
            "total_tokens": result.get("usage", {}).get("input_tokens", 0) + result.get("usage", {}).get("output_tokens", 0),
        }

        return {"text": text, "model": model_id, "usage": usage}

    def _call_bedrock_nova(self, prompt, images, system_instruction, model_id):
        """Amazon Nova Messages API format for Bedrock."""
        content_blocks = []

        if images:
            for img in images:
                if isinstance(img, dict) and "data" in img:
                    b64_bytes = img["data"] if isinstance(img["data"], bytes) else base64.b64decode(img["data"])
                    content_blocks.append({
                        "image": {
                            "format": img.get("mime_type", "image/png").split("/")[-1],
                            "source": {"bytes": base64.b64encode(b64_bytes).decode("ascii")}
                        }
                    })

        content_blocks.append({"text": prompt})

        payload = {
            "messages": [{"role": "user", "content": content_blocks}],
            "inferenceConfig": {"maxTokens": MAX_OUTPUT_TOKENS}
        }

        if system_instruction:
            payload["system"] = [{"text": system_instruction}]

        response = self._bedrock_client.invoke_model(
            modelId=model_id,
            contentType="application/json",
            accept="application/json",
            body=json.dumps(payload)
        )

        result = json.loads(response["body"].read())
        text = result["output"]["message"]["content"][0]["text"]
        usage = {
            "prompt_tokens": result.get("usage", {}).get("inputTokens", 0),
            "completion_tokens": result.get("usage", {}).get("outputTokens", 0),
            "total_tokens": result.get("usage", {}).get("totalTokens", 0),
        }

        return {"text": text, "model": model_id, "usage": usage}

    def _call_bedrock_meta(self, prompt, images, system_instruction, model_id):
        """Meta Llama API format for Bedrock (text-only, uses Converse API)."""
        import boto3

        if self._bedrock_client is None:
            self._bedrock_client = boto3.client(
                "bedrock-runtime",
                region_name=self.bedrock_region,
                config=_bedrock_config(),
            )

        full_prompt = ""
        if system_instruction:
            full_prompt += f"{system_instruction}\n\n"
        full_prompt += prompt

        # Use the Converse API for Meta models (more reliable than invoke_model)
        messages = [{"role": "user", "content": [{"text": full_prompt}]}]

        response = self._bedrock_client.converse(
            modelId=model_id,
            messages=messages,
            inferenceConfig={"maxTokens": MAX_OUTPUT_TOKENS}
        )

        text = response["output"]["message"]["content"][0]["text"]
        usage = {
            "prompt_tokens": response.get("usage", {}).get("inputTokens", 0),
            "completion_tokens": response.get("usage", {}).get("outputTokens", 0),
            "total_tokens": response.get("usage", {}).get("totalTokens", 0),
        }

        return {"text": text, "model": model_id, "usage": usage}

    # ------------------------------------------------------------------
    # Quota Management
    # ------------------------------------------------------------------
    def _load_quota_state(self):
        """Merge persisted quota state from the shared file, if present."""
        try:
            if os.path.exists(QUOTA_STATE_FILE):
                with open(QUOTA_STATE_FILE, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                import time
                with self._lock:
                    for provider, state in saved.items():
                        if provider in self._quota_state and isinstance(state, dict):
                            cooldown_until = float(state.get("cooldown_until", 0) or 0)
                            exhausted = bool(state.get("exhausted", False))
                            if exhausted and cooldown_until > 0 and time.time() >= cooldown_until:
                                exhausted = False
                                cooldown_until = 0

                            self._quota_state[provider].update({
                                "exhausted": exhausted,
                                "reset_date": state.get("reset_date"),
                                "requests_today": int(state.get("requests_today", 0) or 0),
                                "cooldown_until": cooldown_until,
                            })
        except Exception as e:
            print(f"[AI ROUTER] Could not load quota state: {e}")

    def _save_quota_state(self):
        """Atomically persist quota state so other processes see exhaustion."""
        try:
            tmp = QUOTA_STATE_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._quota_state, f)
            os.replace(tmp, QUOTA_STATE_FILE)
        except Exception as e:
            print(f"[AI ROUTER] Could not save quota state: {e}")

    def _check_quota_reset(self):
        """Reset daily counters at midnight UTC."""
        today = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d")
        # Pick up any exhaustion flags written by the other process first
        self._load_quota_state()
        changed = False
        with self._lock:
            for provider in self._quota_state:
                if self._quota_state[provider]["reset_date"] != today:
                    self._quota_state[provider]["exhausted"] = False
                    self._quota_state[provider]["requests_today"] = 0
                    self._quota_state[provider]["reset_date"] = today
                    changed = True
        if changed:
            self._save_quota_state()

    def _is_exhausted(self, provider):
        should_save = False
        with self._lock:
            info = self._quota_state.get(provider, {})
            if not info.get("exhausted", False):
                return False

            cooldown_until = info.get("cooldown_until", 0)
            if cooldown_until > 0:
                import time
                if time.time() >= cooldown_until:
                    info["exhausted"] = False
                    info["cooldown_until"] = 0
                    print(f"[AI ROUTER] 60-second rate limit cooldown expired for {provider.upper()}. Auto-unlocked!")
                    should_save = True
                    return False

            return True

        if should_save:
            self._save_quota_state()

    def _redeem_exhaustion(self, provider):
        """Clears exhaustion and cooldown flags for a provider and persists to disk."""
        changed = False
        with self._lock:
            if provider in self._quota_state:
                info = self._quota_state[provider]
                if info.get("exhausted", False) or info.get("cooldown_until", 0) > 0:
                    info["exhausted"] = False
                    info["cooldown_until"] = 0
                    changed = True
                    print(f"[AI ROUTER] Redeemed provider lock for {provider.upper()}. State set to LIVE.")
        if changed:
            self._save_quota_state()

    def redeem_provider(self, provider):
        """Public API to manually redeem/unlock a provider lock."""
        self._redeem_exhaustion(provider)

    def _mark_exhausted(self, provider, is_transient_429=True):
        import time
        with self._lock:
            if provider in self._quota_state:
                self._quota_state[provider]["exhausted"] = True
                if is_transient_429:
                    self._quota_state[provider]["cooldown_until"] = time.time() + 60.0
                    print(f"[AI ROUTER] Marked {provider.upper()} as RATE-LIMITED (60s cooldown).")
                else:
                    self._quota_state[provider]["cooldown_until"] = 0
                    print(f"[AI ROUTER] Marked {provider.upper()} as EXHAUSTED for today.")
        self._save_quota_state()

    def _increment_counter(self, provider):
        with self._lock:
            self._quota_state[provider]["requests_today"] += 1
        self._save_quota_state()

    # ------------------------------------------------------------------
    # Brain trace (recent model I/O snippets for the dashboard stream)
    # ------------------------------------------------------------------
    @staticmethod
    def _clean_snippet(text, limit):
        s = " ".join(str(text or "").split())
        s = s.replace("```json", "").replace("```", "").strip()
        return s[:limit] + ("…" if len(s) > limit else "")

    def _record_trace(self, task_type, prompt, images, result):
        """Append a compact snippet of this call (input + output) to the trace file."""
        if not result:
            return
        provider = result.get("provider", "unknown")
        output = result.get("text", "") or ""
        if provider in (None, "none") and result.get("error"):
            output = "ERROR: " + str(result.get("error"))
        model = result.get("model", "unknown")
        usage = result.get("usage", {}) or {}
        pt = usage.get("prompt_tokens", 0) or 0
        ct = usage.get("completion_tokens", 0) or 0
        total = usage.get("total_tokens", 0) or (pt + ct)
        try:
            from performance_logger import calculate_model_cost
            cost = round(calculate_model_cost(pt, ct, usage.get("cached_prompt_tokens", 0) or 0, model), 6)
        except Exception:
            cost = 0.0
        # Tag execution mode: LIVE_API vs FAILOVER_CASCADE vs MOCK_FALLBACK
        is_error = bool(result.get("error")) or provider in (None, "none") or output.startswith("ERROR:")
        if is_error:
            exec_mode = "MOCK_FALLBACK"
        elif provider in ("groq", "sambanova", "mistral", "cerebras") or (provider == "bedrock" and result.get("cascaded")):
            exec_mode = "FAILOVER_CASCADE"
        else:
            exec_mode = "LIVE_API"

        event = {
            "timestamp": datetime.datetime.now().isoformat(),
            "task_type": task_type,
            "provider": provider,
            "model": model,
            "execution_mode": exec_mode,
            "has_images": bool(images),
            "prompt_preview": self._clean_snippet(prompt, 220),
            "output_preview": self._clean_snippet(output, 420),
            "total_tokens": total,
            "cost": cost,
        }
        self._append_trace(event)

    def _append_trace(self, event):
        with self._lock:
            events = []
            try:
                if os.path.exists(MODEL_TRACE_FILE):
                    with open(MODEL_TRACE_FILE, "r", encoding="utf-8") as f:
                        events = json.load(f)
                    if not isinstance(events, list):
                        events = []
            except Exception:
                events = []
            events.append(event)
            events = events[-MODEL_TRACE_MAX:]
            try:
                tmp = MODEL_TRACE_FILE + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(events, f)
                os.replace(tmp, MODEL_TRACE_FILE)
            except Exception as e:
                print(f"[AI ROUTER] Could not save model trace: {e}")


class QuotaExhaustedError(Exception):
    """Raised when a provider returns a 429 / quota exceeded error."""
    pass


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("=== AlphaSyndicateAI Router Self-Test ===\n")
    ai = AlphaSyndicateAI()

    # Test 1: Text-only via OpenRouter
    print("Test 1: Text task via OpenRouter...")
    result = ai.generate_content("text_only", "What is 2+2? Reply with just the number.")
    print(f"  Provider: {result['provider']}, Model: {result['model']}")
    print(f"  Response: {result['text'][:100]}")
    print(f"  Usage: {result['usage']}\n")

    # Test 2: Provider status
    print("Test 2: Provider Status...")
    status = ai.get_provider_status()
    for p, s in status.items():
        if isinstance(s, dict):
            print(f"  {p}: {s['status']} | {s.get('role', '')} | Requests today: {s.get('requests_today', 0)}")

    print("\n=== Self-Test Complete ===")
