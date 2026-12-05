import json
import pytest
import requests
from datetime import datetime
from zoneinfo import ZoneInfo

from src.client import LLMClient
from src.config import AppConfig, load_config
from src.exceptions import (
    CommunicationError,
    ConfigurationError,
    EmptyInputError,
    InvalidCredentialError,
    InvalidResponseError,
    LLMTimeoutError,
    MissingCredentialError,
    ModelUnavailableError,
)
from src.request_builder import build_generate_request, sanitize_text_for_log
from src.response_parser import parse_event_response

MOCK_URL = "https://mock-llm.local:9001"
MOCK_MODEL = "mock-model:latest"
MOCK_KEY = "test-secret-token"


@pytest.fixture
def valid_env(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_URL", MOCK_URL)
    monkeypatch.setenv("LLM_MODEL", MOCK_MODEL)
    monkeypatch.setenv("LLM_API_KEY", MOCK_KEY)
    monkeypatch.setenv("LLM_TIMEOUT", "45")
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path))
    monkeypatch.setenv("LLM_VERIFY_SSL", "false")


@pytest.fixture
def app_config(valid_env) -> AppConfig:
    return load_config()


# --- Testes de Carregamento de Configuração ---

def test_load_config_missing_url(valid_env, monkeypatch):
    monkeypatch.delenv("LLM_URL", raising=False)
    with pytest.raises(ConfigurationError, match="LLM_URL"):
        load_config()


def test_load_config_invalid_url_scheme(valid_env, monkeypatch):
    monkeypatch.setenv("LLM_URL", "ftp://servidor-invalido")
    with pytest.raises(ConfigurationError, match="http ou https"):
        load_config()


def test_load_config_missing_credential(valid_env, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    with pytest.raises(MissingCredentialError, match="Credencial ausente"):
        load_config()


def test_load_config_invalid_timeout(valid_env, monkeypatch):
    monkeypatch.setenv("LLM_TIMEOUT", "abc")
    with pytest.raises(ConfigurationError, match="LLM_TIMEOUT"):
        load_config()


# --- Testes de Preparação da Solicitação ---

def test_request_builder_blocks_empty_input(app_config):
    with pytest.raises(EmptyInputError, match="não pode estar vazio"):
        build_generate_request("    \n\t  ", app_config)


def test_sanitize_text_truncates_sensitive_content():
    text = "Reunião confidencial com CPF 123.456.789-00 e dados bancários."
    preview = sanitize_text_for_log(text, max_chars=25)
    assert "123.456.789-00" not in preview
    assert preview.endswith("...")


# --- Testes de Chamada ao Modelo (HTTP Mock) ---

def test_client_invoke_success_with_bearer_and_ssl_bypass(requests_mock, app_config):
    expected_body = {"response": json.dumps({"titulo": "Daily", "prioridade": "baixa"})}
    requests_mock.post(f"{MOCK_URL}/api/generate", json=expected_body, status_code=200)

    spec = build_generate_request("Daily amanhã às 9h no Meet", app_config)
    body = LLMClient(app_config).invoke(spec)

    assert body == expected_body
    assert requests_mock.last_request.verify is False
    assert requests_mock.last_request.headers["Authorization"] == f"Bearer {MOCK_KEY}"


def test_client_invoke_invalid_credential_401(requests_mock, app_config):
    requests_mock.post(f"{MOCK_URL}/api/generate", status_code=401)
    spec = build_generate_request("Reunião amanhã às 10h", app_config)

    with pytest.raises(InvalidCredentialError, match="Credencial inválida"):
        LLMClient(app_config).invoke(spec)


def test_client_invoke_model_unavailable_404(requests_mock, app_config):
    requests_mock.post(f"{MOCK_URL}/api/generate", status_code=404)
    spec = build_generate_request("Reunião amanhã às 10h", app_config)

    with pytest.raises(ModelUnavailableError, match="não está disponível"):
        LLMClient(app_config).invoke(spec)


def test_client_invoke_service_unavailable_503(requests_mock, app_config):
    requests_mock.post(f"{MOCK_URL}/api/generate", status_code=503)
    spec = build_generate_request("Reunião amanhã às 10h", app_config)

    with pytest.raises(ModelUnavailableError, match="temporariamente indisponível"):
        LLMClient(app_config).invoke(spec)


def test_client_invoke_connection_error(requests_mock, app_config):
    requests_mock.post(f"{MOCK_URL}/api/generate", exc=requests.exceptions.ConnectionError)
    spec = build_generate_request("Reunião amanhã às 10h", app_config)

    with pytest.raises(CommunicationError, match="Falha de comunicação"):
        LLMClient(app_config).invoke(spec)


def test_client_invoke_timeout(requests_mock, app_config):
    requests_mock.post(f"{MOCK_URL}/api/generate", exc=requests.exceptions.Timeout)
    spec = build_generate_request("Reunião amanhã às 10h", app_config)

    with pytest.raises(LLMTimeoutError, match="demorou muito"):
        LLMClient(app_config).invoke(spec)


# Testes de tratamento de resposta 

def test_parse_event_response_normalizes_multiple_events():
    raw_body = {
        "response": json.dumps({
            "eventos": [
                {
                    "titulo": "Revisão da Sprint",
                    "data": "Quinta-feira",
                    "hora": "15:00",
                    "descricao": "Demonstração da release.",
                    "prioridade": "media",
                },
                {
                    "titulo": "Deploy em Produção",
                    "data": "Sexta-feira",
                    "hora": "18:00",
                    "local": "Google Meet",
                    "descricao": "Publicação do container.",
                    "prioridade": "alta",
                },
            ]
        })
    }

    parsed = parse_event_response(raw_body)

    assert len(parsed) == 2
    assert parsed[0]["local"] == ""
    assert parsed[0]["prioridade"] == "média"
    assert parsed[1]["titulo"] == "Deploy em Produção"
    assert parsed[1]["prioridade"] == "alta"


def test_parse_event_response_single_object_fallback():
    raw_body = {
        "response": json.dumps({
            "titulo": "Daily",
            "data": "Amanhã",
            "hora": "09:00",
            "prioridade": "baixa",
        })
    }

    parsed = parse_event_response(raw_body)
    assert len(parsed) == 1
    assert parsed[0]["titulo"] == "Daily"


def test_parse_event_response_empty_string():
    with pytest.raises(InvalidResponseError, match="resposta vazia"):
        parse_event_response({"response": "   "})


def test_parse_event_response_invalid_json():
    with pytest.raises(InvalidResponseError, match="JSON inválido"):
        parse_event_response({"response": "Texto solto sem JSON"})


def test_parse_event_response_unexpected_structure():
    with pytest.raises(InvalidResponseError, match="não contém informações válidas"):
        parse_event_response({"response": '["lista", "nao", "suportada"]'})

def test_build_generate_request_prepares_payload_locally(app_config):
    spec = build_generate_request("  Reunião de alinhamento sexta às 10h  ", app_config)

    assert spec.url == f"{MOCK_URL}/api/generate"
    assert spec.headers["Authorization"] == f"Bearer {MOCK_KEY}"
    assert spec.payload["model"] == MOCK_MODEL
    assert spec.payload["stream"] is False
    assert spec.payload["format"] == "json"
    assert "Reunião de alinhamento sexta às 10h" in spec.payload["prompt"]
    assert spec.timeout == 45
    assert spec.verify_ssl is False

def test_parse_event_response_standardizes_formats_and_calculates_end_time():
    raw_body = {
        "response": json.dumps({
            "eventos": [
                {
                    "titulo": "Revisão do Projeto",
                    "data_inicio": "05/12/2026",
                    "hora_inicio": "14h30",
                    "local": "Lab 3",
                    "descricao": "Revisão final.",
                    "prioridade": "alta",
                },
                {
                    "titulo": "Deploy Noturno",
                    "data_inicio": "2026-12-05",
                    "hora_inicio": "23:30",
                    "local": "Meet",
                    "descricao": "Janela de manutenção.",
                    "prioridade": "alta",
                },
                {
                    "titulo": "Entrega do Relatório",
                    "data_inicio": "2026-12-07",
                    "hora_inicio": "",
                    "descricao": "Prazo final.",
                    "prioridade": "media",
                },
            ]
        })
    }

    events = parse_event_response(raw_body, default_duration_minutes=60)

    assert events[0]["data_inicio"] == "2026-12-05"
    assert events[0]["hora_inicio"] == "14:30"
    assert events[0]["hora_fim"] == "15:30"
    assert events[0]["dia_inteiro"] is False

    # Valida virada automática da meia-noite
    assert events[1]["data_fim"] == "2026-12-06"
    assert events[1]["hora_fim"] == "00:30"

    # Valida evento de dia inteiro quando não há horário
    assert events[2]["dia_inteiro"] is True
    assert events[2]["data_fim"] == "2026-12-07"
    assert events[2]["hora_inicio"] == ""