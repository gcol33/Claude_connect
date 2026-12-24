"""Tests for mode selection: configuration, app factory and mode switch."""

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from config import config, read_mode
from main import create_app, frontend_dir
from modes import MODES, get_mode
from storage import storage

sys.path.insert(0, str(Path(__file__).parent.parent))
from switch_mode import switch_mode  # noqa: E402


class TestReadMode:
    """Test where the server mode comes from."""

    def test_defaults_to_claude(self, tmp_path, monkeypatch):
        monkeypatch.delenv("CLAUDE_CONNECT_MODE", raising=False)
        assert read_mode(tmp_path / "mode") == "claude"

    def test_reads_mode_file(self, tmp_path, monkeypatch):
        monkeypatch.delenv("CLAUDE_CONNECT_MODE", raising=False)
        mode_file = tmp_path / "mode"
        mode_file.write_text("terminal\n")
        assert read_mode(mode_file) == "terminal"

    def test_environment_overrides_mode_file(self, tmp_path, monkeypatch):
        monkeypatch.setenv("CLAUDE_CONNECT_MODE", "Claude")
        mode_file = tmp_path / "mode"
        mode_file.write_text("terminal\n")
        assert read_mode(mode_file) == "claude"


class TestSwitchMode:
    """Test the mode switch script."""

    @pytest.mark.parametrize("mode", sorted(MODES))
    def test_stored_mode_is_read_back(self, mode, tmp_path, monkeypatch):
        monkeypatch.delenv("CLAUDE_CONNECT_MODE", raising=False)
        mode_file = tmp_path / "data" / "mode"
        switch_mode(mode, mode_file)
        assert read_mode(mode_file) == mode

    def test_unknown_mode_is_rejected(self, tmp_path):
        mode_file = tmp_path / "mode"
        with pytest.raises(SystemExit):
            switch_mode("telnet", mode_file)
        assert not mode_file.exists()


class TestCreateApp:
    """Test that each mode gets its own handler and frontend script."""

    def test_unknown_mode_is_rejected(self):
        with pytest.raises(ValueError, match="telnet"):
            create_app("telnet")

    @pytest.mark.parametrize("mode", sorted(MODES))
    def test_health_reports_mode(self, mode):
        data = TestClient(create_app(mode)).get("/health").json()
        assert data["status"] == "ok"
        assert data["mode"] == mode
        assert mode in data

    @pytest.mark.parametrize("mode", sorted(MODES))
    def test_index_loads_script_of_mode(self, mode):
        client = TestClient(create_app(mode))

        page = client.get("/").text
        core = page.index('<script src="/static/core.js"></script>')
        assert core < page.index('<script src="/client.js"></script>')
        assert client.get("/static/core.js").status_code == 200

        response = client.get("/client.js")
        assert response.status_code == 200
        script = frontend_dir / get_mode(mode).client_script
        assert response.content == script.read_bytes()

    def test_modes_use_different_scripts_and_handlers(self):
        assert len({m.client_script for m in MODES.values()}) == len(MODES)
        assert len({m.handler_module for m in MODES.values()}) == len(MODES)


class TestStartUp:
    """Test the server start-up."""

    @pytest.mark.parametrize("mode", sorted(MODES))
    def test_missing_working_directory_is_created(self, mode, tmp_path, monkeypatch):
        """The watcher and the shell need the directory to exist."""
        working_dir = tmp_path / "new" / "projects"
        monkeypatch.setattr(config, "working_dir", working_dir)
        monkeypatch.setattr(storage, "db_path", tmp_path / "test.db")

        with TestClient(create_app(mode)) as client:
            assert client.get("/health").status_code == 200
            assert working_dir.is_dir()
