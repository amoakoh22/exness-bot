"""
Mistral AI Platform API Bridge.

Provides access to Mistral AI models (Mistral Large, Mistral Medium, Ministral 8b, Codestral)
with high throughput (up to 1,000,000 tokens/minute) on api.mistral.ai.

Environment Variables:
    MISTRAL_API_KEY - Mistral API Key (from console.mistral.ai / admin.mistral.ai)
"""
import os
import sys
import json
import urllib.request
import urllib.parse
import urllib.error
from dotenv import load_dotenv

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

load_dotenv()

MISTRAL_ENDPOINT = "https://api.mistral.ai/v1/chat/completions"
DEFAULT_MISTRAL_MODEL = "mistral-medium-2505"

class MistralNotConfiguredError(Exception):
    pass

class MistralQuotaExhaustedError(Exception):
    pass


class MistralClient:
    """
    Client for Mistral AI Platform API.
    Supports mistral-large-2512, mistral-medium-2505, ministral-8b-2512, and codestral-2508.
    """
    def __init__(self):
        self.api_key = os.getenv("MISTRAL_API_KEY")

    def is_configured(self):
        return bool(self.api_key and len(self.api_key) > 5)

    def generate_content(self, prompt, images=None, system_instruction="", model=None):
        """
        Sends prompt to Mistral AI API.

        Returns dict: {'text': response_text, 'model': model_name, 'provider': 'mistral', 'usage': {...}}
        """
        if not self.is_configured():
            raise MistralNotConfiguredError("MISTRAL_API_KEY not set or invalid.")

        target_model = model or DEFAULT_MISTRAL_MODEL

        # Build OpenAI-compatible messages array
        messages = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})

        messages.append({"role": "user", "content": prompt})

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
                if urllib.parse.urlparse(MISTRAL_ENDPOINT).scheme != "https":
                    raise ValueError("Mistral endpoint must use https")
                request = urllib.request.Request(MISTRAL_ENDPOINT, data=req_data, headers=headers, method="POST")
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
                        model=f"mistral/{target_model}"
                    )
                except Exception as e:
                    print(f"[MISTRAL BRIDGE] Failed to log token usage: {e}")

                return {
                    "text": text,
                    "provider": "mistral",
                    "model": f"mistral/{target_model}",
                    "usage": {
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "total_tokens": total_tokens
                    }
                }

            except urllib.error.HTTPError as e:
                err_text = e.read().decode('utf-8', errors='replace')
                if e.code in (402, 429):
                    raise MistralQuotaExhaustedError(f"Mistral Quota/Rate Limited ({e.code}): {err_text}")
                raise Exception(f"Mistral HTTP Error {e.code}: {err_text}")
            except Exception as e:
                last_err = e
                import time
                time.sleep(1.5)

        raise Exception(f"Mistral Connection Failure after 3 retries: {last_err}")
