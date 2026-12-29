import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def isolate_data(tmp_path, monkeypatch):
    """所有测试把音频库 / 会话落盘指向 tmp，避免污染真实 data。"""
    from app.services import audio_lib as A
    from app.services import manager as MG
    from app.services import session as SS

    monkeypatch.setattr(A, "DATA_DIR", tmp_path)
    monkeypatch.setattr(A, "LIB_FILE", tmp_path / "audio_library.json")
    monkeypatch.setattr(A, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(MG, "SESS_DIR", tmp_path / "sessions")
    monkeypatch.setattr(MG, "STATS_FILE", tmp_path / "stats.json")
    monkeypatch.setattr(SS, "SESS_DIR", tmp_path / "sessions")
    yield


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from app.main import app

    return TestClient(app)
