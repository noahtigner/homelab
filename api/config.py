import os


def get_secret(name: str) -> str:
    existing = os.getenv(name)
    if existing:
        return existing

    secret_path = f"/run/secrets/{name}"
    if os.path.exists(secret_path):
        with open(secret_path) as f:
            secret = f.readline().strip("\n")

        if secret is not None and secret != "":
            return secret

    raise KeyError(name)


def get_env(name: str) -> str:
    env_var = os.getenv(name)
    if env_var is None:
        raise KeyError(name)

    return env_var


def get_optional_secret(name: str) -> str | None:
    try:
        return get_secret(name)
    except KeyError:
        return None


class Settings:
    SERVER_IP = get_env("SERVER_IP")
    PIHOLE_API_BASE = "https://pi.hole"
    PIHOLE_CA = "/run/tls/pihole.crt"
    PIHOLE_API_PASSWORD = get_secret("pihole_password")
    LEETCODE_USERNAME = get_env("LEETCODE_USERNAME")
    LEETCODE_SESSION = get_optional_secret("LEETCODE_SESSION") or get_optional_secret(
        "leetcode_session"
    )
    LEETCODE_CSRF_TOKEN = get_optional_secret(
        "LEETCODE_CSRF_TOKEN"
    ) or get_optional_secret("leetcode_csrf_token")
    ACTIVITY_TIMEZONE = os.getenv("GENERIC_TIMEZONE", "UTC")
    LEETCODE_ACTIVITY_DB = os.getenv(
        "LEETCODE_ACTIVITY_DB", "/app/data/leetcode.sqlite3"
    )
    GITHUB_USERNAME = get_env("GITHUB_USERNAME")
    GITHUB_TOKEN = get_optional_secret("GITHUB_TOKEN") or get_optional_secret(
        "github_token"
    )
    OGP_IO_API_KEY = get_secret("OGP_IO_API_KEY")
    GA4_PROPERTY_ID = get_env("GA4_PROPERTY_ID")
    GA4_CREDENTIALS = get_secret("ga4_credentials")
    NAS_API_USERNAME = get_secret("NAS_API_USERNAME")
    NAS_API_PASSWORD = get_secret("NAS_API_PASSWORD")
    NAS_CA = "/run/tls/synology.crt"
    NAS_API_BASE = f"https://synology:{get_env('NAS_PORT')}/webapi/entry.cgi"
    MONARCHMONEY_SESSION_ID = get_secret("monarchmoney_session_id")
    MONARCHMONEY_CSRF_TOKEN = get_secret("monarchmoney_csrf_token")
    PLEX_API_TOKEN = get_secret("plex_token")
    PLEX_API_BASE = f"http://{get_env("SERVER_IP")}:32400"
