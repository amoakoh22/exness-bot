"""
Cerebras Wafer-Scale Engine API Bridge.

Provides high-speed inference (2,000+ tokens/sec) with 1,000,000 free daily tokens
and 2,400 free daily requests per model on cloud.cerebras.ai.

Environment Variables:
    CEREBRAS_API_KEY - Cerebras API Key (from cloud.cerebras.ai)
"""
import os
import sys
import json
import base64
import urllib.request
import urllib.parse
import urllib.error
from dotenv import load_dotenv

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

load_dotenv()

CEREBRAS_ENDPOINT = "https://api.cerebras.ai/v1/chat/completions"
DEFAULT_CEREBRAS_TEXT_MODEL = "gpt-oss-120b"
DEFAULT_CEREBRAS_VISION_MODEL = "gemma-4-31b"

class CerebrasNotConfiguredError(Exception):
    pass

class CerebrasQuotaExhaustedError(Exception):
    pass


class CerebrasClient:
    """
    Client for Cerebras Cloud API.
    Supports gpt-oss-120b, gemma-4-31b, zai-glm-4.7, and Llama models at 2,000+ tokens/sec.
    """
    def __init__(self):
        self.api_key = os.getenv("CEREBRAS_API_KEY")

    def is_configured(self):
        return bool(self.api_key and len(self.api_key) > 5)

    def generate_content(self, prompt, images=None, system_instruction="", model=None):
        """
        Sends prompt (and optional base64 image data) to Cerebras Cloud API.

        Returns dict: {'text': response_text, 'model': model_name, 'provider': 'cerebras', 'usage': {...}}
        """
        if not self.is_configured():
            raise CerebrasNotConfiguredError("CEREBRAS_API_KEY not set or invalid.")

        has_images = images and len(images) > 0
        target_model = model or (DEFAULT_CEREBRAS_VISION_MODEL if has_images else DEFAULT_CEREBRAS_TEXT_MODEL)

        # Build OpenAI-compatible messages array
        messages = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})

        user_content = []
        if prompt:
            user_content.append({"type": "text", "text": prompt})

        if has_images:
            for img in images:
                if isinstance(img, str) and img.startswith("data:image"):
                    user_content.append({"type": "image_url", "image_url": {"url": img}})
                elif isinstance(img, str) and os.path.exists(img):
                    try:
                        with open(img, "rb") as f:
                            b64 = base64.b64encode(f.read()).decode('utf-8')
                        mime = "image/png"
                        if img.lower().endswith(".jpg") or img.lower().endswith(".jpeg"):
                            mime = "image/jpeg"
                        user_content.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})
                    except Exception as e:
                        print(f"[CEREBRAS BRIDGE] Warning: Failed to encode image {img}: {e}")

        # If user_content is only text string, simplify payload
        if len(user_content) == 1 and user_content[0]["type"] == "text":
            messages.append({"role": "user", "content": prompt})
        else:
            messages.append({"role": "user", "content": user_content})

        payload = {
            "model": target_model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": 4096
        }

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }

        req_data = json.dumps(payload).encode('utf-8')

        last_err = None
        for attempt in range(3):
            try:
                if urllib.parse.urlparse(CEREBRAS_ENDPOINT).scheme != "https":
                    raise ValueError("Cerebras endpoint must use https")
                request = urllib.request.Request(CEREBRAS_ENDPOINT, data=req_data, headers=headers, method="POST")
                # Scheme validated to https above
                with urllib.request.urlopen(request, timeout=30) as resp:  # nosec B310
                    res_body = json.loads(resp.read().decode('utf-8'))

                choices = res_body.get("choices", [])
                text = ""
                if choices:
                    msg = choices[0].get("message", {})
                    text = msg.get("content", "") or ""

                usage = res_body.get("usage", {})
                prompt_tokens = usage.get("prompt_tokens", 0)
                completion_tokens = usage.get("completion_tokens", 0)
                total_tokens = usage.get("total_tokens", prompt_tokens + completion_tokens)

                # Log tokens to performance_logger SQLite DB
                try:
                    import performance_logger
                    performance_logger.log_token_usage(
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        total_tokens=total_tokens,
                        model=f"cerebras/{target_model}"
                    )
                except Exception as e:
                    print(f"[CEREBRAS BRIDGE] Failed to log token usage: {e}")

                return {
                    "text": text,
                    "provider": "cerebras",
                    "model": f"cerebras/{target_model}",
                    "usage": {
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "total_tokens": total_tokens
                    }
                }

            except urllib.error.HTTPError as e:
                err_text = e.read().decode('utf-8', errors='replace')
                if e.code in (402, 429):
                    raise CerebrasQuotaExhaustedError(f"Cerebras Quota/Payment Required ({e.code}): {err_text}")
                raise Exception(f"Cerebras HTTP Error {e.code}: {err_text}")
            except Exception as e:
                last_err = e
                import time
                time.sleep(1.5)

        raise Exception(f"Cerebras Connection Failure after 3 retries: {last_err}")
