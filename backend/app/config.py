from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "sqlite:///./oralcare-dev.db"
    jwt_secret: str = "development-only-change-me"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    environment: str = "development"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    def validate_security(self):
        if self.environment.lower() == "production" and self.jwt_secret == "development-only-change-me": raise RuntimeError("JWT_SECRET must be configured in production")
@lru_cache
def get_settings():
    settings = Settings(); settings.validate_security(); return settings
