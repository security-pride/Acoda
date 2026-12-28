import logging
import subprocess

import keyring
from openai import OpenAI

logger = logging.getLogger(__name__)

_KEYRING_SERVICE = "acoda"
_DEEPSEEK_BASE_URL = "https://api.deepseek.com"
_FALLBACK_RESPONSE = "***Deobfuscated Code***\nNo code to return"

DEFAULT_API_MODEL = "deepseek-chat"
DEFAULT_LOCAL_MODEL = "gemma4:e4b"


def _get_api_key(key_name: str) -> str:
    api_key = keyring.get_password(_KEYRING_SERVICE, key_name)
    if not api_key:
        raise RuntimeError(
            f"API key '{key_name}' not found in keyring under service '{_KEYRING_SERVICE}'. "
            f"Save it with: keyring set {_KEYRING_SERVICE} {key_name}"
        )
    return api_key


def _call_ollama(
    prompt: str,
    role_prompt: str,
    model_name: str,
    timeout: int = 600,
) -> str:
    logger.info("Using ollama command line interface with model %s", model_name)
    full_prompt = f"{role_prompt}\n\n{prompt}" if role_prompt else prompt
    cmd = ["ollama", "run", model_name, "--think=false"]

    try:
        result = subprocess.run(
            cmd,
            check=False,
            input=full_prompt,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if result.returncode != 0:
            logger.error(
                "Ollama command failed with return code: %s", result.returncode
            )
            logger.error("Stderr: %s", result.stderr)
            raise RuntimeError(f"Ollama command failed: {result.stderr}")

        response = result.stdout.strip()
        if not response:
            raise RuntimeError("Empty response from ollama command")

        logger.info(
            "Successfully got response from %s, length: %d", model_name, len(response)
        )
        logger.debug("Response: %s", response)
        return response
    except subprocess.TimeoutExpired:
        logger.error("Ollama command timed out after %d seconds", timeout)
        return _FALLBACK_RESPONSE
    except Exception as e:
        logger.error("Ollama command failed: %s", e)
        return _FALLBACK_RESPONSE


def _call_api(prompt: str, role_prompt: str, model_name: str) -> str:
    client = OpenAI(
        api_key=_get_api_key("DEEPSEEK_API_KEY"),
        base_url=_DEEPSEEK_BASE_URL,
    )

    try:
        logger.info(
            "Calling API LLM %s with prompt length: %d", model_name, len(prompt)
        )
        response = client.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": role_prompt},
                {"role": "user", "content": prompt},
            ],
            reasoning_effort="low",
            extra_body={"thinking": {"type": "enabled"}},
            stream=False,
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logger.error("LLM call failed: %s", e)
        print(f"LLM call failed: {e}")
        return _FALLBACK_RESPONSE


def call_llm(
    prompt: str,
    lang: str = "Python",
    role_prompt: str = "",
    model_name: str | None = None,
    is_local: bool = False,
    timeout: int = 600,
) -> str:
    """Call an LLM via local Ollama CLI (`is_local=True`) or the remote API (`is_local=False`)."""
    if not role_prompt:
        role_prompt = f"You are a very useful {lang} code assistant."

    if model_name is None:
        model_name = DEFAULT_LOCAL_MODEL if is_local else DEFAULT_API_MODEL

    if is_local:
        return _call_ollama(prompt, role_prompt, model_name, timeout=timeout)
    return _call_api(prompt, role_prompt, model_name)
