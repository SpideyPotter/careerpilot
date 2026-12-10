"""Fallback across model providers when one reaches its rate limit.

CP_CREW_MODEL stays the primary model (it also scopes cached assessments).
CP_FALLBACK_MODELS is an ordered, comma-separated list tried after it, e.g.
    gemini/gemini-3.5-flash,groq/openai/gpt-oss-120b,openrouter/meta-llama/llama-3.3-70b-instruct:free
A model is skipped while it is cooling down after a rate limit, and entries whose
provider key is not configured are ignored. Keys are read from the environment only.

Extra Gemini keys (GEMINI_API_KEY_2, GEMINI_API_KEY_3, ...) each add their own free
quota when they belong to different Google Cloud projects. Every Gemini entry is tried
on each key in turn, written internally as ``gemini/<model>#2``; each key has its own
cooldown and request pacing.
"""
import os
import time

from sqlalchemy import Column, Float, MetaData, String, Table, insert, select, update
from sqlalchemy.exc import IntegrityError

from careerpilot.model_config import crew_model_options, retry_after, safe_model_error

# Providers reached through an OpenAI-compatible endpoint that CrewAI has no native route for.
COMPATIBLE = {
    'groq': ('https://api.groq.com/openai/v1', 'GROQ_API_KEY'),
    'mistral': ('https://api.mistral.ai/v1', 'MISTRAL_API_KEY'),
    'zai': ('https://api.z.ai/api/paas/v4', 'ZAI_API_KEY'),
}
# Providers CrewAI routes natively, with the key each needs.
NATIVE_KEYS = {'gemini': ('GOOGLE_API_KEY', 'GEMINI_API_KEY'), 'openrouter': ('OPENROUTER_API_KEY',),
               'cerebras': ('CEREBRAS_API_KEY',)}
# Seconds between requests per provider, kept under each free tier's per-minute limit.
# Groq's free tier allows 8,000 tokens a minute and one ranked role uses about 3,500.
SPACING = {'gemini': 6, 'groq': 30, 'openrouter': 3.5, 'mistral': 2, 'cerebras': 2.5}
# Most roles a single request may carry, for providers with small per-minute token budgets.
MAX_JOBS = {'groq': 1}
# Groq counts the reserved answer length against its per-minute budget; a ranked role needs about 800.
MAX_OUTPUT = {'groq': 2500}
FAILOVER = {'rate_limited', 'provider_unavailable', 'provider_overloaded', 'provider_timeout'}

metadata = MetaData()
cooldowns = Table('model_cooldowns', metadata, Column('model', String, primary_key=True),
                  Column('until', Float, nullable=False))


class ModelsExhausted(Exception):
    """Every configured model is rate limited; carries the shortest wait for the retry scheduler."""
    code = 429

    def __init__(self, wait):
        self.wait = max(60, wait)
        super().__init__(f'All configured models are rate limited or busy. Please retry in {int(self.wait)}s')


class BatchTooLarge(Exception):
    """The only models with capacity cannot take this many roles at once; retry them one by one."""


def provider(model):
    return model.split('/', 1)[0]


def split_key(model):
    """``gemini/x#2`` -> (``gemini/x``, 2); an entry without a suffix uses the default key (None)."""
    base, _, slot = model.partition('#')
    return base, int(slot) if slot.isdigit() else None


def pacing_slot(model):
    base, slot = split_key(model)
    return provider(base) + (f'#{slot}' if slot else '')


def gemini_key_slots():
    found = []
    for name, value in os.environ.items():
        number = name.removeprefix('GEMINI_API_KEY_')
        if name.startswith('GEMINI_API_KEY_') and number.isdigit() and int(number) > 1 and value.strip():
            found.append(int(number))
    return sorted(found)


def configured(model):
    name = provider(model)
    if name in COMPATIBLE:
        return bool(os.getenv(COMPATIBLE[name][1], '').strip())
    return any(os.getenv(key) for key in NATIVE_KEYS.get(name, ())) if name in NATIVE_KEYS else True


def chain():
    models = [os.environ['CP_CREW_MODEL']]
    for model in os.getenv('CP_FALLBACK_MODELS', '').split(','):
        model = model.strip()
        if model and model not in models:
            models.append(model)
    models = [models[0]] + [model for model in models[1:] if configured(model)]
    slots = gemini_key_slots()
    expanded = []
    for model in models:
        expanded.append(model)
        if provider(model) == 'gemini':
            expanded.extend(f'{model}#{slot}' for slot in slots)
    return expanded


def llm_options(model):
    model, slot = split_key(model)
    name = provider(model)
    if name not in COMPATIBLE:
        options = crew_model_options(model)
        if slot:
            options['api_key'] = os.environ[f'GEMINI_API_KEY_{slot}'].strip()
        return options
    base_url, key = COMPATIBLE[name]
    if name == 'zai':
        base_url = os.getenv('ZAI_BASE_URL', '').strip() or base_url
    options = crew_model_options(model)
    # custom_openai strips one leading "openai/", so the provider's own id is passed through unchanged.
    options.update(model='openai/' + model.split('/', 1)[1], custom_openai=True, base_url=base_url,
                   api_key=os.environ[key].strip(), max_tokens=MAX_OUTPUT.get(name, 4096))
    return options


def _store():
    from careerpilot.store import Store
    store = Store()
    metadata.create_all(store.engine)
    return store


def cooling(store):
    with store.engine.connect() as connection:
        return {row.model: row.until for row in connection.execute(select(cooldowns))}


def cool(store, model, seconds):
    until = time.time() + seconds
    with store.engine.begin() as connection:
        try:
            connection.execute(insert(cooldowns).values(model=model, until=until))
        except IntegrityError:
            connection.execute(update(cooldowns).where(cooldowns.c.model == model).values(until=until))


def call_with_fallback(attempt, *, store=None, pace=None, models=None, size=None):
    """Run ``attempt(model, llm_options)`` on the first model that is not rate limited.

    Returns ``(model, result)``. Non-capacity errors propagate unchanged, so invalid
    output or authentication problems are never hidden by switching providers.
    """
    store = store or _store()
    if pace is None:
        from careerpilot.model_pacing import wait_for_slot as pace
    now = time.time()
    held = cooling(store)
    waits = []
    too_large = False
    for model in models or chain():
        if held.get(model, 0) > now:
            waits.append(held[model] - now)
            continue
        if size and size > MAX_JOBS.get(provider(model), size):
            too_large = True
            continue
        pace(pacing_slot(model), SPACING.get(provider(model), 6))
        try:
            return model, attempt(model, llm_options(model))
        except Exception as exc:
            detail = safe_model_error(exc)
            if detail.get('reason') == 'request_too_large':
                too_large = True
                continue
            if detail.get('reason') not in FAILOVER:
                raise
            wait = detail.get('retry_after') or retry_after(str(exc)) or 60
            cool(store, model, wait)
            waits.append(wait)
    if too_large and size and size > 1:
        raise BatchTooLarge()
    raise ModelsExhausted(min(waits) if waits else 60)
