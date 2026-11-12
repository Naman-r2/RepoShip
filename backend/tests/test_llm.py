import json
from unittest.mock import MagicMock
import pytest
from app.agent.llm import (
    clean_dockerfile_content,
    _parse_and_validate_response,
    _execute_groq_call_with_retry,
    get_groq_client,
    generate_dockerfile,
    fix_dockerfile,
)
from groq import APITimeoutError


def test_clean_dockerfile_content():
    # Test standard dockerfile
    df = "FROM python:3.12-slim\nWORKDIR /app\n"
    assert clean_dockerfile_content(df) == df.strip()

    # Test with ```dockerfile fences
    fenced = "```dockerfile\nFROM node:20-alpine\nWORKDIR /app\n```"
    assert clean_dockerfile_content(fenced) == "FROM node:20-alpine\nWORKDIR /app"

    # Test with plain ``` fences
    plain_fenced = "```\nFROM python:3.11\n```"
    assert clean_dockerfile_content(plain_fenced) == "FROM python:3.11"


def test_get_groq_client_disables_sdk_retries(monkeypatch):
    mock_groq = MagicMock()
    monkeypatch.setattr("app.agent.llm.Groq", mock_groq)
    monkeypatch.setattr("app.agent.llm.settings.groq_api_key", "test-key")

    get_groq_client()

    mock_groq.assert_called_once_with(
        api_key="test-key",
        timeout=60.0,
        max_retries=0,
    )


def test_parse_and_validate_response_valid():
    valid_json = json.dumps({
        "dockerfile": "FROM python:3.12-slim\nCOPY . /app\nCMD ['python', 'app.py']",
        "port": 8000,
        "notes": "Added slim python base image"
    })
    res = _parse_and_validate_response(valid_json)
    assert res["dockerfile"].startswith("FROM")
    assert res["port"] == 8000
    assert "Added slim" in res["notes"]


def test_parse_and_validate_response_missing_from():
    bad_json = json.dumps({
        "dockerfile": "RUN pip install -r requirements.txt\nCMD python main.py",
        "port": None,
        "notes": "Invalid Dockerfile"
    })
    with pytest.raises(ValueError, match="does not start with FROM"):
        _parse_and_validate_response(bad_json)


def test_generate_dockerfile_mocked_groq():
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_choice = MagicMock()
    mock_message = MagicMock()
    
    mock_message.content = json.dumps({
        "dockerfile": "```dockerfile\nFROM python:3.12-slim\nWORKDIR /app\n```",
        "port": 5000,
        "notes": "Initial Dockerfile generation"
    })
    mock_choice.message = mock_message
    mock_response.choices = [mock_choice]
    mock_client.chat.completions.create.return_value = mock_response

    result = generate_dockerfile("repo context", "python", client=mock_client, model="mock-model")
    assert result["dockerfile"] == "FROM python:3.12-slim\nWORKDIR /app"
    assert result["port"] == 5000
    assert result["notes"] == "Initial Dockerfile generation"
    assert mock_client.chat.completions.create.call_count == 1


def test_fix_dockerfile_mocked_groq():
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_choice = MagicMock()
    mock_message = MagicMock()

    mock_message.content = json.dumps({
        "dockerfile": "FROM node:20-alpine\nWORKDIR /app\nCOPY package.json .\nRUN npm install\n",
        "port": 3000,
        "notes": "Added package.json copy step to fix missing file error"
    })
    mock_choice.message = mock_message
    mock_response.choices = [mock_choice]
    mock_client.chat.completions.create.return_value = mock_response

    result = fix_dockerfile(
        repo_context="node repo",
        stack="node",
        previous_dockerfile="FROM node:20-alpine\nRUN npm install",
        error_tail="npm ERR! enoent ENOENT: no such file package.json",
        client=mock_client,
        model="mock-model",
    )
    assert result["dockerfile"].startswith("FROM node:20-alpine")
    assert "package.json copy" in result["notes"]
    assert result["port"] == 3000


def test_execute_groq_call_timeout_retries_and_succeeds():
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_choice = MagicMock()
    mock_message = MagicMock()
    mock_message.content = '{"dockerfile": "FROM python:3.12-slim", "port": 8000, "notes": "ok"}'
    mock_choice.message = mock_message
    mock_response.choices = [mock_choice]

    logs = []
    # Fail first call with APITimeoutError, then succeed
    mock_client.chat.completions.create.side_effect = [
        APITimeoutError(request=MagicMock()),
        mock_response,
    ]

    res = _execute_groq_call_with_retry(
        mock_client,
        "model",
        [{"role": "user", "content": "hi"}],
        max_retries=1,
        wait_seconds=0.01,
        timeout=10.0,
        log_fn=logs.append,
    )
    assert "FROM python:3.12-slim" in res
    assert mock_client.chat.completions.create.call_count == 2
    assert any("APITimeoutError" in log for log in logs)


def test_execute_groq_call_timeout_exhausted_raises():
    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = APITimeoutError(request=MagicMock())

    with pytest.raises(APITimeoutError):
        _execute_groq_call_with_retry(
            mock_client,
            "model",
            [{"role": "user", "content": "hi"}],
            max_retries=1,
            wait_seconds=0.01,
            timeout=10.0,
        )

