from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Database
    database_url: str = "postgresql://postgres:postgres@localhost:5432/frontdesk"

    # Twilio
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_phone_number: str = ""

    # Voice provider
    voice_provider: str = "retell"
    retell_api_key: str = ""
    retell_agent_id: str = ""
    vapi_api_key: str = ""
    vapi_assistant_id: str = ""

    # LLM
    llm_provider: str = "anthropic"
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    llm_model: str = "claude-sonnet-4-6"

    # Calendar
    calendar_provider: str = "google"  # google | mock (mock needs no Google account, zero cost)
    google_calendar_credentials_json: str = "./secrets/google_service_account.json"
    google_calendar_id: str = "primary"

    # Escalation
    escalation_phone_number: str = ""
    escalation_sms_enabled: bool = True

    # App
    app_env: str = "development"
    secret_key: str = "dev-secret"
    allowed_origins: str = "http://localhost:3000"


settings = Settings()
