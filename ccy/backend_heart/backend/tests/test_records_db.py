"""Storage survives reopening and keeps different users' records separate."""

from app.auth import issue_token, user_from_authorization
from app.records_db import SQLiteRecordRepository


def test_records_are_persistent_and_user_scoped(tmp_path):
    path = tmp_path / "records.sqlite3"
    record = {"id": "session-1", "at": 1790000000000, "title": "个性化定制颂钵", "heartRateTimeline": [{"at": 1, "bpm": 72}]}
    repo = SQLiteRecordRepository(path)
    repo.save("user-a", record)
    repo.save("user-a", record)
    assert repo.list("user-a") == [record]
    assert repo.list("user-b") == []
    assert SQLiteRecordRepository(path).list("user-a") == [record]
    assert user_from_authorization("Bearer " + issue_token("user-a")) == "user-a"
