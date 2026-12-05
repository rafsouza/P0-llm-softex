import logging
import os
from dataclasses import dataclass
from urllib.parse import urlparse
from dotenv import load_dotenv

from src.exceptions import ConfigurationError, MissingCredentialError
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

load_dotenv()

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AppConfig:
    llm_url: str
    llm_model: str
    llm_api_key: str
    llm_timeout: int
    output_dir: str
    verify_ssl: bool
    timezone: str = "America/Sao_Paulo"
    default_event_duration_minutes: int = 60


def configure_logging() -> None:
    """Configura logs em arquivo e console garantindo que a pasta logs/ exista."""
    os.makedirs("logs", exist_ok=True)
    root_logger = logging.getLogger()
    if not root_logger.handlers:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            handlers=[
                logging.FileHandler("logs/client.log", encoding="utf-8"),
                logging.StreamHandler(),
            ],
        )


def load_config() -> AppConfig:
    """Carregamento e validação das variáveis de ambiente."""
    raw_url = (os.getenv("LLM_URL") or "").strip()
    if not raw_url:
        raise ConfigurationError(
            "Configuração de acesso ausente: defina a variável de ambiente 'LLM_URL'."
        )

    parsed_url = urlparse(raw_url)
    if parsed_url.scheme not in ("http", "https") or not parsed_url.netloc:
        raise ConfigurationError(
            "Configuração de acesso inválida: 'LLM_URL' deve ser uma URL http ou https válida."
        )

    llm_model = (os.getenv("LLM_MODEL") or "").strip()
    if not llm_model:
        raise ConfigurationError(
            "Configuração de acesso ausente: defina a variável de ambiente 'LLM_MODEL'."
        )

    llm_api_key = (os.getenv("LLM_API_KEY") or "").strip()
    if not llm_api_key:
        raise MissingCredentialError(
            "Credencial ausente: defina a variável de ambiente 'LLM_API_KEY'."
        )

    raw_timeout = (os.getenv("LLM_TIMEOUT") or "45").strip()
    try:
        llm_timeout = int(raw_timeout)
        if llm_timeout <= 0:
            raise ValueError
    except ValueError:
        raise ConfigurationError(
            "Configuração inválida: 'LLM_TIMEOUT' deve ser um número inteiro maior que zero."
        )

    output_dir = (os.getenv("OUTPUT_DIR") or "data").strip()
    if not output_dir:
        raise ConfigurationError(
            "Configuração inválida: 'OUTPUT_DIR' não pode estar vazio."
        )

    verify_ssl = (os.getenv("LLM_VERIFY_SSL") or "false").strip().lower() == "true"

    timezone = (os.getenv("APP_TIMEZONE") or "America/Sao_Paulo").strip()
    try:
        ZoneInfo(timezone)
    except ZoneInfoNotFoundError:
        raise ConfigurationError(
            f"Configuração inválida: fuso horário '{timezone}' não reconhecido em 'APP_TIMEZONE'."
        )

    raw_duration = (os.getenv("DEFAULT_EVENT_DURATION_MINUTES") or "60").strip()
    try:
        default_duration = int(raw_duration)
        if default_duration <= 0:
            raise ValueError
    except ValueError:
        raise ConfigurationError(
            "Configuração inválida: 'DEFAULT_EVENT_DURATION_MINUTES' deve ser inteiro maior que zero."
        )

    config = AppConfig(
        llm_url=raw_url.rstrip("/"),
        llm_model=llm_model,
        llm_api_key=llm_api_key,
        llm_timeout=llm_timeout,
        output_dir=output_dir,
        verify_ssl=verify_ssl,
        timezone=timezone,
        default_event_duration_minutes=default_duration,
    )

    logger.info(
        "Configuração carregada | modelo=%s | timeout=%ss | output_dir=%s | verify_ssl=%s",
        config.llm_model,
        config.llm_timeout,
        config.output_dir,
        config.verify_ssl,
    )
    return config