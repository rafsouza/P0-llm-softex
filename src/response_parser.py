import json
import logging
import re
from datetime import datetime, timedelta

from src.exceptions import InvalidResponseError, ModelUnavailableError

logger = logging.getLogger(__name__)

EXPECTED_FIELDS = (
    "titulo",
    "data_inicio",
    "hora_inicio",
    "data_fim",
    "hora_fim",
    "dia_inteiro",
    "local",
    "descricao",
    "prioridade",
)
CORE_CONTENT_FIELDS = ("titulo", "data_inicio", "local", "descricao")
PRIORITY_MAP = {
    "alta": "alta",
    "média": "média",
    "media": "média",
    "baixa": "baixa",
}
DATE_INPUT_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y")
TIME_PATTERN = re.compile(r"^(\d{1,2})(?::(\d{2})(?::\d{2})?|[hH](\d{2})?)$")


def _normalize_date(value: object) -> str:
    """Padroniza datas válidas para o formato ISO YYYY-MM-DD."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    for fmt in DATE_INPUT_FORMATS:
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return ""


def _normalize_time(value: object) -> str:
    """Padroniza horários (ex: '14:30', '14h30', '9h') para HH:MM em formato 24h."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    match = TIME_PATTERN.match(raw)
    if not match:
        return ""

    hour = int(match.group(1))
    minute_str = match.group(2) if match.group(2) is not None else match.group(3)
    minute = int(minute_str) if minute_str is not None else 0

    if 0 <= hour <= 23 and 0 <= minute <= 59:
        return f"{hour:02d}:{minute:02d}"
    return ""


def _parse_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"true", "1", "sim", "yes"}


def _normalize_single_event(
    raw_event: dict,
    default_duration_minutes: int = 60,
) -> dict | None:
    """Normalização de um único item do evento."""
    if not isinstance(raw_event, dict):
        return None

    titulo = str(raw_event.get("titulo", "") or "").strip()
    local = str(raw_event.get("local", "") or "").strip()
    descricao = str(raw_event.get("descricao", "") or "").strip()

    # Fallback para 'data' / 'hora' caso o modelo use chaves legadas
    data_inicio = _normalize_date(raw_event.get("data_inicio") or raw_event.get("data"))
    data_fim = _normalize_date(raw_event.get("data_fim"))
    hora_inicio = _normalize_time(raw_event.get("hora_inicio") or raw_event.get("hora"))
    hora_fim = _normalize_time(raw_event.get("hora_fim"))

    dia_inteiro = _parse_bool(raw_event.get("dia_inteiro")) or (bool(data_inicio) and not hora_inicio)

    if dia_inteiro:
        hora_inicio = ""
        hora_fim = ""
        if data_inicio and not data_fim:
            data_fim = data_inicio
    elif data_inicio and hora_inicio:
        start_dt = datetime.strptime(f"{data_inicio} {hora_inicio}", "%Y-%m-%d %H:%M")
        if not hora_fim:
            end_dt = start_dt + timedelta(minutes=default_duration_minutes)
            data_fim = data_fim or end_dt.strftime("%Y-%m-%d")
            hora_fim = end_dt.strftime("%H:%M")
        elif not data_fim:
            end_candidate = datetime.strptime(f"{data_inicio} {hora_fim}", "%Y-%m-%d %H:%M")
            if end_candidate <= start_dt:
                end_candidate += timedelta(days=1)
            data_fim = end_candidate.strftime("%Y-%m-%d")

    raw_priority = str(raw_event.get("prioridade", "") or "").strip().lower()
    prioridade = PRIORITY_MAP.get(raw_priority, "média")

    normalized = {
        "titulo": titulo,
        "data_inicio": data_inicio,
        "hora_inicio": hora_inicio,
        "data_fim": data_fim,
        "hora_fim": hora_fim,
        "dia_inteiro": dia_inteiro,
        "local": local,
        "descricao": descricao,
        "prioridade": prioridade,
    }

    if not any(normalized[field] for field in CORE_CONTENT_FIELDS):
        return None

    return normalized


def parse_event_response(
    raw_api_body: dict,
    default_duration_minutes: int = 60,
) -> list[dict]:
    """Normalização dos itens de eventos."""
    if not isinstance(raw_api_body, dict):
        logger.error("Tratamento falhou: corpo recebido não é um dicionário.")
        raise InvalidResponseError(
            "Resposta do servidor LLM em formato inesperado (objeto JSON esperado)."
        )

    error_message = raw_api_body.get("error")
    if error_message:
        logger.error("Servidor LLM reportou erro no corpo JSON.")
        if "not found" in str(error_message).lower():
            raise ModelUnavailableError("O modelo LLM escolhido não foi encontrado no servidor.")
        raise InvalidResponseError(f"Erro informado pelo servidor LLM: {error_message}")

    raw_model_output = raw_api_body.get("response")
    if not isinstance(raw_model_output, str) or not raw_model_output.strip():
        logger.error("Tratamento falhou: resposta do LLM veio vazia.")
        raise InvalidResponseError("O servidor LLM retornou uma resposta vazia.")

    try:
        parsed_payload = json.loads(raw_model_output)
    except json.JSONDecodeError:
        logger.error("Tratamento falhou: conteúdo do LLM não é JSON válido.")
        raise InvalidResponseError(
            "O servidor LLM retornou dados em formato inesperado (JSON inválido)."
        )

    if isinstance(parsed_payload, dict) and "eventos" in parsed_payload:
        raw_events = parsed_payload["eventos"]
        if not isinstance(raw_events, list):
            logger.error("Tratamento falhou: campo 'eventos' não é uma lista.")
            raise InvalidResponseError(
                "O servidor LLM não retornou uma lista válida no campo 'eventos'."
            )
    elif isinstance(parsed_payload, list):
        raw_events = parsed_payload
    elif isinstance(parsed_payload, dict):
        raw_events = [parsed_payload]
    else:
        logger.error("Tratamento falhou: estrutura JSON inesperada.")
        raise InvalidResponseError(
            "O servidor LLM não retornou um formato JSON estruturado para eventos."
        )

    normalized_events = [
        normalized
        for item in raw_events
        if (normalized := _normalize_single_event(item, default_duration_minutes)) is not None
    ]

    if not normalized_events:
        logger.warning("Tratamento falhou: nenhum evento válido encontrado na resposta.")
        raise InvalidResponseError(
            "A resposta do LLM não contém informações válidas de eventos."
        )

    logger.info(
        "Resposta do LLM tratada | eventos_extraidos=%d",
        len(normalized_events),
    )
    return normalized_events