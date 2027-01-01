import wave

from app.services import audio_lib as A
from app.api.mini import start, StartIn


def add_guide(tmp_path, name, seconds, set_no):
    path = tmp_path / f'{name}.wav'
    with wave.open(str(path), 'wb') as f:
        f.setparams((1, 2, 1000, 0, 'NONE', 'not compressed'))
        f.writeframes(b'\x00\x00' * int(seconds * 1000))
    return A.add_audio(path, role='voice', stage='baseline', audio_id=name,
                       duration=1, set_no=set_no)  # deliberately inaccurate metadata


def test_queue_uses_real_duration_and_gap(tmp_path, monkeypatch):
    first = add_guide(tmp_path, 'one', 94.24, 1)
    add_guide(tmp_path, 'two', 21.18, 2)
    add_guide(tmp_path, 'three', 55, 3)
    monkeypatch.setattr(A, 'pick_voice', lambda *args, **kwargs: first)
    queue = A.baseline_voice_queue('test', 180)
    assert [item['id'] for item in queue] == ['one', 'two']
    assert [item['durationSeconds'] for item in queue] == [94.24, 21.18]
    assert len(A.baseline_voice_queue('test', 125)) == 1
    assert len(A.baseline_voice_queue('test', 125.5)) == 2
    assert A.baseline_voice_queue('test', 0) == []


def test_mini_exposes_queue(tmp_path):
    add_guide(tmp_path, 'one', 94.24, 1)
    add_guide(tmp_path, 'two', 21.18, 2)
    v = start(StartIn(questionnaire={f'Q{i}': 'B' for i in range(1, 9)},
                      dataMode='simulated_device', durationMinutes=3))
    assert v['state'] == 'baseline' and v['baseline']['seconds'] == 180
    assert v['baselineGuideGapSeconds'] == 10
    assert {g['id'] for g in v['baselineGuides']} == {'one', 'two'}
    assert v['baselineGuide'] == v['baselineGuides'][0]
