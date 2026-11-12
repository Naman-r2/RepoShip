import os
import pytest
from app.agent.scanner import (
    validate_github_url,
    detect_stack,
    handle_existing_dockerfile,
    build_llm_context,
)


def test_validate_github_url_valid():
    valid_urls = [
        "https://github.com/pallets/flask",
        "https://github.com/pallets/flask.git",
        "https://github.com/pallets/flask/",
        "https://github.com/facebook/react",
        "https://github.com/vuejs/core.git/",
        "https://github.com/my-org/my_repo.v2",
    ]
    for url in valid_urls:
        assert validate_github_url(url) is True, f"Failed for valid URL: {url}"


def test_validate_github_url_invalid():
    invalid_urls = [
        "http://github.com/pallets/flask",  # must be https
        "https://gitlab.com/pallets/flask",  # must be github
        "https://github.com/pallets",  # missing repo
        "https://github.com/pallets/flask/tree/main",  # subpath not allowed
        "git@github.com:pallets/flask.git",  # ssh format
        "not a url",
        "",
        "https://github.com/pallets/flask/issues",
    ]
    for url in invalid_urls:
        assert validate_github_url(url) is False, f"Should have failed for: {url}"


def test_detect_stack_python(tmp_path):
    # Test requirements.txt
    req_file = tmp_path / "requirements.txt"
    req_file.write_text("fastapi\n")
    assert detect_stack(str(tmp_path)) == "python"

    # Test pyproject.toml
    req_file.unlink()
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text("[project]\nname = 'test'\n")
    assert detect_stack(str(tmp_path)) == "python"


def test_detect_stack_nested_python_manifest(tmp_path):
    app_dir = tmp_path / "random_name_app"
    app_dir.mkdir()
    (app_dir / "requirements.txt").write_text("flask==3.0.0\n")

    assert detect_stack(str(tmp_path)) == "python"


def test_detect_stack_node(tmp_path):
    pkg_json = tmp_path / "package.json"
    pkg_json.write_text('{"name": "test-node", "main": "index.js"}')
    assert detect_stack(str(tmp_path)) == "node"


def test_detect_stack_go_and_rust(tmp_path):
    go_mod = tmp_path / "go.mod"
    go_mod.write_text("module example.com/app\n")
    assert detect_stack(str(tmp_path)) == "go"

    go_mod.unlink()
    cargo = tmp_path / "Cargo.toml"
    cargo.write_text('[package]\nname = "test-rust"\n')
    assert detect_stack(str(tmp_path)) == "rust"


def test_detect_stack_generic_fallback(tmp_path):
    random_file = tmp_path / "data.xyz"
    random_file.write_text("some random content")
    # Does not raise error; gracefully falls back to generic
    assert detect_stack(str(tmp_path)) == "generic"


def test_handle_existing_dockerfile(tmp_path):
    df = tmp_path / "Dockerfile"
    df.write_text("FROM alpine\n")
    logged = []

    res = handle_existing_dockerfile(str(tmp_path), log_fn=logged.append)
    assert res is True
    assert not (tmp_path / "Dockerfile").exists()
    assert (tmp_path / "Dockerfile.original").exists()
    assert any("renamed to Dockerfile.original" in msg for msg in logged)


def test_build_llm_context(tmp_path):
    (tmp_path / "requirements.txt").write_text("flask==3.0.0\n")
    (tmp_path / "app.py").write_text("print('hello world')\n")
    (tmp_path / "README.md").write_text("# My App\n")

    context = build_llm_context(str(tmp_path), stack="python")
    assert "Detected Stack: python" in context
    assert "requirements.txt" in context
    assert "flask==3.0.0" in context
    assert "print('hello world')" in context
    assert len(context) <= 12050


def test_build_llm_context_includes_nested_python_files(tmp_path):
    app_dir = tmp_path / "random_name_app"
    app_dir.mkdir()
    (app_dir / "requirements.txt").write_text("flask==3.0.0\n")
    (app_dir / "app.py").write_text("from flask import Flask\n")

    context = build_llm_context(str(tmp_path), stack="python")
    normalized_context = context.replace(os.sep, "/")

    assert "random_name_app/requirements.txt" in normalized_context
    assert "flask==3.0.0" in normalized_context
    assert "random_name_app/app.py" in normalized_context
    assert "from flask import Flask" in normalized_context
