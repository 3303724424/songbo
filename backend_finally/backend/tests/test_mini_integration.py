import time
from app.api.mini import plan, start, status, action, feedback, pdf, StartIn, ActionIn
from app.services.manager import manager

ANSWERS = {f'Q{i}': 'B' for i in range(1, 9)}

def test_questionnaire_single_track():
    assert plan(ANSWERS)['audioId']
    v = start(StartIn(questionnaire=ANSWERS, dataMode='questionnaire', durationMinutes=3))
    sid = v['id']; assert v['state'] == 'recommend'
    assert v['totalSeconds'] == 180 and v['metrics']['hr'] is None
    assert action(sid, ActionIn(action='play'))['state'] == 'playing'
    assert action(sid, ActionIn(action='pause'))['paused']
    assert not action(sid, ActionIn(action='resume'))['paused']
    v = action(sid, ActionIn(action='stop'))
    assert v['state'] == 'report' and v['heartRateTimeline'] == []
    assert v['tensionTimeline'] == [] and not manager.get(sid).baseline_frames
    assert feedback(sid, {'level':'calm'})['feedback']['feedback_level'] == 'calm'
    assert pdf({'sessionId':sid,'dataMode':'questionnaire','durationSeconds':1}).body.startswith(b'%PDF-')

def test_simulated_session_baseline_then_play():
    v = start(StartIn(questionnaire=ANSWERS, dataMode='simulated_device', durationMinutes=3))
    sid=v['id']; s=manager.get(sid)
    assert v['state']=='baseline' and v['totalSeconds']==360
    s.baseline_started_at=time.time()-181
    v=status(sid); assert v['state']=='recommend'
    assert v['currentAudio']['url'] and v['metrics']['hr'] is not None
    assert action(sid,ActionIn(action='play'))['state']=='playing'
    s.playback_started_at=time.time()-6
    v=status(sid)
    assert v['heartRateTimeline'] and v['dataMode']=='simulated_device'
    assert v['tensionTrend'][-1]['t']==5 and v['tensionTrend'][-1]['score'] is None
    assert action(sid,ActionIn(action='stop'))['state']=='report'
