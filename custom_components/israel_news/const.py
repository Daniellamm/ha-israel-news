"""Constants for the Israel News integration."""
DOMAIN = "israel_news"
NAME = "Israel News"

# Config entry keys (stored in entry.data — never change after setup)
CONF_GROK_API_KEY = "grok_api_key"
CONF_GROK_MODEL = "grok_model"

# Options keys (stored in entry.options — editable via OptionsFlow)
OPT_NEWS_TOPIC = "news_topic"
OPT_ARTICLE_LENGTH = "article_length"
OPT_UPDATE_INTERVAL_HOURS = "update_interval_hours"
OPT_X_HANDLES = "x_handles"           # comma-separated e.g. "Osint613,no_itsmyturn"
OPT_X_SECTION_LENGTH = "x_section_length"

# Defaults
DEFAULT_MODEL = "grok-4"
DEFAULT_TOPIC = "Israel"
DEFAULT_ARTICLE_LENGTH = 700
DEFAULT_UPDATE_INTERVAL_HOURS = 1
DEFAULT_X_HANDLES = "Osint613,no_itsmyturn"
DEFAULT_X_SECTION_LENGTH = 800

# Article length bounds
ARTICLE_LENGTH_MIN = 550
ARTICLE_LENGTH_MAX = 2000
ARTICLE_LENGTH_STEP = 50

# Update interval bounds (hours)
UPDATE_INTERVAL_MIN = 1
UPDATE_INTERVAL_MAX = 24

# xAI Grok API
GROK_API_URL = "https://api.x.ai/v1/responses"
GROK_VALIDATION_PROMPT = "Reply with one word: OK"
# Live X search (server-side tools) only works on grok-4+ family
GROK_LIVE_SEARCH_MODEL = "grok-4"

# Coordinator data keys
DATA_ARTICLE = "article"
DATA_SOURCES = "sources"
DATA_X_INTEL = "x_intel"              # raw intel-feed section text
DATA_LAST_UPDATED = "last_updated"
DATA_NEXT_FETCH = "next_fetch"
DATA_STATUS = "status"
DATA_LAST_ERROR = "last_error"
DATA_TOPIC = "topic"

# Status values
STATUS_READY = "ready"
STATUS_PROCESSING = "processing"
STATUS_ERROR = "error"
STATUS_IDLE = "idle"

# Platforms
PLATFORMS = ["sensor"]

CONF_DAILY = "daily_brief"
CONF_FORGET = "forget_grok_key"


def uses_brief(data):
    """Never request Grok without a key. Keep legacy entries opt-in to the switch."""
    return bool(data.get(CONF_DAILY)) or not data.get(CONF_GROK_API_KEY)
