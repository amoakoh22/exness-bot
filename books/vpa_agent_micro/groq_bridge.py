"""
Groq High-Speed API Bridge.

Provides access to Groq's 14,400 free daily API calls for models like
Llama-3.3-70B-Versatile and DeepSeek-R1-Distill-Llama-70B.

Environment Variables:
    GROQ_API_KEY - Groq API Key (from console.groq.com)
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

GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_GROQ_MODEL = "llama-3.3-70b-versatile"

class GroqNotConfiguredError(Exception):
    pass

class GroqQuotaExhaustedError(Exception):
    pass


class GroqClient:
    """
    Client for Groq API models.
    Supports Llama 3.3 70B Versatile, DeepSeek R1 Distill 70B, and Mixtral.
    """
    def __init__(self):
        self.api_key = os.getenv("GROQ_API_KEY")

    def is_configured(self):
        return bool(self.api_key and self.api_key.startswith("gsk_"))

    def generate_content(self, prompt, images=None, system_instruction="", model=None):
        """
        Sends prompt to Groq API.

        Returns dict: {'text': response_text, 'model': model_name, 'provider': 'groq', 'usage': {...}}
        """
        if not self.is_configured():
            raise GroqNotConfiguredError("GROQ_API_KEY not set or invalid.")

        target_model = model or DEFAULT_GROQ_MODEL

        # Build messages payload (OpenAI compatible schema)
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
                if urllib.parse.urlparse(GROQ_ENDPOINT).scheme != "https":
                    raise ValueError("Groq endpoint must use https")
                request = urllib.request.Request(GROQ_ENDPOINT, data=req_data, headers=headers, method="POST")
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
                        model=f"groq/{target_model}"
                    )
                except Exception as e:
                    print(f"[GROQ BRIDGE] Failed to log token usage: {e}")

                return {
                    "text": text,
                    "provider": "groq",
                    "model": f"groq/{target_model}",
                    "usage": {
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "total_tokens": total_tokens
                    }
                }

            except urllib.error.HTTPError as e:
                err_text = e.read().decode('utf-8', errors='replace')
                if e.code == 429:
                    raise GroqQuotaExhaustedError(f"Groq Rate Limited (429): {err_text}")
                raise Exception(f"Groq HTTP Error {e.code}: {err_text}")
            except Exception as e:
                last_err = e
                import time
                time.sleep(1.5)

        raise Exception(f"Groq Connection Failure after 3 retries: {last_err}")
