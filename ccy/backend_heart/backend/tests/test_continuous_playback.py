from types import SimpleNamespace

from app.schemas import InterventionAction, SessionCreateRequest, SessionState


def test_retest_keeps_session_running_when_calm_or_missing(manager):
    for values in ([75.0, 76.0], []):
        session = manager.create(SessionCreateRequest(scenario="heart_rate_high", demoMode=True))
        session.start()
        session.state = SessionState.INTERVENTION_RUNNING
        session._enter_continuous_retest()
        session.continuous_retest_heart_rates = list(values)
        assessment = SimpleNamespace(data_available=False)
        session.intervention(InterventionAction.PAUSE)
        session._tick_continuous_retest(assessment, 100)
        assert session.continuous_retest_elapsed == 0
        session.intervention(InterventionAction.RESUME)
        session._tick_continuous_retest(assessment, session.settings.post_session_retest_seconds)
        assert session.state is SessionState.INTERVENTION_RUNNING
        session.intervention(InterventionAction.STOP)
        assert session.state is SessionState.POST_SESSION
