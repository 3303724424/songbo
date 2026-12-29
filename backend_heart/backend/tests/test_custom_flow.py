from app.schemas import SessionCreateRequest, SessionState, InterventionAction


def test_custom_baseline_and_total_duration(manager):
    s = manager.create(SessionCreateRequest(scenario='heart_rate_high', totalSeconds=600, seed=7))
    s.start()
    for _ in range(179):
        s.tick(1)
    assert s.baseline is None
    assert len(s.view().heartRateTimeline) == 179
    assert s.view().heartRateTimeline[0]['at'] == 1
    assert s.view().heartRateTimeline[0]['source'] == 'simulated_device'
    assert s.view().heartRateTimeline[0]['bpm'] is not None
    s.tick(1)
    assert s.baseline is not None
    assert s.state == SessionState.RELAXATION_SUGGESTED
    assert s.recommendations.top is not None
    s.intervention(InterventionAction.ACCEPT)
    for _ in range(180):
        s.tick(1)
    assert s.state == SessionState.INTERVENTION_RETESTING
    assert s.intervention_elapsed == 180
    for _ in range(240):
        s.tick(1)
    assert s.state == SessionState.ENDED
    assert s.clock == 600
    assert s.view().tensionTimeline
    assert len(s.view().heartRateTimeline) == 599
    assert all(p['at'] < 600 for p in s.view().heartRateTimeline)


def test_short_experience_ends_without_formal_playback(manager):
    s = manager.create(SessionCreateRequest(totalSeconds=180, seed=7))
    s.start()
    for _ in range(180):
        s.tick(1)
    assert s.state == SessionState.ENDED
    assert s.intervention_elapsed == 0
