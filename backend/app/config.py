from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET = "development-only-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "sqlite:///./oralcare-dev.db"
    # Production reads secrets from Docker secrets files (D5 2.5); the plain values are for development only.
    database_url_file: str | None = None
    jwt_secret: str = DEFAULT_JWT_SECRET
    jwt_secret_file: str | None = None
    jwt_algorithm: str = "HS256"
    environment: str = "development"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    # Sessions (D5 2.2, SR-09)
    access_token_minutes: int = 15
    refresh_idle_minutes: int = 30
    session_absolute_hours: int = 10
    cookie_secure: bool = True
    # Authentication (D5 2.1, SR-02, SR-07, SR-08)
    bcrypt_rounds: int = 12
    lockout_threshold: int = 5
    lockout_minutes: int = 15
    login_ip_limit_per_minute: int = 20
    temporary_password_hours: int = 24
    # Snooping detection (SR-12)
    snooping_threshold_per_hour: int = 40
    # Documents (D5 2.4, FR-09, SR-10)
    upload_dir: str = "./uploads"
    max_upload_bytes: int = 10 * 1024 * 1024
    clamav_host: str | None = None
    clamav_port: int = 3310
    require_malware_scan: bool = False

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def refresh_cookie_name(self) -> str:
        # The __Host- prefix is only valid on Secure cookies (ASVS V3.3.3).
        return "__Host-oc_refresh" if self.cookie_secure else "oc_refresh"

    def load_secret_files(self):
        if self.jwt_secret_file: self.jwt_secret = Path(self.jwt_secret_file).read_text(encoding="utf8").strip()
        if self.database_url_file: self.database_url = Path(self.database_url_file).read_text(encoding="utf8").strip()

    def validate_security(self):
        if not self.is_production: return
        if self.jwt_secret == DEFAULT_JWT_SECRET or len(self.jwt_secret.encode()) < 32:
            raise RuntimeError("JWT_SECRET must be configured with at least 32 random bytes in production")
        if not self.cookie_secure: raise RuntimeError("COOKIE_SECURE must be true in production")
        if not (self.require_malware_scan and self.clamav_host):
            raise RuntimeError("Uploads must be scanned by ClamAV in production (REQUIRE_MALWARE_SCAN and CLAMAV_HOST)")


@lru_cache
def get_settings():
    settings = Settings(); settings.load_secret_files(); settings.validate_security(); return settings
