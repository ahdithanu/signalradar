from pathlib import Path
from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict

_backend_dir = Path(__file__).resolve().parent.parent

# The only environments allowed to run with authentication disabled.
_AUTH_OPTIONAL_ENVS = {"development", "test"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_backend_dir / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    database_url: str = "postgresql://signal_user:signal_pass@localhost:5432/signal_radar"
    app_env: str = "development"
    app_debug: bool = True
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    cors_origins: str = "http://localhost:3000,http://localhost:5173,http://localhost:8080"
    crunchbase_api_key: str = ""

    # Supabase Auth
    supabase_jwt_secret: str = ""
    supabase_url: str = ""
    # Expected `iss` claim. Empty means "<SUPABASE_URL>/auth/v1", which is what
    # Supabase issues; set it only for projects on a custom auth domain.
    supabase_jwt_issuer: str = ""
    # Fail closed: authentication is on unless explicitly disabled, and it may
    # only be disabled when APP_ENV is development or test (see config_errors).
    auth_enabled: bool = True

    # Logging: "json" (one JSON object per line) or "text" for local reading
    log_format: Literal["json", "text"] = "json"
    log_level: str = "INFO"

    # Request limits (see docs/adr/0004-request-limits.md)
    rate_limit_per_minute: int = 240  # per user, per API process; 0 disables
    max_request_body_bytes: int = 1_048_576  # 1 MiB
    # Caps on what one user can store, so a single sign-up cannot fill the
    # database (rate limits alone slow that down but do not stop it).
    max_workspaces_per_user: int = 20  # workspaces a user has created
    max_notes_per_account: int = 200

    # FMP (Financial Modeling Prep) API
    fmp_api_key: str = ""  # Required for real funding feed ingestion
    fmp_base_url: str = "https://financialmodelingprep.com/api/v3"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",")]

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    def config_errors(self) -> list[str]:
        """Every fatal configuration error for this environment.

        Called at API startup; a non-empty list means the API must not start.
        """
        if self.is_production:
            return self.validate_production_config()
        errors: list[str] = []
        if not self.auth_enabled and self.app_env.lower() not in _AUTH_OPTIONAL_ENVS:
            errors.append(
                f"AUTH_ENABLED=false is only allowed when APP_ENV is development "
                f"or test (APP_ENV is {self.app_env!r}). Any other environment "
                f"would serve every request as the built-in dev user."
            )
        return errors

    def validate_production_config(self) -> list[str]:
        """Return a list of fatal configuration errors for production.

        Called at startup. If non-empty, the app must refuse to start.
        """
        errors: list[str] = []
        if not self.auth_enabled:
            errors.append(
                "AUTH_ENABLED must be true in production. "
                "Running without authentication is not allowed."
            )
        if not self.supabase_url or self.supabase_url == "https://your-project.supabase.co":
            errors.append(
                "SUPABASE_URL is missing or still set to the placeholder value. "
                "It is required to fetch the JWKS for asymmetric token verification."
            )
        # SUPABASE_JWT_SECRET is only needed for legacy HS256-signing projects.
        # Asymmetric-mode projects (ES256/RS256) verify via JWKS and don't use it.
        return errors


settings = Settings()
