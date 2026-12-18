import base64
import os
import secrets


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PRIVATE_UPLOAD_DIR = os.path.join(BASE_DIR, "private_uploads")
PUBLIC_MEDIA_DIR = os.path.join(BASE_DIR, "static", "media", "listings")
LEGACY_UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")


def _load_or_generate_dev_enc_key() -> bytes:
    """Load encryption key from env or local keyfile outside DB/source."""
    env_key = os.environ.get("SETTLEIN_ENC_KEY", "").strip()
    if env_key:
        raw = base64.urlsafe_b64decode(env_key.encode("utf-8"))
        if len(raw) != 32:
            raise ValueError("SETTLEIN_ENC_KEY must decode to 32 bytes (AES-256).")
        return raw

    key_file = os.environ.get(
        "SETTLEIN_ENC_KEY_FILE",
        os.path.join(os.path.dirname(BASE_DIR), ".settlein_dev_key"),
    )
    if os.path.exists(key_file):
        with open(key_file, "rb") as f:
            raw = base64.urlsafe_b64decode(f.read().strip())
            if len(raw) == 32:
                return raw

    raw = secrets.token_bytes(32)
    try:
        with open(key_file, "wb") as f:
            f.write(base64.urlsafe_b64encode(raw))
    except OSError:
        pass
    return raw


class BaseConfig:
    SECRET_KEY = os.environ.get("SETTLEIN_SECRET", "settlein-dev-secret-2026-key")
    DB_PATH = os.path.join(BASE_DIR, "settlein.db")
    PRIVATE_UPLOAD_DIR = PRIVATE_UPLOAD_DIR
    PUBLIC_MEDIA_DIR = PUBLIC_MEDIA_DIR
    LEGACY_UPLOAD_DIR = LEGACY_UPLOAD_DIR
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    MAX_FILE_BYTES = 5 * 1024 * 1024
    MIN_FILE_BYTES = 200
    ALLOWED_EXTS = {".jpg", ".jpeg", ".png", ".pdf"}
    NOMINATIM_BASE_URL = os.environ.get(
        "NOMINATIM_BASE_URL", "https://nominatim.openstreetmap.org"
    )
    NOMINATIM_USER_AGENT = os.environ.get(
        "NOMINATIM_USER_AGENT", "SettleIn-Pune-App/2.0 (contact@settlein.local)"
    )
    OSRM_BASE_URL = os.environ.get("OSRM_BASE_URL", "https://router.project-osrm.org")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    TESTING = False


class DevelopmentConfig(BaseConfig):
    DEBUG = True


class TestingConfig(BaseConfig):
    TESTING = True
    WTF_CSRF_ENABLED = False


class ProductionConfig(BaseConfig):
    DEBUG = False
    SESSION_COOKIE_SECURE = True


def get_config(env_name: str | None = None):
    env = (env_name or os.environ.get("SETTLEIN_ENV", "development")).lower()
    if env == "testing":
        return TestingConfig
    if env == "production":
        return ProductionConfig
    return DevelopmentConfig
