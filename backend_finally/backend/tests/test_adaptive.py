from app.core.adaptive import classify, decide

BASE = {"hr": 80, "rmssd": 30, "br": 16, "still": 80}

def test_state_conditions():
    assert classify(dict(BASE, still=60), BASE)[0] == "S0"
    assert classify(dict(BASE, hr=76, br=14), BASE)[0] == "S1"
    assert classify(dict(BASE, hr=74, rmssd=36, still=86), BASE)[0] == "S2"
    assert classify(dict(BASE, hr=74, br=12, still=93), BASE,
                    deep_seconds=480, deep_windows=3, sleep=True)[0] == "S3"

def test_missing_and_simulated_do_not_trigger():
    frames = [{"t": i, "hr": 80, "rmssd": 30, "br": 16, "motion": .1,
               "src": "sim"} for i in range(100)]
    assert decide(frames, frames, {}, 90)["quality"] == "insufficient"

def test_confirmation_and_interval():
    base = [{"t": i, "hr": 80, "rmssd": 30, "br": 16, "motion": .1,
             "src": "band"} for i in range(100)]
    play = [dict(base[0], t=i, hr=74, rmssd=38) for i in range(301)]
    state = decide(play, base, {}, 60)
    assert "detectedState" not in state
    state = decide(play, base, state, 120)
    state = decide(play, base, state, 180)
    assert decide(play, base, state, 240)["detectedState"] == "S2"
