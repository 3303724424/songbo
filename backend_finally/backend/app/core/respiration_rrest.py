"""RRest v3.0 FMe / FTS / SFu-inspired PPG respiration estimator.

https://github.com/peterhcharlton/RRest
Copyright (C) 2016 King's College London (Peter H. Charlton).
Python adaptation and wrist-specific quality/consensus changes.
SPDX-License-Identifier: GPL-3.0-or-later
See docs/RRest-GPL-3.0.txt. Not a full port or clinically validated.
"""
from itertools import combinations
import numpy as np
from scipy import signal

MIN_SECONDS = 30.0
METHOD = "rrest-v3-fme-fts-consensus"


def _spectrum(t, v):
    if len(t) < 12 or t[-1]-t[0] < MIN_SECONDS-3:
        return None
    gaps = np.diff(t)
    if max(gaps) > 2.5 or min(gaps) <= 0:
        return None
    top = min(.5, .45 / np.median(gaps))
    grid = np.arange(t[0], t[-1], .25)
    if top <= .1 or len(grid) < 100:
        return None
    y = signal.detrend(np.interp(grid, t, v))
    if np.std(y) < 1e-8:
        return None
    f, p = signal.periodogram(y, fs=4., window="hann", nfft=max(1024,len(y)),
                               scaling="spectrum")
    total = p.sum()
    band = (f >= .1) & (f <= top)
    f, p = f[band], p[band]
    if not len(p) or p.sum() <= 1e-16:
        return None
    i = np.argmax(p)
    concentration = p[np.abs(f-f[i]) <= 1.5/(grid[-1]-grid[0])].sum()/p.sum()
    in_band = p.sum()/max(total,1e-16)
    if concentration < .4 or in_band < .35:
        return None
    return float(f[i]*60), float(concentration*in_band)


def estimate(samples, fs):
    x = np.asarray(samples, dtype=float)
    seconds = round(len(x)/fs,1) if x.ndim==1 and np.isfinite(fs) and fs>0 else 0
    def fail(reason, channels=None):
        return dict(br=None, usable=False, reason=reason, method=METHOD,
                    channels=channels or {}, usedChannels=[], windowSeconds=seconds)
    if not np.isfinite(fs) or fs < 10 or x.ndim != 1:
        return fail("invalid_sampling")
    if len(x) < int(np.ceil(MIN_SECONDS*fs)):
        return fail("insufficient_duration")
    if not np.all(np.isfinite(x)) or np.std(x) < 1e-10:
        return fail("invalid_signal")
    cutoff = min(5., fs*.45)
    cardiac = signal.sosfiltfilt(signal.butter(3,[.5,cutoff],fs=fs,
                                                btype="bandpass",output="sos"),x)
    # Keep baseline modulation in a separate low-pass branch.
    raw = signal.sosfiltfilt(signal.butter(3,cutoff,fs=fs,output="sos"),x)
    candidates = []
    for polarity in (1,-1):
        z = polarity*cardiac
        peaks,_ = signal.find_peaks(z,distance=max(1,int(fs*.32)),
                                     prominence=float(np.std(z)*.55))
        if len(peaks)<15:
            continue
        rr=np.diff(peaks)/fs
        valid=(rr>=.33)&(rr<=1.5)
        score=float(valid.mean())*min(1.,len(peaks)/(len(x)/fs))
        candidates.append((score,z,peaks,polarity))
    if not candidates:
        return fail("insufficient_beats")
    score,z,peaks,polarity=max(candidates,key=lambda c:c[0])
    if score<.7:
        return fail("irregular_beats")
    rr=np.diff(peaks)/fs
    valid=(rr>=.33)&(rr<=1.5)
    med=np.median(rr[valid]) if valid.any() else 0
    valid &= np.abs(rr-med)<=.20*med
    if valid.mean()<.7:
        return fail("irregular_beats")
    # RRest FMe: FM = peak intervals, AM = peak minus preceding trough,
    # BW = midpoint voltage. All features have their corresponding midpoint time.
    troughs=np.array([a+np.argmin(z[a:b]) for a,b in zip(peaks[:-1],peaks[1:])])
    high,low=polarity*raw[peaks[1:]],polarity*raw[troughs]
    amp=high-low
    ref=float(np.median(amp[valid]))
    if ref<=1e-10:
        return fail("invalid_amplitude")
    valid &= (amp>=.35*ref)&(amp<=3*ref)
    if valid.mean()<.7:
        return fail("irregular_beats")
    ft=(peaks[:-1]+peaks[1:])/(2*fs)
    at=(peaks[1:]+troughs)/(2*fs)
    channels={}
    for name,t,v,scale,floor in (
        ("FM",ft[valid],rr[valid],med,.006),
        ("AM",at[valid],amp[valid],ref,.02),
        ("BW",at[valid],((high+low)/2)[valid],ref,.015),
    ):
        # Reject feature variation insufficient relative to its pulse scale.
        if np.std(signal.detrend(v))/max(scale,1e-12)<floor:
            continue
        s=_spectrum(t,v)
        if s:
            channels[name]=dict(br=round(s[0],1),quality=round(s[1],3))
    # SFu-inspired consensus: 2+ agreeing channels, quality-weighted average.
    groups=[g for n in (3,2) for g in combinations(channels,n)
            if max(channels[k]["br"] for k in g)-min(channels[k]["br"] for k in g)<=3]
    if not groups:
        return fail("insufficient_agreement",channels)
    group=max(groups,key=lambda g:(len(g),sum(channels[k]["quality"] for k in g)))
    if any(len(g)==len(group) and g!=group and
           max(channels[k]["br"] for k in set(g)|set(group))-
           min(channels[k]["br"] for k in set(g)|set(group))>3 for g in groups):
        return fail("ambiguous_agreement",channels)
    br=np.average([channels[k]["br"] for k in group],
                  weights=[channels[k]["quality"] for k in group])
    return dict(br=round(float(br),1),usable=True,reason="",method=METHOD,
                channels=channels,usedChannels=list(group),windowSeconds=seconds)
