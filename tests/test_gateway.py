import json
import pytest
import requests
import logging
from fastapi.testclient import TestClient

from src.app import app

MOCK_URL = "https://mock-llm.local:9001"
MOCK_MODEL = "mock-model:latest"
MOCK_KEY = "test-secret-token"


@pytest.fixture
def configured_env(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_URL", MOCK_URL)
    monkeypatch.setenv("LLM_MODEL", MOCK_MODEL)
    monkeypatch.setenv("LLM_API_KEY", MOCK_KEY)
    monkeypatch.setenv("LLM_TIMEOUT", "45")
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path))
    return tmp_path


def test_post_events_rejects_empty_text(configured_env):
    client = TestClient(app)
    response = client.post("/events", json={"text": "    ", "output_format": "csv"})
    assert response.status_code == 422


def test_post_events_returns_only_event_data_by_default(requests_mock, configured_env):
    mock_event = {
        "titulo": "Deploy Release v3",
        "data_inicio": "2026-12-04",
        "hora_inicio": "14:00",
        "data_fim": "2026-12-04",
        "hora_fim": "15:00",
        "dia_inteiro": False,
        "local": "Sala 2",
        "descricao": "Subida da API modular.",
        "prioridade": "alta",
    }
    requests_mock.post(
        f"{MOCK_URL}/api/generate",
        json={"response": json.dumps({"eventos": [mock_event]})},
        status_code=200,
    )

    client = TestClient(app)
    response = client.post(
        "/events",
        json={"text": "Deploy da release v3 sexta às 14h na Sala 2."},
    )

    assert response.status_code == 200
    assert response.json() == [mock_event]
    assert response.headers["x-file-saved"].endswith(".csv")

    saved_files = list(configured_env.glob("evento_*.csv"))
    assert len(saved_files) == 1


def test_post_events_optional_download_returns_file(requests_mock, configured_env):
    mock_event = {
        "titulo": "Reunião Técnica",
        "data_inicio": "2026-12-07",
        "hora_inicio": "10:00",
        "data_fim": "2026-12-07",
        "hora_fim": "11:00",
        "dia_inteiro": False,
        "local": "Sala 1",
        "descricao": "Alinhamento de sprint.",
        "prioridade": "média",
    }
    requests_mock.post(
        f"{MOCK_URL}/api/generate",
        json={"response": json.dumps({"eventos": [mock_event]})},
        status_code=200,
    )

    client = TestClient(app)
    response = client.post(
        "/events",
        json={
            "text": "Reunião técnica segunda às 10h na Sala 1.",
            "output_format": "json",
            "download": True,
        },
    )

    assert response.status_code == 200
    assert "attachment;" in response.headers["content-disposition"]
    assert ".json" in response.headers["content-disposition"]
    assert response.json() == [mock_event]


def test_post_events_extracts_multiple_events_into_single_csv(requests_mock, configured_env):
    mock_events = [
        {
            "titulo": "Reunião de Arquitetura",
            "data_inicio": "2026-12-04",
            "hora_inicio": "10:00",
            "data_fim": "2026-12-04",
            "hora_fim": "11:00",
            "dia_inteiro": False,
            "local": "Sala 3",
            "descricao": "Alinhamento técnico.",
            "prioridade": "alta",
        },
        {
            "titulo": "Café com o Time",
            "data_inicio": "2026-12-04",
            "hora_inicio": "16:30",
            "data_fim": "2026-12-04",
            "hora_fim": "17:30",
            "dia_inteiro": False,
            "local": "Copa",
            "descricao": "Integração da equipe.",
            "prioridade": "baixa",
        },
    ]
    requests_mock.post(
        f"{MOCK_URL}/api/generate",
        json={"response": json.dumps({"eventos": mock_events})},
        status_code=200,
    )

    client = TestClient(app)
    response = client.post(
        "/events",
        json={
            "text": "Amanhã às 10h temos reunião de arquitetura na Sala 3 e às 16h30 café com o time na copa.",
            "output_format": "csv",
        },
    )

    assert response.status_code == 200
    assert response.json() == mock_events
    assert response.headers["x-events-count"] == "2"

    saved_files = list(configured_env.glob("evento_*.csv"))
    assert len(saved_files) == 1
    lines = saved_files[0].read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 3  # 1 cabeçalho + 2 eventos


def test_post_events_returns_500_when_credential_missing(configured_env, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    client = TestClient(app)
    response = client.post("/events", json={"text": "Reunião amanhã às 10h"})
    assert response.status_code == 500
    assert "Credencial ausente" in response.json()["detail"]


def test_post_events_returns_401_on_invalid_credential(requests_mock, configured_env):
    requests_mock.post(f"{MOCK_URL}/api/generate", status_code=401)
    client = TestClient(app)
    response = client.post("/events", json={"text": "Reunião amanhã às 10h"})
    assert response.status_code == 401
    assert "Credencial inválida" in response.json()["detail"]


def test_post_events_returns_504_on_timeout(requests_mock, configured_env):
    requests_mock.post(f"{MOCK_URL}/api/generate", exc=requests.exceptions.Timeout)
    client = TestClient(app)
    response = client.post("/events", json={"text": "Reunião amanhã às 10h"})
    assert response.status_code == 504

def test_logs_trace_execution_without_leaking_secrets_or_pii(
    requests_mock, configured_env, caplog
):
    sensitive_text = (
        "Consulta médica de João Silva, CPF 123.456.789-00, "
        "amanhã às 15h na Clínica Central."
    )
    mock_event = {
        "titulo": "Consulta médica de João Silva",
        "data_hora": "Amanhã às 15h",
        "local": "Clínica Central",
        "descricao": "Consulta de João Silva (CPF 123.456.789-00).",
        "prioridade": "alta",
    }
    requests_mock.post(
        f"{MOCK_URL}/api/generate",
        json={"response": json.dumps(mock_event)},
        status_code=200,
    )

    client = TestClient(app)
    with caplog.at_level(logging.INFO):
        response = client.post(
            "/events",
            json={"text": sensitive_text, "output_format": "csv"},
        )

    assert response.status_code == 200
    log_output = caplog.text

    # Confirma rastreabilidade das etapas principais da execução
    assert "Requisição recebida em /events" in log_output
    assert "Configuração carregada" in log_output
    assert "Solicitação preparada" in log_output
    assert "Chamando LLM" in log_output
    assert "Resposta do LLM tratada" in log_output
    assert "Arquivo de evento salvo" in log_output

    # Confirma ausência de credenciais, dados pessoais e conteúdo sensível nos logs
    assert MOCK_KEY not in log_output
    assert "João Silva" not in log_output
    assert "123.456.789-00" not in log_output
    assert "Clínica Central" not in log_output

def test_post_events_generates_google_calendar_compatible_csv(requests_mock, configured_env):
    mock_events = [
        {
            "titulo": "Revisão Final",
            "data_inicio": "2026-12-05",
            "hora_inicio": "14:30",
            "local": "Laboratório 3",
            "descricao": "Revisão da release.",
            "prioridade": "alta",
        }
    ]
    requests_mock.post(
        f"{MOCK_URL}/api/generate",
        json={"response": json.dumps({"eventos": mock_events})},
        status_code=200,
    )

    client = TestClient(app)
    response = client.post(
        "/events",
        json={"text": "Sábado às 14h30 temos revisão final no Laboratório 3.", "output_format": "csv"},
    )

    assert response.status_code == 200
    saved_csv = next(configured_env.glob("evento_*.csv")).read_text(encoding="utf-8")
    assert "Subject,Start Date,Start Time,End Date,End Time,All Day Event,Description,Location" in saved_csv
    assert "Revisão Final,12/05/2026,14:30,12/05/2026,15:30,False,[Prioridade: Alta] Revisão da release.,Laboratório 3" in saved_csv