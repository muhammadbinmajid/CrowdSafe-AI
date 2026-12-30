import os


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-in-production")
    DATABASE_PATH = os.environ.get("DATABASE_PATH", "crowdsafe.db")

    MAX_WIDTH = _env_int("MAX_WIDTH", 80)
    MAX_HEIGHT = _env_int("MAX_HEIGHT", 60)
    MIN_WIDTH = 5
    MIN_HEIGHT = 5
    MAX_AGENTS = _env_int("MAX_AGENTS", 300)
    MIN_AGENTS = 20
    MAX_TICKS = _env_int("MAX_TICKS", 600)

    SECONDS_PER_TICK = 0.7
    CELL_CAPACITY = 3
    MIN_CELL_CAPACITY = 1
    MAX_CELL_CAPACITY = 5
    EXIT_THROUGHPUT_PER_CELL = 1

    DEFAULT_AGENTS = 150
    DEFAULT_SPEED = 1.0
    MIN_SPEED = 0.5
    MAX_SPEED = 1.0
    DEFAULT_SEED = 42

    SEED_EXAMPLES = os.environ.get("SEED_EXAMPLES", "1") != "0"

    MAX_CONTENT_LENGTH = 1 * 1024 * 1024


class TestConfig(Config):
    TESTING = True
    SEED_EXAMPLES = False
