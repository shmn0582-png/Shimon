from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = "shimon-verify"

    anthropic_api_key: str = ""

    timezone: str = "Asia/Jerusalem"
    host: str = "0.0.0.0"
    port: int = 8000
    db_path: str = "shimon.db"

    owner_phone: str = ""


settings = Settings()
