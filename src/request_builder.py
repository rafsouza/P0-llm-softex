import logging
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from src.config import AppConfig
from src.exceptions import EmptyInputError

logger = logging.getLogger(__name__)

WEEKDAYS_PT = (
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
)
@dataclass(frozen=True)
class ModelRequestSpec:
    url: str
    headers: dict
    payload: dict
    timeout: int
    verify_ssl: bool
    sanitized_preview: str


def sanitize_text_for_log(text: str, max_chars: int = 30) -> str:
    """Evitar vazamento de dados nos logs."""
    cleaned = " ".join(text.split())
    return f"{cleaned[:max_chars]}..." if len(cleaned) > max_chars else cleaned


def build_event_prompt(
    text: str,
    reference_dt: datetime | None = None,
    timezone: str = "America/Sao_Paulo",
) -> str:
    """Prompt instrucional estruturado para extração de dados de agenda."""
    now = reference_dt or datetime.now(ZoneInfo(timezone))
    weekday_name = WEEKDAYS_PT[now.weekday()]
    reference_iso = now.strftime("%Y-%m-%d")
    reference_time = now.strftime("%H:%M")

    return (
        "Você é um assistente de agendamento. Analise o texto abaixo e identifique TODOS os eventos "
        "que podem ser adicionados a uma agenda virtual.\n\n"
        f"CONTEXTO TEMPORAL DE REFERÊNCIA:\n"
        f"- Data atual: {reference_iso} ({weekday_name})\n"
        f"- Hora atual: {reference_time} (fuso {timezone})\n\n"
        "REGRAS OBRIGATÓRIAS DE PADRONIZAÇÃO:\n"
        "1. Converta TODAS as datas relativas ('hoje', 'amanhã', 'sábado', 'próxima segunda', etc.) "
        "para a data exata no formato ISO YYYY-MM-DD com base na data atual acima.\n"
        "2. Converta TODOS os horários para o formato 24 horas HH:MM (ex: '14:30', '09:00').\n"
        "3. Se o texto não mencionar horário para um evento, defina 'dia_inteiro': true e deixe "
        "'hora_inicio' e 'hora_fim' como string vazia.\n"
        "4. Se o texto mencionar hora de início mas não de término, deixe 'hora_fim' vazio "
        "(o sistema calculará a duração padrão).\n"
        "5. Nunca retorne palavras como 'sábado' ou 'amanhã' nos campos de data.\n\n"
        'Retorne APENAS um objeto JSON válido com a chave "eventos" contendo uma lista de objetos '
        "com exatamente estas chaves:\n"
        "{\n"
        '  "eventos": [\n'
        "    {\n"
        '      "titulo": "Título curto e claro do evento",\n'
        '      "data_inicio": "YYYY-MM-DD",\n'
        '      "hora_inicio": "HH:MM ou vazio se dia inteiro",\n'
        '      "data_fim": "YYYY-MM-DD (igual a data_inicio se terminar no mesmo dia)",\n'
        '      "hora_fim": "HH:MM ou vazio",\n'
        '      "dia_inteiro": false,\n'
        '      "local": "Endereço, sala ou link da reunião (ou vazio)",\n'
        '      "descricao": "Resumo objetivo do contexto do evento",\n'
        '      "prioridade": "alta, média ou baixa"\n'
        "    }\n"
        "  ]\n"
        "}\n\n"
        f"Texto: {text}"
    )


def build_generate_request(
    text: str,
    config: AppConfig,
    reference_dt: datetime | None = None,
) -> ModelRequestSpec:
    """Validação a entrada e preparação da URL, cabeçalhos e payload JSON."""
    if not isinstance(text, str) or not text.strip():
        logger.warning("Preparação bloqueada: texto de entrada vazio.")
        raise EmptyInputError("O texto de entrada não pode estar vazio.")

    cleaned_text = text.strip()

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {config.llm_api_key}",
    }

    payload = {
        "model": config.llm_model,
        "prompt": build_event_prompt(
            cleaned_text,
            reference_dt=reference_dt,
            timezone=config.timezone,
        ),
        "stream": False,
        "format": "json",
    }

    logger.info(
        "Solicitação preparada | modelo=%s | input_chars=%d",
        config.llm_model,
        len(cleaned_text),
    )

    return ModelRequestSpec(
        url=f"{config.llm_url}/api/generate",
        headers=headers,
        payload=payload,
        timeout=config.llm_timeout,
        verify_ssl=config.verify_ssl,
        sanitized_preview=sanitize_text_for_log(cleaned_text),
    )