from typing import Literal
from pydantic_settings import BaseSettings

class BaseServiceSettings(BaseSettings):
    service_name: str
    environment: Literal["local", "dev", "staging", "production"]
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    model_config = {"env_file": ".env", "extra": "ignore"}
