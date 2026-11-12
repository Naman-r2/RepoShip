import json
import logging
import re
import time
from typing import Any, Callable, Dict, Optional
from groq import Groq, RateLimitError, APIStatusError, APITimeoutError
from app.config import settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are an expert Docker engineer. Write a production-sensible Dockerfile for the application "
    "based on its technology stack (e.g. Python, Node.js, Go, Rust, Java, Ruby, PHP, .NET, static web, etc.); "
    "use a pinned slim or alpine base image appropriate for the stack; "
    "for static websites using Nginx, copy assets to /usr/share/nginx/html, and if the main HTML file is named home.html or similar rather than index.html, ensure it is copied or symlinked to index.html so root / resolves cleanly; "
    "copy dependency/manifest files first for layer caching; install dependencies without cache; "
    "run as a non-root user when applicable; EXPOSE the app port if applicable; set a correct CMD or ENTRYPOINT; "
    "never put secrets in the file; output JSON only."
)


def get_groq_client() -> Groq:
    """Initializes and returns a Groq API client."""
    return Groq(
        api_key=settings.groq_api_key or "missing_key",
        timeout=60.0,
        max_retries=0,
    )


def clean_dockerfile_content(content: str) -> str:
    """Strips markdown fences and extra whitespace from dockerfile content."""
    if not content:
        return ""
    text = content.strip()

    # Remove markdown code fences if present
    if text.startswith("```"):
        lines = text.splitlines()
        # Remove first line if it's ``` or ```dockerfile
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        # Remove last line if it's ```
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    return text


def _execute_groq_call_with_retry(
    client: Groq,
    model: str,
    messages: list,
    max_retries: int = 3,
    wait_seconds: float = 5.0,
    timeout: float = 45.0,
    log_fn: Optional[Callable[[str], None]] = None,
) -> str:
    """Executes a Groq chat completion call with rate-limit retry logic and explicit timeout."""
    for attempt in range(max_retries + 1):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=0.2,
                response_format={"type": "json_object"},
                timeout=timeout,
            )
            return response.choices[0].message.content or "{}"
        except (RateLimitError, APIStatusError, APITimeoutError) as e:
            is_retriable = (
                isinstance(e, (RateLimitError, APITimeoutError))
                or getattr(e, "status_code", None) == 429
            )
            if is_retriable and attempt < max_retries:
                err_name = type(e).__name__
                msg = f"Groq request issue ({err_name}). Retrying in {wait_seconds}s (attempt {attempt + 1}/{max_retries})..."
                logger.warning(msg)
                if log_fn:
                    log_fn(msg)
                time.sleep(wait_seconds)
                continue
            raise e
        except Exception as e:
            if "rate_limit" in str(e).lower() and attempt < max_retries:
                msg = f"Groq rate limit encountered. Retrying in {wait_seconds}s (attempt {attempt + 1}/{max_retries})..."
                logger.warning(msg)
                if log_fn:
                    log_fn(msg)
                time.sleep(wait_seconds)
                continue
            raise e
    return "{}"


def _parse_and_validate_response(raw_json: str) -> Dict[str, Any]:
    """Parses JSON output from model and verifies expected keys and format."""
    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError as err:
        raise ValueError(f"Invalid JSON returned by LLM: {err}")

    if not isinstance(data, dict):
        raise ValueError("Model output was not a JSON object")

    raw_df = data.get("dockerfile", "")
    port = data.get("port", None)
    notes = data.get("notes", "")

    cleaned_df = clean_dockerfile_content(str(raw_df))
    if not cleaned_df.startswith("FROM"):
        raise ValueError("Generated Dockerfile does not start with FROM")

    return {
        "dockerfile": cleaned_df,
        "port": port if isinstance(port, (int, type(None))) else None,
        "notes": str(notes),
    }


def generate_dockerfile(
    repo_context: str,
    stack: str,
    client: Optional[Groq] = None,
    model: Optional[str] = None,
    log_fn: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """Asks Groq to generate a production-ready Dockerfile for the repository."""
    client = client or get_groq_client()
    model = model or settings.groq_model

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Repository Stack: {stack}\n\n"
                f"Repository Context:\n{repo_context}\n\n"
                "Generate a production-sensible Dockerfile for this application. "
                "Output JSON with keys: 'dockerfile' (string), 'port' (number or null), 'notes' (short string)."
            ),
        },
    ]

    # First attempt
    raw_response = _execute_groq_call_with_retry(client, model, messages, log_fn=log_fn)
    try:
        return _parse_and_validate_response(raw_response)
    except ValueError as e:
        msg = f"First LLM generation attempt failed validation: {e}. Retrying once..."
        logger.warning(msg)
        if log_fn:
            log_fn(msg)
        # Retry once if output did not start with FROM or was invalid
        messages.append({"role": "assistant", "content": raw_response})
        messages.append({
            "role": "user",
            "content": "Your previous response was invalid or did not start with FROM. Please output valid JSON with a Dockerfile starting directly with FROM.",
        })
        second_response = _execute_groq_call_with_retry(client, model, messages, log_fn=log_fn)
        return _parse_and_validate_response(second_response)


def fix_dockerfile(
    repo_context: str,
    stack: str,
    previous_dockerfile: str,
    error_tail: str,
    client: Optional[Groq] = None,
    model: Optional[str] = None,
    log_fn: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """Asks Groq to repair a failed Dockerfile given the error output and context."""
    client = client or get_groq_client()
    model = model or settings.groq_model

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Repository Stack: {stack}\n\n"
                f"Repository Context:\n{repo_context}\n\n"
                f"Previous Dockerfile:\n```dockerfile\n{previous_dockerfile}\n```\n\n"
                f"Build Error (last 40 lines):\n```\n{error_tail}\n```\n\n"
                "Fix the Dockerfile to resolve the build error. "
                "Return a corrected full Dockerfile in JSON with keys: "
                "'dockerfile' (string starting with FROM), 'port' (number or null), 'notes' (short explanation of changes made)."
            ),
        },
    ]

    raw_response = _execute_groq_call_with_retry(client, model, messages, log_fn=log_fn)
    try:
        return _parse_and_validate_response(raw_response)
    except ValueError as e:
        msg = f"First LLM fix attempt failed validation: {e}. Retrying once..."
        logger.warning(msg)
        if log_fn:
            log_fn(msg)
        messages.append({"role": "assistant", "content": raw_response})
        messages.append({
            "role": "user",
            "content": "Your previous response was invalid or did not start with FROM. Please output valid JSON with a corrected Dockerfile starting directly with FROM.",
        })
        second_response = _execute_groq_call_with_retry(client, model, messages, log_fn=log_fn)
        return _parse_and_validate_response(second_response)
