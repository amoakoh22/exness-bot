"""
SambaNova Cloud RDU API Bridge.

Provides high-speed inference on SambaNova SN40L Reconfigurable Dataflow Units (RDUs)
for models like DeepSeek-V3.1, Meta-Llama-3.3-70B-Instruct, and Qwen-2.5-72B.

Environment Variables:
    SAMBANOVA_API_KEY - SambaNova API Key (from cloud.sambanova.ai)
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

SAMBANOVA_ENDPOINT = "https://api.sambanova.ai/v1/chat/completions"
DEFAULT_SAMBANOVA_MODEL = "Meta-Llama-3.3-70B-Instruct"

class SambaNovaNotConfiguredError(Exception):
    pass

class SambaNovaQuotaExhaustedError(Exception):
    pass


class SambaNovaClient:
    """
    Client for SambaNova Cloud API.
    Supports DeepSeek-V3.1, Meta-Llama-3.3-70B-Instruct, and Qwen-2.5-72B.
    """
    def __init__(self):
        self.api_key = os.getenv("SAMBANOVA_API_KEY")

    def is_configured(self):
        return bool(self.api_key and len(self.api_key) > 5)

    def generate_content(self, prompt, images=None, system_instruction="", model=None):
        """
        Sends prompt to SambaNova Cloud API.

        Returns dict: {'text': response_text, 'model': model_name, 'provider': 'sambanova', 'usage': {...}}
        """
        if not self.is_configured():
            raise SambaNovaNotConfiguredError("SAMBANOVA_API_KEY not set or invalid.")

        target_model = model or DEFAULT_SAMBANOVA_MODEL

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
                if urllib.parse.urlparse(SAMBANOVA_ENDPOINT).scheme != "https":
                    raise ValueError("SambaNova endpoint must use https")
                request = urllib.request.Request(SAMBANOVA_ENDPOINT, data=req_data, headers=headers, method="POST")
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
                        model=f"sambanova/{target_model}"
                    )
                except Exception as e:
                    print(f"[SAMBANOVA BRIDGE] Failed to log token usage: {e}")

                return {
                    "text": text,
                    "provider": "sambanova",
                    "model": f"sambanova/{target_model}",
                    "usage": {
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "total_tokens": total_tokens
                    }
                }

            except urllib.error.HTTPError as e:
                err_text = e.read().decode('utf-8', errors='replace')
                if e.code in (402, 429):
                    raise SambaNovaQuotaExhaustedError(f"SambaNova Quota/Rate Limited ({e.code}): {err_text}")
                raise Exception(f"SambaNova HTTP Error {e.code}: {err_text}")
            except Exception as e:
                last_err = e
                import time
                time.sleep(1.5)

        raise Exception(f"SambaNova Connection Failure after 3 retries: {last_err}")
