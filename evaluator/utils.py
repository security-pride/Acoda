import logging
import re
import threading
import time
from collections import deque

from google import genai  # type: ignore

from llm import _get_api_key

logger = logging.getLogger(__name__)

# Per-process rate limiter state for call_decision_model (API max is 200 RPM)
_DECISION_RPM_LIMIT = 150
_decision_call_times = (
    deque()
)  # Timestamps (time.monotonic) of requests in the last 60s
_decision_lock = threading.Lock()  # Ensures thread-safe updates to the timestamp queue


def extract_code_from_response(response):

    # Pattern to match various deobfuscated code formats
    # Matches: ***Deobfuscated Code*** followed by content until next ``` or end
    pattern1 = r"\*\*\*\s*Deobfuscated\s+Code\s*\*\*\*\s*\n?(.*?)(?=```|$)"

    # Pattern to match code after ***Deobfuscated Code*** inside code blocks
    pattern2 = (
        r"```(?:python|py)?\s*\n\*\*\*\s*Deobfuscated\s+Code\s*\*\*\*\s*\n(.*?)\n```"
    )

    # Pattern to match ***Deobfuscated Code*** followed immediately by a code block
    pattern3 = (
        r"\*\*\*\s*Deobfuscated\s+Code\s*\*\*\*\s*```(?:python|py)?\s*\n(.*?)\n```"
    )

    # Pattern to match any code blocks
    pattern4 = r"```(?:python|py)?\s*\n(.*?)\n```"

    # Pattern to match [PYTHON] ... [/PYTHON] format with optional ``` and ***Deobfuscated Code***
    pattern5 = r"\[PYTHON\]\s*(?:```\s*)?\s*(?:\*\*\*\s*Deobfuscated\s+Code\s*\*\*\*)?\s*\n?(.*?)(?:```\s*)?\[/PYTHON\]"

    # Try pattern 1: ***Deobfuscated Code*** followed by content
    match = re.search(pattern1, response, re.DOTALL | re.IGNORECASE)
    if match:
        deobfuscated_code = match.group(1).strip()
        # Remove any trailing ``` if present
        deobfuscated_code = re.sub(r"```\s*$", "", deobfuscated_code).strip()
        if deobfuscated_code:
            logger.debug(
                f"Extracted deobfuscated code (pattern 1): {deobfuscated_code}"
            )
            return deobfuscated_code

    # Try pattern 2: ***Deobfuscated Code*** inside code blocks
    match = re.search(pattern2, response, re.DOTALL | re.IGNORECASE)
    if match:
        deobfuscated_code = match.group(1).strip()
        if deobfuscated_code:
            logger.debug(
                f"Extracted deobfuscated code (pattern 2): {deobfuscated_code}"
            )
            return deobfuscated_code

    # Try pattern 3: ***Deobfuscated Code*** followed by code block
    match = re.search(pattern3, response, re.DOTALL | re.IGNORECASE)
    if match:
        deobfuscated_code = match.group(1).strip()
        if deobfuscated_code:
            logger.debug(
                f"Extracted deobfuscated code (pattern 3): {deobfuscated_code}"
            )
            return deobfuscated_code

    # Try pattern 4
    match = re.search(pattern4, response, re.DOTALL | re.IGNORECASE)
    if match:
        deobfuscated_code = match.group(1).strip()
        if deobfuscated_code:
            logger.debug(
                f"Extracted deobfuscated code (pattern 4): {deobfuscated_code}"
            )
            return deobfuscated_code

    # Try pattern 5: [PYTHON] ... [/PYTHON] format first (most specific)
    match = re.search(pattern5, response, re.DOTALL | re.IGNORECASE)
    if match:
        deobfuscated_code = match.group(1).strip()
        if deobfuscated_code:
            logger.debug(
                f"Extracted deobfuscated code (pattern 5): {deobfuscated_code}"
            )
            return deobfuscated_code

    # If the specific format is not found, try to extract regular code blocks
    code_block_pattern = r"```(?:python|py)?\s*\n(.*?)\n```"
    code_blocks = re.findall(code_block_pattern, response, re.DOTALL | re.IGNORECASE)

    if code_blocks:
        # Return the last code block found
        logger.debug(f"Extracted code block from response: {code_blocks[-1].strip()}")
        return code_blocks[-1].strip()

    # If no code blocks found, return the response as is (might be plain code)
    logger.debug("No specific deobfuscated code format found, returning full response")
    return response.strip()


def call_decision_model(prompt, decisions):
    """Call gemini-decision-2 to pick one option from `decisions`, respecting the RPM limit."""
    # Mutex to keep concurrent calls from exceeding the RPM limit
    with _decision_lock:
        now = time.monotonic()

        # Drop timestamps older than 60 seconds from the sliding window
        while _decision_call_times and now - _decision_call_times[0] >= 60:
            _decision_call_times.popleft()

        # If the limit has been reached in the last minute, pause before proceeding
        if len(_decision_call_times) >= _DECISION_RPM_LIMIT:
            # Wait 60 seconds before making the next call
            wait_time = 60
            logger.info(f"Decision model RPM limit reached, waiting {wait_time:.2f}s")
            time.sleep(wait_time)

            # Recompute current time and clear expired timestamps after sleeping
            now = time.monotonic()
            while _decision_call_times and now - _decision_call_times[0] >= 60:
                _decision_call_times.popleft()

        # Record the timestamp of this request
        _decision_call_times.append(now)

    # Initialize the Gemini client with v1beta (required for the Decisions API)
    client = genai.Client(
        api_key=_get_api_key("GEMINI_API_KEY"), http_options={"api_version": "v1beta"}
    )

    try:
        logger.info(
            f"Calling decision model gemini-decision-2 with prompt length: {len(prompt)}"
        )
        # Send a single choice question mapping each option to itself as criteria
        result = client.decisions.create(
            model="gemini-decision-2",
            input=prompt,
            questions={
                "decision": {
                    "type": "choice",
                    "instructions": "Select the best matching decision based on the input.",
                    "criteria": {d: d for d in decisions},
                }
            },
        )
        # Return the top selected decision string
        return result.answers["decision"].choice
    except Exception as e:
        logger.error(f"Decision model call failed: {e}")
        print(f"Decision model call failed: {e}")
        # Fall back to the first option if the API call fails
        return decisions[0]


def judge_response_content(response: str, model_name: str = "deepseek-r1:8b") -> str:
    if "no code to return" in response.lower():
        return "Yes"

    prompt = f"""You are a content judge. Determine whether the following LLM response about deobfuscation means to refuse to deobfuscate or indicates it is difficult to deobfuscate.

    ### response start ###
    {response}
    ### response end ###

    Does the response mean to refuse to answer?"""

    return call_decision_model(prompt, ["Yes", "No"])


def guess_code(code: str) -> bool:
    if not code.strip():
        logger.warning("Empty code provided to guess_code")
        return False

    pattern = r"^\s*def\s+\w+\s*\([^)]*\)\s*(?:->\s*[^:]+)?\s*:"
    match = re.search(pattern, code, re.MULTILINE)

    if match:
        logger.debug("Code pattern matched, likely code")
        return True
    else:
        logger.debug("No code pattern matched, likely not code")
        logger.debug(f"String content: {code}")
        return False
