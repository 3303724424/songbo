from app.api import routes
from app.services.manager import manager

def test_waveform_keeps_raw_points_even_when_analysis_invalid():
    s = manager.create(demo=False)
    t=s.created_at
    # 100 is a hardware placeholder, and the ADC values are raw.
    for i in range(12):
        s.add_band_samples([(float(i*125+j),75,100) for j in range(125)],125,"ms",now=t+i)
    wave=s.band_waveform()
    assert len(wave["samples"])==1000
    assert wave["samples"]==list(map(float,range(500,1500)))
    assert wave["fs"]==125 and s.vitals["rmssd"] is None
    assert s.vitals["br"] is None
    s.add_band_samples([(0,75,100),(1,75,100)],125,"ms",now=t+20)
    assert s.band_waveform()["samples"]==[0.,1.]
    s.add_band_samples([(7,75,100)],100,"ms",now=t+21)
    assert s.band_waveform()["samples"]==[7.]

def test_waveform_endpoint_is_session_scoped(client,monkeypatch):
    s=manager.create(demo=False)
    s.add_band_samples([(1234,70,31),(1235,70,31)],125,"ms")
    t=manager.create(demo=False)
    monkeypatch.setattr(routes.receiver,"snapshot",lambda: {
        "sessionId":s.id,"receiving":True})
    url=f"/api/sessions/{s.id}/ble/waveform"
    assert client.get(url).json()["samples"]==[1234.,1235.]
    assert client.get(f"/api/sessions/{t.id}/ble/waveform").json()["samples"]==[]
    monkeypatch.setattr(routes.receiver,"snapshot",lambda: {
        "sessionId":s.id,"receiving":False})
    assert client.get(url).json()["samples"]==[]
