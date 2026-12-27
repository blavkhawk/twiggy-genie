from decimal import Decimal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_JWT_SECRETS = frozenset(
    {
        "",
        "development-secret-change-before-deployment",
        "changeme",
        "secret",
        "your-secret-key",
    }
)
ALLOWED_JWT_ALGORITHMS = frozenset({"HS256", "HS384", "HS512"})
MIN_PRODUCTION_JWT_SECRET_LENGTH = 32


class Settings(BaseSettings):
    APP_NAME: str = "Twiggy Genie API"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    DATABASE_URL: str = ""
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT_SECONDS: int = 30
    DB_POOL_RECYCLE_SECONDS: int = 1800

    # Explicit CORS allowlist (never wildcard in production).
    CORS_ALLOWED_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    # Controlled evaluation token endpoint governance.
    EVAL_TOKEN_ENABLED: bool = True
    EVAL_TOKEN_API_KEY: str = ""

    # Single-process in-memory sliding-window rate limits (per minute per client IP).
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_TRUST_PROXY_HEADERS: bool = False
    RATE_LIMIT_REGISTER_PER_MINUTE: int = 5
    RATE_LIMIT_AUTH_PER_MINUTE: int = 10
    RATE_LIMIT_CHAT_PER_MINUTE: int = 15
    RATE_LIMIT_EVAL_TOKEN_PER_MINUTE: int = 20
    RATE_LIMIT_ORDER_MUTATION_PER_MINUTE: int = 20

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-helium"
    GEMINI_MAX_OUTPUT_TOKENS: int = 1024
    GEMINI_TEMPERATURE: float = 0.2
    GEMINI_TIMEOUT: float = 60.0

    # Agent orchestration limits (Stage 6.1).
    AGENT_MAX_TOOL_CALLS_PER_TURN: int = 8
    AGENT_MAX_EXECUTION_SECONDS: float = 90.0
    AGENT_MAX_MESSAGE_LENGTH: int = 2000
    AGENT_MAX_HISTORY_MESSAGES: int = 30
    AGENT_MAX_CONVERSATIONS_PER_USER: int = 50
    AGENT_MCP_URL: str = ""

    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # Configurable delivery ETA estimation parameters.
    DEFAULT_DELIVERY_SPEED_KMPH: float = 25.0
    DEFAULT_TRAVEL_TIME_FALLBACK_MINS: int = 18
    DEFAULT_PREP_TIME_FALLBACK_MINS: int = 20
    DEFAULT_DELIVERY_BUFFER_MINS: int = 5

    # Order confirmation security parameters.
    ORDER_CONFIRMATION_TTL_MINUTES: int = 10
    HIGH_VALUE_ORDER_THRESHOLD_INR: Decimal = Decimal("2000.00")

    # Deterministic order-status simulator thresholds (cumulative seconds from placement).
    ORDER_SIM_ACCEPTED_AFTER_SECONDS: int = 30
    ORDER_SIM_PREPARING_AFTER_SECONDS: int = 120
    ORDER_SIM_OUT_FOR_DELIVERY_AFTER_SECONDS: int = 300
    ORDER_SIM_DELIVERED_AFTER_SECONDS: int = 600

    # MCP Streamable HTTP server settings.
    MCP_SERVER_NAME: str = "twiggy-genie-mcp"
    MCP_SERVER_PATH: str = "/mcp"
    MCP_ISSUER_URL: str = "http://127.0.0.1:8000"
    MCP_RESOURCE_SERVER_URL: str = "http://127.0.0.1:8000/mcp"
    MCP_ALLOWED_HOSTS: list[str] = ["127.0.0.1:*", "localhost:*", "[::1]:*"]
    MCP_ALLOWED_ORIGINS: list[str] = [
        "http://127.0.0.1:*",
        "http://localhost:*",
        "http://[::1]:*",
    ]
    MCP_SESSION_IDLE_TIMEOUT_SECONDS: float = 1800.0
    MCP_MAX_SESSIONS: int = 10000

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def is_production(self) -> bool:
        return (
            self.ENVIRONMENT.strip().lower() in {"production", "prod"}
            or not self.DEBUG
        )

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        algo = self.JWT_ALGORITHM.strip().upper()
        if algo not in ALLOWED_JWT_ALGORITHMS:
            raise ValueError(
                f"Unsupported JWT_ALGORITHM '{self.JWT_ALGORITHM}'. "
                f"Allowed: {', '.join(sorted(ALLOWED_JWT_ALGORITHMS))}"
            )
        self.JWT_ALGORITHM = algo

        if self.ACCESS_TOKEN_EXPIRE_MINUTES <= 0:
            raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES must be a positive integer")

        if self.GEMINI_MAX_OUTPUT_TOKENS <= 0:
            raise ValueError("GEMINI_MAX_OUTPUT_TOKENS must be a positive integer")
        if not (0.0 <= self.GEMINI_TEMPERATURE <= 2.0):
            raise ValueError("GEMINI_TEMPERATURE must be between 0.0 and 2.0")
        if self.GEMINI_TIMEOUT <= 0:
            raise ValueError("GEMINI_TIMEOUT must be positive")
        if self.AGENT_MAX_TOOL_CALLS_PER_TURN <= 0:
            raise ValueError("AGENT_MAX_TOOL_CALLS_PER_TURN must be positive")
        if self.AGENT_MAX_EXECUTION_SECONDS <= 0:
            raise ValueError("AGENT_MAX_EXECUTION_SECONDS must be positive")
        if self.AGENT_MAX_MESSAGE_LENGTH <= 0:
            raise ValueError("AGENT_MAX_MESSAGE_LENGTH must be positive")
        if self.AGENT_MAX_HISTORY_MESSAGES <= 0:
            raise ValueError("AGENT_MAX_HISTORY_MESSAGES must be positive")
        if self.AGENT_MAX_CONVERSATIONS_PER_USER <= 0:
            raise ValueError("AGENT_MAX_CONVERSATIONS_PER_USER must be positive")

        sim_thresholds = (
            self.ORDER_SIM_ACCEPTED_AFTER_SECONDS,
            self.ORDER_SIM_PREPARING_AFTER_SECONDS,
            self.ORDER_SIM_OUT_FOR_DELIVERY_AFTER_SECONDS,
            self.ORDER_SIM_DELIVERED_AFTER_SECONDS,
        )
        if any(t < 0 for t in sim_thresholds) or list(sim_thresholds) != sorted(sim_thresholds):
            raise ValueError(
                "Order simulator thresholds must be non-negative and non-decreasing"
            )

        secret = self.JWT_SECRET_KEY.strip()
        if self.DB_POOL_SIZE <= 0 or self.DB_MAX_OVERFLOW < 0:
            raise ValueError("DB pool size must be positive and max overflow non-negative")
        if self.DB_POOL_TIMEOUT_SECONDS <= 0 or self.DB_POOL_RECYCLE_SECONDS < 0:
            raise ValueError("DB pool timeout must be positive and recycle non-negative")

        for limit_name in (
            "RATE_LIMIT_REGISTER_PER_MINUTE",
            "RATE_LIMIT_AUTH_PER_MINUTE",
            "RATE_LIMIT_CHAT_PER_MINUTE",
            "RATE_LIMIT_EVAL_TOKEN_PER_MINUTE",
            "RATE_LIMIT_ORDER_MUTATION_PER_MINUTE",
        ):
            if getattr(self, limit_name) <= 0:
                raise ValueError(f"{limit_name} must be a positive integer")

        self.CORS_ALLOWED_ORIGINS = [
            origin.strip().rstrip("/")
            for origin in self.CORS_ALLOWED_ORIGINS
            if origin and origin.strip()
        ]

        if self.is_production:
            if not secret or secret.lower() in INSECURE_JWT_SECRETS:
                raise ValueError(
                    "JWT_SECRET_KEY must be set to a strong non-default secret in production"
                )
            if len(secret) < MIN_PRODUCTION_JWT_SECRET_LENGTH:
                raise ValueError(
                    "JWT_SECRET_KEY must be at least "
                    f"{MIN_PRODUCTION_JWT_SECRET_LENGTH} characters in production"
                )
            if not self.DATABASE_URL.strip():
                raise ValueError("DATABASE_URL must be configured in production")
            if not self.CORS_ALLOWED_ORIGINS or "*" in self.CORS_ALLOWED_ORIGINS:
                raise ValueError(
                    "CORS_ALLOWED_ORIGINS must specify explicit non-wildcard origins in production"
                )
            if any(h.strip() == "*" for h in self.MCP_ALLOWED_HOSTS):
                raise ValueError("MCP_ALLOWED_HOSTS must not contain bare '*' in production")
            if any(o.strip() == "*" for o in self.MCP_ALLOWED_ORIGINS):
                raise ValueError("MCP_ALLOWED_ORIGINS must not contain bare '*' in production")
            if self.EVAL_TOKEN_ENABLED and len(self.EVAL_TOKEN_API_KEY.strip()) < 24:
                raise ValueError(
                    "When EVAL_TOKEN_ENABLED=true in production, EVAL_TOKEN_API_KEY must be set "
                    "to a strong secret (>= 24 characters), or disable EVAL_TOKEN_ENABLED"
                )
        return self


settings = Settings()
