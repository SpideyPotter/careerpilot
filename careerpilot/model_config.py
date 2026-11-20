"""Shared model configuration with explicit, bounded provider requests."""
import re
import os


def load_model_environment(env_file=".env"):
    """Load local configuration without replacing explicitly exported settings."""
    from dotenv import load_dotenv
    load_dotenv(env_file, override=False)
    if not os.getenv("GOOGLE_API_KEY") and os.getenv("GEMINI_API_KEY"):
        os.environ["GOOGLE_API_KEY"] = os.environ["GEMINI_API_KEY"]
    crew_model = os.getenv("CP_CREW_MODEL", "")
    if not os.getenv("CP_REVIEW_MODEL") and crew_model.startswith("gemini/"):
        os.environ["CP_REVIEW_MODEL"] = crew_model.removeprefix("gemini/")


def model_timeout():
    value = float(os.getenv("CP_MODEL_TIMEOUT", "30"))
    if not 1 <= value <= 90:
        raise ValueError("CP_MODEL_TIMEOUT must be between 1 and 90 seconds")
    return value


def crew_model_options(model):
    """CrewAI's timeout field does not configure Gemini's HTTP client."""
    options = {"model": model, "temperature": 0, "timeout": model_timeout()}
    if model.startswith("gemini/"):
        options.update(client_params={"http_options": {
            "timeout": int(model_timeout() * 1000), "retry_options": {"attempts": 1}}},
            max_output_tokens=4096)
        if model.startswith("gemini/gemini-3"):
            options["thinking_config"] = {"include_thoughts": False, "thinking_level": "low"}
        elif model.startswith("gemini/gemini-2.5"):
            options["thinking_config"] = {"include_thoughts": False, "thinking_budget": 0}
    return options


def safe_model_error(exc):
    """Return actionable classifications without leaking provider messages or keys."""
    progress = getattr(exc, "assessment_progress", None)
    if progress:
        return {"error_type": type(exc).__name__, "provider_error_code": None, "retryable": True, **progress}
    code = getattr(exc, "code", None)
    if not isinstance(code, int):
        response = getattr(exc, "response", None)
        code = getattr(response, "status_code", None)
    reason = {400: "invalid_model_request", 401: "authentication_failed", 403: "permission_denied",
              404: "model_not_found", 413: "request_too_large", 429: "rate_limited", 500: "provider_error",
              502: "provider_unavailable", 503: "provider_overloaded", 504: "provider_timeout"}.get(code)
    if reason is None:
        reason = "request_timeout" if "timeout" in type(exc).__name__.lower() else "execution_failed"
    detail = {"error_type": type(exc).__name__, "provider_error_code": code if isinstance(code, int) else None,
              "reason": reason, "retryable": code in {429, 500, 502, 503, 504} or reason == "request_timeout"}
    wait = retry_after(str(exc)) if code == 429 else None
    if wait:
        detail["retry_after"] = wait
    return detail


def retry_after(text):
    """Seconds the provider asked us to wait, e.g. 'retry in 15h12m48.5s' or "retryDelay': '54s'"."""
    found = re.search(r"(?:retry|try again) in ((?:\d+h)?(?:\d+m)?(?:[\d.]+s)?)", text) or re.search(r"retryDelay\W+([\d.]+s)", text)
    if not found or not found.group(1):
        return None
    parts = {unit: value for value, unit in re.findall(r"([\d.]+)([hms])", found.group(1))}
    seconds = float(parts.get("h", 0)) * 3600 + float(parts.get("m", 0)) * 60 + float(parts.get("s", 0))
    return min(seconds, 2 * 86400) or None
