"""Mini-program contract on top of the current session manager (single audio track)."""
from dataclasses import replace
from datetime import datetime
import time
from typing import Literal
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from .routes import _sess, _wrap
from ..core import weighted_score as WS
from ..services import audio_lib as A, bowl_audio as B
from ..services.ble import receiver, DATA_CHARACTERISTIC
from ..services.manager import manager
from ..services.session import Session

router = APIRouter()

class StartIn(BaseModel):
    questionnaire: dict[str, str]
    dataMode: Literal['questionnaire', 'simulated_device', 'real_device']
    durationMinutes: int = Field(ge=1, le=60)
    sessionId: str | None = None

class ActionIn(BaseModel):
    action: Literal['play', 'pause', 'resume', 'stop']


def plan(answers):
    clean = _wrap(Session._validate_answers, None, answers)
    rec = WS.recommendation(clean, datetime.now(), [])
    pick = A.pick_bowl(rec['primaryTone'], rec['scene'], rec['timbre'], backup_tone=rec['backupTone'])
    audio = B.resolve(rec['primaryTone'], library_item=pick['primary'])
    return {'audioId': audio['trackId'], 'title': audio['title'], 'audio': audio,
            'primaryTone': rec['primaryTone'], 'dominant': rec['dominant'], 'scores': rec['scores'],
            'reason': '按问卷、时令与时段综合评分推荐；有手环时先采集基线。'}

@router.post('/api/questionnaire-plan')
def questionnaire_plan(answers: dict[str, str]):
    return plan(answers)

@router.post('/api/mini/device')
def prepare_device():
    s = manager.create()
    s.mini_mode = 'real_device'
    try:
        receiver.start(s, 125, 'ms', DATA_CHARACTERISTIC, 'line')
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {'id': s.id}

@router.get('/api/mini/device/{sid}')
def device_status(sid: str):
    s = _sess(sid)
    status = receiver.snapshot()
    if status.get('sessionId') != sid:
        return {'connected': False, 'signalUsable': False, 'state': 'idle'}
    return {**status, 'connected': bool(status.get('receiving')), 'signalUsable': bool(status.get('receiving') and (s.vitals or {}).get('usable'))}

@router.post('/api/mini/device/{sid}/disconnect')
def disconnect(sid: str):
    receiver.disconnect(_sess(sid))
    return {'ok': True}

@router.post('/api/mini/start')
def start(body: StartIn):
    # Validate before creating/binding a session.
    plan(body.questionnaire)
    if body.dataMode == 'real_device':
        if not body.sessionId:
            raise HTTPException(409, '请先连接真实手环')
        s = _sess(body.sessionId)
        status = device_status(s.id)
        if s.state != 'questionnaire' or not status['signalUsable']:
            raise HTTPException(409, '真实手环尚未收到有效 HR/HRV，请重新连接')
    else:
        s = manager.create()
        _wrap(s.bind_device, 'mini-' + body.dataMode, body.dataMode)
    s.mini_mode = body.dataMode
    s.settings = replace(s.settings, baseline_seconds=0 if body.dataMode == 'questionnaire' else 180,
                         playback_seconds=body.durationMinutes * 60)
    _wrap(s.submit_questionnaire, body.questionnaire)
    return status_view(s)


def status_view(s):
    now = s.mini_paused_at or time.time()
    with s._lock:
        return _status_locked(s, now)


def _status_locked(s, now):
    v = s.view(now)
    mode = s.mini_mode
    b, p = v['baseline'], v['playback']
    if s.state == 'report' and s.mini_finished_elapsed is None: s.mini_finished_elapsed = p['elapsed']
    elapsed = s.mini_finished_elapsed if s.mini_finished_elapsed is not None else p['elapsed']
    baseline_elapsed = b['elapsed'] if s.state == 'baseline' else b['seconds']
    frames = s.play_frames if s.playback_started_at is not None else s.baseline_frames
    latest = (s.vitals or {}) if mode == 'real_device' else (frames[-1] if mode == 'simulated_device' and frames else {})
    if mode == 'real_device' and time.time() - (latest.get('at') or 0) > 3:
        latest = {}
    audio = (v.get('recommendation') or {}).get('audio')
    if s.state == 'report':
        receiver.disconnect(s)

    return {**v, 'dataMode': mode, 'clock': round(baseline_elapsed + elapsed), 'playElapsed': elapsed,
            'totalSeconds': b['seconds'] + p['seconds'], 'paused': bool(s.mini_paused_at),
            'currentAudio': audio, 'metrics': {k: latest.get(k) for k in ('adc', 'hr', 'rmssd', 'br')},
            'waveform': s.band_waveform() if mode == 'real_device' and latest else {'samples': []},
            'tensionTimeline': [{'at': row['t'], 'tension': row['score'], 'source': row['source']} for row in s.tension_trend] if mode != 'questionnaire' else [],
            'heartRateTimeline': [{'at': f['t'], 'bpm': f['hr']} for f in s.play_frames if f.get('hr') is not None] if mode != 'questionnaire' else []}

@router.get('/api/mini/session/{sid}')
def status(sid: str):
    return status_view(_sess(sid))

@router.post('/api/mini/session/{sid}/action')
def action(sid: str, body: ActionIn):
    s = _sess(sid)
    with s._lock:
        now = time.time()
        if body.action == 'play':
            _wrap(s.start_playback)
        elif body.action == 'pause' and s.state == 'playing' and not s.mini_paused_at:
            s.settle(now)
            if s.state == 'playing': s.mini_paused_at = now
        elif body.action == 'resume' and s.mini_paused_at:
            s.playback_started_at += now - s.mini_paused_at
            s.mini_paused_at = None
        elif body.action == 'stop' and s.state != 'report':
            end = s.mini_paused_at or now
            s.settle(end)
            s.mini_finished_elapsed = min(s.playback_seconds, s._elapsed(s.playback_started_at, end))
            s.mini_paused_at = None
            if s.state != 'report':
                if s.playback_started_at is not None: s.playback_started_at = end - s.mini_finished_elapsed
                s._finish_playback(end)
            receiver.disconnect(s)
        return status_view(s)

@router.post('/api/mini/session/{sid}/feedback')
def feedback(sid: str, body: dict):
    s = _sess(sid)
    if body.get('level') in ('relaxed', 'calm', 'mismatch'):
        _wrap(s.submit_feedback, body['level'])
    manager.save(s)
    receiver.disconnect(s)
    return status_view(s)

@router.post('/api/reports/pdf')
def pdf(record: dict):
    # A lightweight PDF for this backend; no fake measurements or old-server dependency.
    import pymupdf as fitz
    sid = record.get('sessionId')
    if sid:
        s = manager.get(sid)
        if s:
            record = {**record, 'tensionScale': 100, 'timeline': status_view(s)['tensionTimeline'], 'heartRateTimeline': status_view(s)['heartRateTimeline']}
    doc = fitz.open()
    page = doc.new_page()
    def line(y, value, size=12):
        page.insert_text((45,y), str(value)[:80], fontsize=size, fontname='china-s')
    line(55, '钵语知心 · 体验报告', 22)
    line(90, '数据来源：' + {'real_device':'真实手环','simulated_device':'模拟数据','questionnaire':'仅问卷','preview':'试听'}.get(record.get('dataMode'), '未记录'))
    line(115, '体验秒数：' + str(record.get('durationSeconds', 0)))
    line(140, '颂钵：' + str((record.get('fiveTonePlan') or {}).get('title') or '未记录'))
    line(165, '主观反馈：' + str(record.get('feedback') or '未记录'))
    scale = 100 if record.get('tensionScale') == 100 else 10
    for y, key, name, low, high, valuekey in [(210,'timeline',f'紧绷程度（0–{scale}）',0,scale,'tension'),(475,'heartRateTimeline','心率（bpm）',40,180,'bpm')]:
        line(y, name, 14)
        rows = [r for r in record.get(key, []) if isinstance(r,dict) and isinstance(r.get(valuekey),(float,int)) and isinstance(r.get('at'),(float,int))]
        if not rows:
            line(y+25,'暂无有效数据'); continue
        end = max(1,max(r['at'] for r in rows)); prev=None
        page.draw_rect(fitz.Rect(45,y+20,550,y+210),color=(.7,.7,.7))
        last_at = None
        for r in rows:
            point = fitz.Point(45+505*r['at']/end,y+210-190*min(1,max(0,(r[valuekey]-low)/(high-low))))
            if prev and last_at is not None and r['at']-last_at <= (5.1 if key=='timeline' else 3): page.draw_line(prev,point,color=(.15,.45,.35),width=1.4)
            else: page.draw_circle(point,2,color=(.15,.45,.35))
            prev=point; last_at=r['at']
    line(805,'仅供体验记录参考，不用于医疗诊断。',10)
    data=doc.tobytes(); doc.close()
    return Response(data,media_type='application/pdf')







