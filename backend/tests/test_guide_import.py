"""引导词引入：表格解析、批量导入、基线引导词、多套轮换。"""

import struct
from pathlib import Path

import pytest

from app.core import wuyin as W
from app.services import audio_lib as A
from app.services import guide_import as G
from app.services.manager import manager

ANS = {"q1": "F", "q2": "D", "q3": "D", "q4": "D", "q5": "D", "q6": "D", "q7": "B", "q8": "A"}


def _wav(seconds: float = 0.2, sr: int = 8000) -> bytes:
    data = b"\x00\x00" * int(sr * seconds)
    return (
        b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt "
        + struct.pack("<IHHIIHH", 16, 1, 1, sr, sr * 2, 2, 16)
        + b"data" + struct.pack("<I", len(data)) + data
    )


CSV = (
    "编号,角色,阶段,套号,标题,文件名,文稿,来源\n"
    "vb1,voice,基线,1,基线引导·1,vb1.wav,把注意力放回呼吸。,ai\n"
    "vb2,voice,基线,2,基线引导·2,vb2.wav,先做三次深呼吸。,ai\n"
    "va1,voice,进场,1,进场引导·1,va1.wav,声音会慢慢出现。,ai\n"
    "va2,voice,进场,2,进场引导·2,va2.wav,听见就好。,\n"
)


# ------------------------------------------------------------ 纯函数：解析 ----
def test_normalize_accepts_chinese_headers_and_aliases():
    rec = G.normalize_row({
        "编号": "voice_baseline_1", "角色": "语音", "阶段": "基线", "套号": "2",
        "标题": "基线引导·第 1 套", "文件名": "./素材/voice_baseline_1.mp3",
        "文稿": "把注意力放回呼吸。", "来源": "AI 生成",
    })
    assert rec["role"] == "voice"
    assert rec["stage"] == "baseline"
    assert rec["set_no"] == 2
    assert rec["file"] == "voice_baseline_1.mp3"     # 去掉目录部分
    assert rec["source"] == "ai"
    assert rec["text"].startswith("把注意力")


def test_normalize_rejects_bad_enums():
    with pytest.raises(ValueError, match="阶段"):
        G.normalize_row({"文件名": "a.mp3", "角色": "voice", "阶段": "睡觉"})
    with pytest.raises(ValueError, match="五音"):
        G.normalize_row({"文件名": "a.mp3", "角色": "bowl", "五音": "哆"})
    with pytest.raises(ValueError, match="文件名"):
        G.normalize_row({"角色": "voice"})


def test_read_csv_and_plan_catch_duplicates():
    rows = G.read_table(CSV.encode("utf-8"), "guide.csv")
    ok, bad = G.plan_import(rows, "voice")
    assert len(ok) == 4 and not bad
    dup = rows + [rows[0]]
    ok2, bad2 = G.plan_import(dup, "voice")
    assert len(ok2) == 4
    assert any("编号重复" in b["reason"] for b in bad2)


def test_read_gbk_csv():
    rows = G.read_table(CSV.encode("gbk"), "guide.csv")
    assert rows[0]["阶段"] == "基线"


def test_bundled_templates_are_importable():
    """两份随包模板（csv / xlsx）都要能直接过预检，否则发给健康学院就是废纸。"""
    base = Path(__file__).resolve().parents[1] / "data" / "templates"
    csv_path = base / "引导词导入模板.csv"
    rows = G.read_table(csv_path.read_bytes(), csv_path.name)
    ok, bad = G.plan_import(rows, "voice")
    assert len(ok) == 12 and not bad, bad
    assert {r["stage"] for r in ok} == set(A.VOICE_STAGES)

    xlsx_path = base / "引导词导入模板.xlsx"
    if xlsx_path.is_file():
        pytest.importorskip("openpyxl")
        rows = G.read_table(xlsx_path.read_bytes(), xlsx_path.name)
        ok, bad = G.plan_import(rows, "voice")
        assert len(ok) == 12 and not bad, bad


# ---------------------------------------------------------------- 批量导入 ----
def _files():
    return [
        ("table", ("guide.csv", CSV.encode("utf-8"), "text/csv")),
        ("files", ("vb1.wav", _wav(), "audio/wav")),
        ("files", ("vb2.wav", _wav(), "audio/wav")),
        ("files", ("va1.wav", _wav(), "audio/wav")),
        ("files", ("va2.wav", _wav(), "audio/wav")),
    ]


def test_import_dry_run_writes_nothing(client):
    r = client.post("/api/admin/audio/import", files=_files(),
                    data={"defaultRole": "voice", "dryRun": "true"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["dryRun"] is True
    assert d["readyCount"] == 4 and d["addedCount"] == 0
    assert client.get("/api/admin/audio").json()["count"] == 0


def test_import_commits_with_text_and_setno(client):
    r = client.post("/api/admin/audio/import", files=_files(), data={"defaultRole": "voice"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["addedCount"] == 4 and d["errorCount"] == 0

    items = client.get("/api/admin/audio").json()["items"]
    vb1 = next(i for i in items if i["id"] == "vb1")
    assert vb1["stage"] == "baseline" and vb1["setNo"] == 1
    assert vb1["text"] == "把注意力放回呼吸。"
    assert vb1["fileUrl"] == "/api/audio/vb1/file"
    assert client.get("/api/audio/vb1/file").status_code == 200


def test_import_reports_missing_file(client):
    files = [f for f in _files() if not (f[0] == "files" and f[1][0] == "va2.wav")]
    r = client.post("/api/admin/audio/import", files=files, data={"defaultRole": "voice"})
    d = r.json()
    assert d["addedCount"] == 3
    assert any("未找到音频文件" in e["reason"] for e in d["errors"])


def test_import_dir_lists_files_then_imports(client, tmp_path):
    (tmp_path / "vd1.wav").write_bytes(_wav())
    (tmp_path / "guide.csv").write_text(
        "编号,角色,阶段,套号,标题,文件名,文稿\nvd1,voice,收束,1,收束引导,vd1.wav,慢慢把注意力带回来。\n",
        encoding="utf-8",
    )
    r = client.post("/api/admin/audio/import-dir", json={"dir": str(tmp_path)})
    assert r.json()["audioCount"] == 1

    r = client.post("/api/admin/audio/import-dir",
                    json={"dir": str(tmp_path), "table": "guide.csv", "dryRun": True})
    assert r.json()["readyCount"] == 1

    r = client.post("/api/admin/audio/import-dir",
                    json={"dir": str(tmp_path), "table": "guide.csv"})
    assert r.json()["addedCount"] == 1
    assert A.get_audio("vd1")["stage"] == "closing"


def test_import_rejects_unknown_table_format(client):
    r = client.post("/api/admin/audio/import",
                    files=[("table", ("guide.xls", b"xx", "application/vnd.ms-excel"))],
                    data={"defaultRole": "voice"})
    assert r.status_code == 400
    assert "xls" in r.json()["detail"]


# ------------------------------------------------------------------ 轮换 ----
def _seed_library(client):
    client.post("/api/admin/audio/import", files=_files(), data={"defaultRole": "voice"})


def test_voice_rotation_is_stable_per_session_and_varies_across(client):
    _seed_library(client)
    sets = A.voice_sets("arrive")
    assert [s["id"] for s in sets] == ["va1", "va2"]          # 按套号排序

    picked = {A.pick_voice("arrive", seed=f"sess-{i}")["id"] for i in range(20)}
    assert picked == {"va1", "va2"}                            # 都能轮到
    assert A.pick_voice("arrive", seed="same")["id"] == A.pick_voice("arrive", seed="same")["id"]


def test_voice_falls_back_to_generic(client):
    client.post("/api/admin/audio/import",
                files=[("table", ("g.csv", "编号,文件名,文稿\nvg,vg.wav,全程可用。\n".encode("utf-8"), "text/csv")),
                       ("files", ("vg.wav", _wav(), "audio/wav"))],
                data={"defaultRole": "voice"})
    assert A.pick_voice("deep_immersion", seed="x")["id"] == "vg"


# -------------------------------------------------------------- 会话接入 ----
def test_baseline_guide_exposed_during_collection(client):
    _seed_library(client)
    r = client.post("/api/sessions", json={"userName": "引导词", "demoMode": True})
    sid = r.json()["id"]
    client.post(f"/api/sessions/{sid}/device", json={"deviceId": "B-1"})
    client.post(f"/api/sessions/{sid}/questionnaire/start")
    v = client.post(f"/api/sessions/{sid}/questionnaire",
                    json={"answers": ANS, "moodBefore": {"tension": 7}}).json()
    assert v["state"] == "baseline"
    guide = v["baselineGuide"]
    assert guide["id"] in ("vb1", "vb2")
    assert guide["stage"] == "baseline"
    assert guide["text"]
    assert guide["fileUrl"] == f"/api/audio/{guide['id']}/file"


def test_recommendation_carries_stage_voices(client):
    _seed_library(client)
    s = manager.create("语音", True)
    t = s.created_at
    s.bind_device("B-2", now=t)
    s.start_questionnaire(now=t)
    s.submit_questionnaire(ANS, {"tension": 6}, now=t)
    s.settle(now=t + 31)
    voices = s.recommendation["voices"]
    assert "baseline" not in voices          # 基线引导词在采集期已用掉，不进播放期
    assert set(voices) == {"arrive", "initial_relax", "deep_immersion", "silence", "closing"}
    assert voices["arrive"]["id"] in ("va1", "va2")
    assert voices["arrive"]["text"]                  # 文稿一起带出，供字幕
    assert voices["silence"] is None                 # 没素材的阶段给 None，前端跳过


# ------------------------------------------------------------ 只读接口 ----
def test_guide_catalog_and_template(client):
    _seed_library(client)
    d = client.get("/api/guide").json()
    assert d["total"] == 4
    stages = {g["stage"]: g for g in d["stages"]}
    assert stages["baseline"]["count"] == 2
    assert stages["baseline"]["sets"][0]["hasText"] is True
    assert stages["baseline"]["sets"][0]["hasFile"] is True

    one = client.get("/api/guide/baseline").json()
    assert one["count"] == 2 and one["stageZh"].startswith("基线")

    assert client.get("/api/guide/nope").status_code == 404

    tpl = client.get("/api/guide/template.csv")
    if tpl.status_code == 200:
        assert "阶段" in tpl.content.decode("utf-8-sig")


def test_meta_exposes_voice_stages(client):
    d = client.get("/api/meta").json()
    assert d["voiceStages"][0] == "baseline"          # 引导词阶段多一个基线
    assert d["stageLabels"]["baseline"].startswith("基线")
    # 播放期仍是 6 段（其中一段也叫「基线」，属播放期静息记录，与采集期引导词无关）
    assert len(d["audioStages"]) == 6
    assert "baseline" in d["audioStages"]


def test_admin_page_has_guide_import_panel(client):
    r = client.get("/admin")
    assert r.status_code == 200
    assert "引导词批量导入" in r.text
    assert "引导词清单" in r.text
    assert client.get("/").status_code == 200


# ---------------------------------------------------------------- 紧绷程度 ----
T_ANS = {"q1": "A", "q2": "E", "q3": "C", "q4": "C", "q5": "A", "q6": "B", "q7": "A", "q8": "B"}


def test_tension_high_when_excess_and_wood_dominant():
    r = W.tension_of(T_ANS, {"tension": 8})
    assert r["dominant"] == "wood"
    assert r["energy"] == "excess"
    assert r["score"] >= 70 and r["levelZh"] in ("偏紧", "紧张")


def test_tension_low_when_balanced_and_no_dominance():
    flat = {"q1": "B", "q2": "C", "q3": "C", "q4": "C", "q5": "C", "q6": "C", "q7": "B", "q8": "A"}
    r = W.tension_of(flat, {"tension": 2})
    assert r["detail"]["gap"] == 0
    assert r["components"]["dominance"] == 0
    assert r["score"] < 35


def test_tension_flags_missing_mood_and_inconsistency():
    no_mood = W.tension_of(T_ANS, None)
    assert any("未提交体验前自评" in n for n in no_mood["notes"])
    assert no_mood["detail"]["selfTension"] is None

    # 问问卷判紧、自评很松 → 要提示落差
    loose = W.tension_of(T_ANS, {"tension": 1})
    assert abs(loose["selfGap"]) >= 25
    assert any("相差" in n for n in loose["notes"])


def test_tension_levels_are_monotonic():
    low = W.tension_of({"q1": "B", "q2": "C", "q3": "C", "q4": "C", "q5": "C", "q6": "C", "q7": "C"}, {"tension": 2})
    mid = W.tension_of(T_ANS, {"tension": 5})
    high = W.tension_of(T_ANS, {"tension": 10})
    assert low["score"] < mid["score"] < high["score"]


def test_session_exposes_tension_and_report_delta(client):
    _seed_library(client)
    r = client.post("/api/sessions", json={"userName": "紧绷", "demoMode": True})
    sid = r.json()["id"]
    client.post(f"/api/sessions/{sid}/device", json={"deviceId": "B-3"})
    client.post(f"/api/sessions/{sid}/questionnaire/start")
    v = client.post(f"/api/sessions/{sid}/questionnaire",
                    json={"answers": T_ANS, "moodBefore": {"tension": 8}}).json()
    assert v["tension"]["score"] >= 70
    assert v["tension"]["levelZh"] in ("偏紧", "紧张")

    s = manager.get(sid)
    s.settle(now=s.baseline_started_at + 31)
    client.post(f"/api/sessions/{sid}/playback/start")
    client.post(f"/api/sessions/{sid}/mood/after", json={"mood": {"tension": 3}})
    s.settle(now=s.playback_started_at + 121)

    rep = client.get(f"/api/sessions/{sid}/report").json()["report"]
    assert rep["tensionScore"] is not None
    assert rep["tensionAfterScore"] is not None
    assert rep["tensionDelta"] == round(rep["tensionAfterScore"] - rep["tensionScore"], 1)
    assert rep["tensionDelta"] < 0            # 体验后自评更松，紧绷程度应下降
    assert rep["tensionDrivers"]["dominant"]


def test_meta_exposes_tension_spec(client):
    d = client.get("/api/meta").json()["tension"]
    assert d["weights"]["energy"] == 0.40
    assert [x["label"] for x in d["levels"]] == ["放松", "平和", "偏紧", "紧张"]