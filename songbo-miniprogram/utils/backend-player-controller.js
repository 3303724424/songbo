const app = getApp();
const api = require('./api');
const PlayerVisuals = require('./player-visuals');

const BOWL_SWITCH_DURATION_MS = 2100;

function formatTime(seconds) {
  const value = Math.max(0, Math.round(Number(seconds) || 0));
  return `${String(Math.floor(value / 60)).padStart(2, '0')}:${String(value % 60).padStart(2, '0')}`;
}

module.exports = {
  data: {
    output: '外放',
    muted: false,
    paused: true,
    remaining: '--:--',
    connected: false,
    isAlternative: false,
    trackTitle: '静水流深',
    cover: '/assets/player-hero-crop.jpg',
    statusText: '正在建立心率基线…',
    heartRate: '--',
    backendState: '',
    readyToPlay: false,
    progressPercent: 6,
    elapsedText: '00:00',
    debugText: '', volumePanel: '', bowlVolumePercent: 70, backgroundVolumePercent: 36,
    bowlSwitching: false, heartSignalText: ''
  },

  isMuted() { return Boolean(this.data && this.data.muted); },

  effectiveBowlVolume(scale) {
    if (this.isMuted()) return 0;
    const rawBase = this.bowlVolume == null ? 0.7 : Number(this.bowlVolume);
    const base = Number.isFinite(rawBase) ? Math.max(0, Math.min(1, rawBase)) : 0.7;
    const factor = scale == null ? 1 : Math.max(0, Math.min(1, Number(scale)));
    return Math.max(0, Math.min(1, base * factor));
  },

  effectiveBackgroundVolume() {
    if (this.isMuted()) return 0;
    const raw = this.backgroundVolume == null ? 0.36 : Number(this.backgroundVolume);
    return Number.isFinite(raw) ? Math.max(0, Math.min(1, raw)) : 0.36;
  },

  calibrationVolume() {
    return this.effectiveBowlVolume(this.baselineGuideEnded ? 1 : 0.57);
  },

  applyEffectiveVolumes() {
    if (this.audio) {
      if (this.pendingFade) {
        this.audio.volume = 0;
        if (this.retiringAudio) this.retiringAudio.volume = this.effectiveBowlVolume();
      } else if (this.fadeTimer && this.retiringAudio) {
        const ratio = Number.isFinite(this.fadeRatio) ? this.fadeRatio : 0;
        this.audio.volume = this.effectiveBowlVolume(ratio);
        this.retiringAudio.volume = this.effectiveBowlVolume(1 - ratio);
      } else {
        this.audio.volume = this.effectiveBowlVolume();
      }
    } else if (this.retiringAudio) {
      this.retiringAudio.volume = this.effectiveBowlVolume();
    }
    if (this.calibrationAudio) this.calibrationAudio.volume = this.calibrationVolume();
    if (this.backgroundAudio) {
      const backgroundVolume = this.effectiveBackgroundVolume();
      if (typeof this.backgroundAudio.setVolume === 'function') this.backgroundAudio.setVolume(backgroundVolume);
      else this.backgroundAudio.volume = backgroundVolume;
    }
  },

  toggleMute() {
    const muted = !this.isMuted();
    this.setData({ muted });
    this.applyEffectiveVolumes();
    return muted;
  },

  onShow() {
    this.pageActive = true;
    wx.hideTabBar();
    const session = app.globalData.session || {};
    const mode = session.mode;
    const trackTitle = session.trackTitle || (mode === 'generic' ? '通用低刺激声景' : '静水流深');
    this.setData({
      output: session.output || '外放',
      connected: !!(app.globalData.devices && app.globalData.devices.heartRate),
      isAlternative: mode === 'alternative',
      trackTitle,
      cover: session.cover || '/assets/player-hero-crop.jpg'
    });
    this.sessionId = session.backendSessionId;
    this.genericAudioId = session.genericAudioId;
    this.initialRecommendation = session.initialRecommendation;
    this.isCustomized = !!this.sessionId || session.mode === 'device-simulation' || session.mode === 'questionnaire';
    if (this.isCustomized && !this.visuals) this.visuals = new PlayerVisuals(this);
    this.setData({ isCustomized: this.isCustomized, bowlSwitching: false }, () => {
      if (this.pageActive && this.isCustomized) this.visuals.show();
    });
    this.dataMode = session.dataMode || (this.sessionId ? 'simulated_device' : 'questionnaire');
    if (session.mode === 'generic') this.dataMode = 'preview';
    this.backgroundKind = session.backgroundKind || 'nature';
    this.backgroundVolume = session.backgroundVolume == null ? 0.36 : session.backgroundVolume;
    const savedBowlVolume=wx.getStorageSync('songbo_bowl_volume');
    const savedBackgroundVolume=wx.getStorageSync('songbo_background_volume');
    this.bowlVolume=Number.isFinite(savedBowlVolume)?savedBowlVolume:0.7;
    if(Number.isFinite(savedBackgroundVolume))this.backgroundVolume=savedBackgroundVolume;
    this.setData({bowlVolumePercent:Math.round(this.bowlVolume*100),backgroundVolumePercent:Math.round(this.backgroundVolume*100)});
    this.questionnaireDurationSeconds = Math.max(60, (Number(session.durationMinutes) || parseInt((session.preferences || {}).duration, 10) || 10) * 60);
    if (this.sessionId) {
      this.refreshStatus();
      // 连接手环的体验从进入页面就开始“人声引导 + 基线采集”，
      // 不再先单独等待后端的 180 秒基线窗口。
      if (['simulated_device', 'real_device'].includes(this.dataMode) && !this.initialBaselineGuideStarted) {
        this.initialBaselineGuideStarted = true;
        this.startInitialBaselineGuide();
      }
    } else if (this.genericAudioId) {
      this.setData({ statusText: '', readyToPlay: true });
    } else {
      this.setData({ statusText: '未建立体验会话' });
    }
  },

  // 先把网络音频下载成本地临时文件再播放：比直接给 InnerAudioContext
  // 设置 http 流地址更稳，也能拿到明确的 HTTP 状态码用于排查。
  resolveAudioSrc(audioId) {
    this.audioSources = this.audioSources || {};
    if (this.audioSources[audioId]) return this.audioSources[audioId];
    const url = api.audioUrl(audioId);
    const pending = new Promise((resolve, reject) => {
      wx.downloadFile({
        url,
        timeout: 20000,
        success: res => {
          console.log('[songbo] download', url, 'status=', res.statusCode, res.tempFilePath);
          this.setData({ debugText: `音频下载完成 HTTP ${res.statusCode}` });
          if (res.statusCode === 200) resolve(res.tempFilePath);
          else reject(new Error(`音频下载失败 HTTP ${res.statusCode}，请重启最新后端`));
        },
        fail: err => {
          console.warn('[songbo] download fail', url, err && err.errMsg);
          this.setData({ debugText: `音频下载失败：${err && err.errMsg}，改直连` });
          reject(new Error(err.errMsg || '音频下载失败'));
        }
      });
    });
    this.audioSources[audioId] = pending;
    pending.catch(() => { delete this.audioSources[audioId]; });
    return pending;
  },

  ensureAudio() {
    if (this.audio) return this.audio;
    // iOS 静音键打开时默认不出声，这里显式关闭静音开关跟随。
    if (wx.setInnerAudioOption) {
      wx.setInnerAudioOption({ obeyMuteSwitch: false, mixWithOther: true });
    }
    this.audio = wx.createInnerAudioContext();
    const owner = this.audio;
    this.audio.volume = this.effectiveBowlVolume();
    this.audio.onCanplay(() => {
      if (this.audio !== owner) return;
      console.log('[songbo] audio canplay', this.audio.src, 'duration=', this.audio.duration);
      this.setData({ debugText: `音频已就绪，时长 ${Math.round(this.audio.duration || 0)} 秒` });
    });
    this.audio.onPlay(() => {
      if (this.audio !== owner) return;
      if (this.pendingFade) { const start = this.pendingFade; this.pendingFade = null; start(); }
      this.playing = true;
      if (this.audioKind === 'bowl') {
        this.startBackground();
        this.showBowlSwitch(this.currentAudioId);
      }
      const guiding = this.audioKind === 'guide';
      console.log('[songbo] audio playing', this.audio.src);
      this.setData({
        paused: false, audioErrorMessage: '',
        statusText: guiding ? '' : this.sessionId ? '颂钵播放中' : '播放中',
        debugText: guiding ? '人声引导播放中' : '颂钵音频播放中'
      });
    });
    this.audio.onPause(() => {
      if (this.audio !== owner) return;
      this.stopBowlSwitch();
      this.playing = false;
      this.setData({ paused: true, debugText: '音频已暂停' });
    });
    this.audio.onWaiting(() => {
      if (this.audio !== owner) return;
      console.log('[songbo] audio waiting', this.audio.src);
      this.setData({ debugText: '音频缓冲中…' });
    });
    this.audio.onEnded(() => {
      if (this.audio !== owner) return;
      this.playing = false;
      if (this.audioKind === 'guide') {
        this.finishVoiceGuide();
        return;
      }
      // 正常情况下颂钵阶段使用循环播放，不应触发 ended；保留此处分支，
      // 兼容部分基础库不支持 loop 的旧设备，仍尝试续播。
      // 轮询数据可能每 2 秒才刷新；短音频结束时 data.backendState 仍可能
      // 停在 intervention_guiding。用本地已确认的播放阶段判断，避免首段播完就停。
      if (this.sessionId && this.audioKind === 'bowl' && this.isBowlRunning) {
        this.playNextSameType();
        return;
      }
      this.setData({ paused: true, statusText: this.sessionId ? '本段播放结束，可结束体验进入复测' : '播放结束', debugText: '音频播放结束' });
    });
    this.audio.onError((err) => {
      if (this.audio !== owner) return;
      this.stopBowlSwitch();
      console.error('[songbo] track failed', this.currentAudioId, owner.src, err);
      if (this.currentAudioId && this.audioSources) delete this.audioSources[this.currentAudioId];
      if (this.retiringAudio) {
        const failed = this.audio;
        this.audio = this.retiringAudio;
        this.retiringAudio = null;
        this.cancelCrossfade();
        failed.destroy();
        this.currentAudioId = this.previousAudioId;
        this.lastAudibleBowlId = this.previousAudioId;
        this.currentRecommendation = this.previousRecommendation;
        this.retryBowlAfter = Date.now() + 5000;
        this.setData({ paused: false, debugText: '新音频加载失败，继续播放原颂钵' });
        return;
      }
      this.playing = false;
      console.error('[songbo] audio error', err && err.errCode, err && err.errMsg, this.audio.src);
      this.setData({ debugText: `音频错误 ${err && err.errCode}：${err && err.errMsg}` });
      // 引导失败时保留引导阶段，用户点击后重试；不能静默跳过引导。
      if (this.audioKind === 'guide') {
        this.stopCalibrationBowl();
        this.initialBaselineGuidePlaying = false;
        this.setData({ paused: true, statusText: '人声引导加载失败，请点击播放重试' });
        wx.showToast({ title: '人声引导未加载，请检查后端连接后重试', icon: 'none' });
        return;
      }
      // 网络音频失败时兜底播放本地试听，保证至少能听到声音。
      if (!this.fallbackTried) {
        this.currentAudioId = null;
        this.retryBowlAfter = Date.now() + 5000;
        this.fallbackTried = true;
        this.setData({ paused: false });
        this.audio.src = '/assets/singing-bowl-preview.wav';
        if (this.visuals) this.visuals.watchBowl(this.audio, '/assets/singing-bowl-preview.wav');
        this.playing = false;
        this.audio.play();
        wx.showToast({ title: '网络音频加载失败，已切换本地试听', icon: 'none' });
        return;
      }
      this.setData({ paused: true, audioErrorMessage: '音频加载失败' });
    });
    this.audio.onTimeUpdate(() => {
      if (this.audio !== owner) return;
      if (this.dataMode === 'questionnaire') return;
      // 定制颂钵阶段显示后端完整干预进度；引导和本地试听显示当前文件进度。
      if (this.sessionId) return;
      const cur = this.audio.currentTime || 0;
      const dur = this.audio.duration || 0;
      this.setData({
        elapsedText: formatTime(cur),
        remaining: dur ? formatTime(Math.max(0, dur - cur)) : this.data.remaining,
        progressPercent: dur ? Math.min(100, Math.round(cur / dur * 100)) : this.data.progressPercent
      });
    });
    return this.audio;
  },

  promptIfNotPlaying() {
    clearTimeout(this.playTimer);
    // 模拟器/浏览器可能拦截非用户手势触发的自动播放；2.5 秒还没真正
    // 进入 playing 就把按钮恢复成"可点击"，让用户手动点一下即可出声。
    this.playTimer = setTimeout(() => {
      if (!this.playing) {
        this.setData({ paused: true, statusText: '点击播放按钮开始聆听' });
      }
    }, 2500);
  },

  onHide() { this.pageActive = false; this.hideVisuals(); clearTimeout(this.displayClockTimer); this.cancelCrossfade(); this.stopPolling(); clearTimeout(this.playTimer); this.stopQuestionnaireTimer(); if (this.audio) this.audio.pause(); if (this.backgroundAudio) this.backgroundAudio.pause(); this.stopCalibrationBowl(); },
  onUnload() { this.pageActive = false; this.hideVisuals(); clearTimeout(this.displayClockTimer); this.cancelCrossfade(); this.stopPolling(); clearTimeout(this.playTimer); this.stopQuestionnaireTimer(); if (this.audio) this.audio.destroy(); if (this.backgroundAudio) this.backgroundAudio.destroy(); this.stopCalibrationBowl(); },
  onResize() { if (this.pageActive && this.visuals) this.visuals.show(); },

  hideVisuals() {
    this.stopBowlSwitch();
    if (this.visuals) this.visuals.hide();
  },

  showBowlSwitch(audioId) {
    if (!this.pageActive || !this.isCustomized || !audioId || this.lastAudibleBowlId === audioId) return;
    const switched = Boolean(this.lastAudibleBowlId || this.retiringAudio);
    this.lastAudibleBowlId = audioId;
    if (!switched) return;
    this.setData({ bowlSwitching: true });
    clearTimeout(this.bowlSwitchTimer);
    this.bowlSwitchTimer = setTimeout(() => this.stopBowlSwitch(), BOWL_SWITCH_DURATION_MS);
  },

  stopBowlSwitch() {
    clearTimeout(this.bowlSwitchTimer);
    this.bowlSwitchTimer = null;
    if (this.data.bowlSwitching) this.setData({ bowlSwitching: false });
  },
  stopPolling() { if (this.poller) { clearTimeout(this.poller); this.poller = null; } },
  syncDisplayClock(status) {
    clearTimeout(this.displayClockTimer);
    const total = Number(status.totalSeconds);
    const base = Math.max(0, Number(status.clock) || 0);
    const syncedAt = Date.now();
    const ended = ['ended', 'post_session'].includes(status.state);
    const update = () => {
      if (!this.pageActive) return;
      // 后端管理总时长；本地仅插值显示，最多推算六秒，断网时不无限走时。
      const delta = ended ? 0 : Math.min(6, (Date.now() - syncedAt) / 1000);
      const elapsed = Math.min(total, Math.floor(base + delta));
      this.setData({ elapsedText: formatTime(elapsed), remaining: formatTime(total - elapsed), progressPercent: elapsed / total * 100 });
      if (!ended && elapsed < total && delta < 6) this.displayClockTimer = setTimeout(update, 250);
    };
    update();
  },
  startBaselineBowl(localFallback = false) {
    if (!this.pageActive || this.experienceEnded) return;
    // 基线使用固定本地校准片段，不等待远程推荐素材下载。
    if (this.calibrationAudio) { this.calibrationAudio.play(); return; }
    if (wx.setInnerAudioOption) wx.setInnerAudioOption({ obeyMuteSwitch: false, mixWithOther: true });
    const audio = wx.createInnerAudioContext();
    this.calibrationAudio = audio;
    audio.src = '/assets/singing-bowl-preview.wav';
    audio.loop = true;
    audio.obeyMuteSwitch = false;
    audio.volume = this.calibrationVolume();
    audio.onPlay(() => this.setData({ paused: false, debugText: '基线颂钵播放中（模拟生理数据）' }));
    audio.onEnded(() => {
      if (this.pageActive && !this.experienceEnded && this.calibrationAudio === audio) audio.play();
    });
    audio.onError(() => this.setData({ paused: true, debugText: '基线音频未播放，请点击播放按钮重试' }));
    if (this.visuals) this.visuals.watchBowl(audio, '/assets/singing-bowl-preview.wav');
    audio.play();
  },
  schedulePoll() {
    this.stopPolling();
    if (!this.pageActive || this.data.backendState === 'ended') return;
    this.poller = setTimeout(() => { this.poller = null; this.refreshStatus(); }, 2000);
  },
  startQuestionnaireTimer() {
    if (this.questionnaireTimer) return;
    this.stopQuestionnaireTimer();
    if (this.dataMode !== 'questionnaire') return;
    if (this.experienceEnded) return;
    this.questionnaireElapsedMs = this.questionnaireElapsedMs || 0;
    this.questionnaireStartedAt = Date.now();
    this.questionnaireTimer = setInterval(() => {
      const elapsed = Math.min(this.questionnaireDurationSeconds, Math.floor((this.questionnaireElapsedMs + Date.now() - this.questionnaireStartedAt) / 1000));
      const remain = Math.max(0, this.questionnaireDurationSeconds - elapsed);
      this.setData({ elapsedText: formatTime(elapsed), remaining: formatTime(remain), progressPercent: Math.min(100, Math.round(elapsed / this.questionnaireDurationSeconds * 100)) });
      if (remain <= 0) {
        this.experienceEnded = true;
        app.globalData.session.elapsedSeconds = elapsed;
        this.isBowlRunning = false;
        this.stopQuestionnaireTimer();
        if (this.audio) this.audio.stop();
        this.stopBackground();
        this.stopCalibrationBowl();
        this.setData({ paused: true, statusText: '问卷方案播放完成，请进入复测', debugText: '问卷方案按选择时长完成' });
      }
    }, 1000);
  },
  stopQuestionnaireTimer() {
    if (this.questionnaireTimer) {
      this.questionnaireElapsedMs = (this.questionnaireElapsedMs || 0) + Math.max(0, Date.now() - this.questionnaireStartedAt);
      clearInterval(this.questionnaireTimer); this.questionnaireTimer = null;
      this.questionnaireStartedAt = null;
    }
  },

  statusTextFor(status) {
    const state = status.state;
    if (!state || state === 'idle' || state === 'baseline_collecting') {
      const percent = Math.round(Number(status.baselineProgress || 0) * 100);
      return `正在建立心率基线… ${percent}%`;
    }
    if (state === 'steady') {
      const need = Number(status.emotionSuggestAfterSeconds || 0);
      const got = Number(status.emotionSustainedSeconds || 0);
      if (status.emotionDisplay && need > 0 && got > 0) {
        return `当前状态：${status.emotionDisplay}，已持续 ${Math.round(got)}/${Math.round(need)} 秒`;
      }
      return status.emotionDisplay ? `当前状态：${status.emotionDisplay}，继续观察中` : '正在观察当前状态…';
    }
    if (state === 'relaxation_suggested') {
      return status.suggestReason ? `建议播放：${status.suggestReason}` : '已生成声音方案，点击播放';
    }
    if (state === 'intervention_guiding') return '';
    if (state === 'intervention_running') return '颂钵播放中';
    if (state === 'intervention_retesting') return '正在后台复测，颂钵持续播放中';
    if (state === 'post_session') return '本次播放已结束，请记录感受';
    if (state === 'data_unavailable') return status.qualityReason || '数据不足，暂不判断';
    if (state === 'ended') return '体验已结束';
    return status.emotionDisplay ? `当前状态：${status.emotionDisplay}` : '正在同步后端状态…';
  },

  async refreshStatus() {
    if (!this.sessionId || !this.pageActive || this.refreshing) return;
    this.refreshing = true;
    try {
      const status = await api.getSession(this.sessionId);
      if (!this.pageActive) return;
      const rec = status.recommendations && status.recommendations[0];
      app.globalData.session.backendStatus = status;
      app.globalData.session.timeline = status.tensionTimeline || [];
      app.globalData.session.heartRateTimeline = status.heartRateTimeline || [];
      const dataMode = status.dataMode || this.dataMode;
      const simulatedDevice = dataMode === 'simulated_device';
      const realDevice = dataMode === 'real_device';
      // The live PPG window is empty for simulated sessions. Their BPM comes
      // from the session timeline, which also drives the background curve.
      const heartSamples = realDevice && Array.isArray(status.liveHeartRateTimeline)
        ? status.liveHeartRateTimeline : app.globalData.session.heartRateTimeline;
      const latestHeart = heartSamples[heartSamples.length - 1];
      const liveHeart = (realDevice || simulatedDevice) && latestHeart && Number.isFinite(latestHeart.bpm)
        && status.clock - latestHeart.at <= 3;
      if (this.visuals) {
        this.visuals.setHeart(realDevice || simulatedDevice ? heartSamples : [], status.clock);
      }
      if (rec) app.globalData.session.recommendation = rec;
      const state = status.state || '';
      const previousState = this.previousBackendState;
      if ((state === 'baseline_collecting' || state === 'steady') && !this.baselineAudioAttempted) {
        this.baselineAudioAttempted = true;
        this.startBaselineBowl();
      }
      const remaining = state === 'intervention_running' && status.interventionSeconds
        ? formatTime(status.interventionSeconds - (status.interventionElapsed || 0))
        : this.data.remaining;
      const progressPercent = state === 'baseline_collecting'
        ? Math.max(6, Math.round(Number(status.baselineProgress || 0) * 100))
        : state === 'intervention_running' && status.interventionSeconds
          ? Math.min(100, Math.round((status.interventionElapsed || 0) / status.interventionSeconds * 100))
          : this.data.progressPercent;
      const elapsedText = formatTime(
        state === 'intervention_running' ? (status.interventionElapsed || 0) : (status.clock || 0)
      );
      // 引导阶段显示引导文件进度；颂钵阶段显示后端完整干预进度。
      // 两种阶段各自只有一个时钟源，避免时间与进度条来回跳。
      const audioOwnsTimeline = this.audio && this.audio.src &&
        (!this.sessionId || this.audioKind === 'guide');
      const timeline = audioOwnsTimeline || status.totalSeconds ? {} : { remaining, progressPercent, elapsedText };
      const displayStatusText = this.initialBaselineGuidePlaying
        ? ''
        : this.statusTextFor(status);
      this.setData({
        backendState: state,
        readyToPlay: state === 'relaxation_suggested',
        heartRate: liveHeart ? Math.round(latestHeart.bpm) : '--',
        heartSignalText: realDevice
          ? (liveHeart ? (latestHeart.weakSignal ? '心率信号较弱' : '') : '等待手环心率')
          : (simulatedDevice && liveHeart ? '模拟心率' : ''),
        statusText: displayStatusText,
        trackTitle: rec && (rec.title || rec.audioTitle) ? (rec.title || rec.audioTitle) : this.data.trackTitle,
        ...timeline
      });
      // 复测不触碰播放器。只在评估完成且新曲准备好后切换。
      if (state === 'intervention_running' && previousState === 'intervention_retesting' && rec) {
        this.isBowlRunning = true;
        this.playBowl(rec).catch(error => {
          this.setData({ debugText: `切换未完成，保持原曲：${error.message}` });
        });
      }
      this.previousBackendState = state;
      if (state === 'intervention_running' && rec && this.currentAudioId !== rec.audioId &&
          !this.initialBaselineFinalizing && !this.switchingBowl && !this.retiringAudio &&
          Date.now() >= (this.retryBowlAfter || 0) && (this.bowlRetryCount || 0) < 3) {
        this.bowlRetryCount = (this.bowlRetryCount || 0) + 1;
        this.retryBowlAfter = Date.now() + 10000;
        this.isBowlRunning = true;
        this.playBowl(rec).catch(error => console.warn('[songbo] bowl retry failed', error));
      }
      if (state === 'relaxation_suggested' && this.baselineGuideEnded && !this.initialBaselineFinalizing && !this.isBowlRunning) {
        this.finishInitialBaselineGuide();
      }
      // 推荐就绪后先播人声引导，再衔接推荐颂钵。
      if (state === 'relaxation_suggested' && !this.audio && !this.startingAudio && !this.autoStartAttempted) {
        this.autoStartAttempted = true;
        this.startRecommendedAudio();
      }
      // 后端结束干预或进入复测时，必须停止本端音频，避免继续播放。
      if ((state === 'post_session' || state === 'ended') && this.audio && this.playing) {
        this.stopBowlSwitch();
        this.audio.stop();
        this.playing = false;
        this.isBowlRunning = false;
        this.setData({ paused: true });
      }
      if (state === 'ended') {
        this.experienceEnded = true;
        app.globalData.session.elapsedSeconds = Math.max(0, Number(status.clock) || 0);
        if (this.audio) this.audio.stop();
        this.stopCalibrationBowl();
        this.stopBackground();
        this.isBowlRunning = false;
        this.stopPolling();
      }
      if (status.totalSeconds) this.syncDisplayClock(status);
    } catch (error) {
      if (!this.pageActive) return;
      if (this.visuals) {
        this.visuals.setHeart([], 0);
        this.setData({ heartRate: '--', heartSignalText: this.dataMode === 'real_device' ? '等待手环心率' : '' });
      }
      this.stopPolling();
      // 后端重启后内存里的会话会消失（404），自动重建一次，避免页面卡死。
      if (error.statusCode === 404 && this.sessionId && !this.recovering && !this.recoveryAttempted) {
        this.recoveryAttempted = true;
        this.recovering = true;
        this.setData({ statusText: '体验会话已失效，正在重新建立…' });
        try {
          const session = await api.createSession({
            durationMinutes: app.globalData.session.durationMinutes || 10,
            beforeLevel: app.globalData.session.beforeLevel,
            dataMode: this.dataMode,
            questionnaire: app.globalData.session.questionnaire,
            goal: (app.globalData.session.preferences || {}).goal,
            backgroundKind: this.backgroundKind,
            backgroundVolume: this.backgroundVolume
          });
          if (!this.pageActive) return;
          this.sessionId = session.id;
          this.autoStartAttempted = false;
          app.globalData.session.backendSessionId = session.id;
          this.recovering = false;
          return;
        } catch (recoverError) {
          this.recovering = false;
        }
      }
      this.setData({ statusText: '后端连接已断开，请检查服务地址' });
    } finally {
      this.refreshing = false;
      this.schedulePoll();
    }
  },

  async startRecommendedAudio() {
    if (!this.sessionId || this.startingAudio) return;
    const rec = app.globalData.session.recommendation;
    if (!rec || !rec.audioId) {
      wx.showToast({ title: '正在根据心率生成推荐，请稍候', icon: 'none' });
      return;
    }
    // 后端只在 relaxation_suggested 状态接受“开始播放”。
    if (this.data.backendState && this.data.backendState !== 'relaxation_suggested') {
      wx.showToast({ title: this.data.statusText || '请稍候，正在等待推荐', icon: 'none' });
      return;
    }
    this.startingAudio = true;
    this.stopCalibrationBowl();
    this.currentRecommendation = rec;
    try {
      this.setData({ statusText: '', debugText: '先播放人声引导，再播放推荐颂钵' });
      // 引导期间后端处于 intervention_guiding，不消耗颂钵干预时长。
      await api.intervention(this.sessionId, {
        action: 'accept',
        reason: '播放前人声引导',
        withVoiceGuide: true
      });
      if (!this.pageActive) return;
      const audio = this.ensureAudio();
      this.audioKind = 'guide';
      audio.loop = false;
      audio.src = api.guideUrl((app.globalData.session || {}).guideId);
      if (this.visuals) this.visuals.watchBowl(audio, null);
      this.playing = false;
      audio.play();
      this.startCalibrationBowl(rec);
      this.setData({ statusText: '人声引导中…' });
      this.promptIfNotPlaying();
      this.refreshStatus();
    } catch (error) {
      this.setData({ paused: true });
      wx.showToast({ title: error.message, icon: 'none' });
      this.refreshStatus();
    } finally {
      this.startingAudio = false;
    }
  },

  async startInitialBaselineGuide() {
    if (!this.pageActive || this.audio || this.initialBaselineGuidePlaying) return;
    this.initialBaselineGuidePlaying = true;
    try {
      const audio = this.ensureAudio();
      this.audioKind = 'guide';
      audio.loop = false;
      audio.src = api.guideUrl((app.globalData.session || {}).guideId);
      if (this.visuals) this.visuals.watchBowl(audio, null);
      this.playing = false;
      audio.play();
      this.startBaselineBowl();
      this.startBackground();
      this.setData({ statusText: '', readyToPlay: false });
      this.promptIfNotPlaying();
    } catch (error) {
      this.initialBaselineGuidePlaying = false;
      this.setData({ statusText: '人声引导加载失败，请点击播放重试', paused: true });
      wx.showToast({ title: error.message || '人声引导加载失败', icon: 'none' });
    }
  },

  async finishInitialBaselineGuide() {
    if (!this.pageActive || this.initialBaselineFinalizing) return;
    this.initialBaselineFinalizing = true;
    try {
      this.baselineGuideEnded = true;
      if (this.calibrationAudio) this.calibrationAudio.volume = this.calibrationVolume();
      else this.startBaselineBowl();
      this.startBackground();
      const status = await api.getSession(this.sessionId);
      if (status.state !== 'relaxation_suggested') return;
      const rec = status.recommendations && status.recommendations[0];
      if (!rec) throw new Error('当前暂无可播放推荐，继续校准颂钵');
      await this.resolveAudioSrc(rec.audioId);
      if (!this.pageActive || this.experienceEnded) return;
      if (rec) app.globalData.session.recommendation = rec;
      await api.intervention(this.sessionId, {
        action: 'accept',
        reason: '基线完成后开始正式播放',
        withVoiceGuide: false
      });
      this.currentRecommendation = rec || app.globalData.session.recommendation;
      this.isBowlRunning = true;
      await this.playBowl(this.currentRecommendation);
      this.refreshStatus();
    } catch (error) {
      this.setData({ paused: true, statusText: '基线完成失败，请点击播放重试' });
      wx.showToast({ title: error.message || '基线采集失败', icon: 'none' });
    } finally {
      this.initialBaselineGuidePlaying = false;
      this.initialBaselineFinalizing = false;
    }
  },

  async finishVoiceGuide() {
    if (!this.pageActive || this.guideTransitioning || this.audioKind !== 'guide') return;
    this.guideTransitioning = true;
    try {
      if (this.initialBaselineGuidePlaying && this.sessionId) {
        await this.finishInitialBaselineGuide();
        return;
      }
      // resume 会让后端从 guiding 进入 running，颂钵干预计时从此刻开始。
      if (this.calibrationAudio) this.calibrationAudio.volume = this.effectiveBowlVolume();
      if (this.sessionId) {
        await api.intervention(this.sessionId, { action: 'resume', reason: '人声引导结束' });
      }
      if (!this.pageActive) return;
      this.isBowlRunning = true;
      await this.playBowl(this.currentRecommendation);
      if (this.sessionId) this.refreshStatus();
      else if (!this.questionnaireTimer) this.startQuestionnaireTimer();
    } catch (error) {
      this.setData({ paused: true, statusText: '推荐颂钵加载失败，请点击播放重试' });
      wx.showToast({ title: error.message, icon: 'none' });
    } finally {
      this.guideTransitioning = false;
    }
  },

  async playBowl(rec) {
    if (!rec || !rec.audioId) throw new Error('未获取到可播放的推荐颂钵');
    if (this.switchingBowl || this.retiringAudio) return;
    if (this.audioKind === 'bowl' && this.currentAudioId === rec.audioId) return;
    this.switchingBowl = true;
    try {
    // 在下载完成前保留原音轨，加载失败也继续原曲。
    const src = await this.resolveAudioSrc(rec.audioId);
    if (!this.pageActive || !this.isBowlRunning || this.experienceEnded) return;
    const oldAudio = this.audioKind === 'bowl' ? this.audio : this.calibrationAudio;
    if (oldAudio === this.calibrationAudio && oldAudio) {
      this.calibrationAudio = null;
      if (this.audio) this.audio.destroy();
    }
    this.previousAudioId = this.currentAudioId;
    this.previousRecommendation = this.currentRecommendation;
    if (oldAudio) this.audio = null;
    const audio = this.ensureAudio();
    this.audioKind = 'bowl';
    this.currentRecommendation = rec;
    this.currentAudioId = rec.audioId;
    const history = app.globalData.session.playedAudioHistory || [];
    history.push({ at: Date.now(), audioId: rec.audioId, title: rec.title || rec.audioTitle || '' });
    app.globalData.session.playedAudioHistory = history;
    // 音频库含有若干 6–20 秒的短采样。微信在 onEnded 回调里异步下载
    // 并续播下一首并不稳定，容易出现“响几秒就静音”。体验期间循环当前
    // 推荐音频，后端进入复测/结束状态时 refreshStatus 会主动 stop。
    audio.loop = true;
    if (oldAudio) {
      this.retiringAudio = oldAudio;
      // 等新音轨真正触发 onPlay 后才开始淡出旧曲。
      audio.volume = this.effectiveBowlVolume(0);
      this.pendingFade = () => {
        const started = Date.now();
        this.fadeRatio = 0;
        this.fadeTimer = setInterval(() => {
          const ratio = Math.min(1, (Date.now() - started) / 3000);
          this.fadeRatio = ratio;
          audio.volume = this.effectiveBowlVolume(ratio);
          oldAudio.volume = this.effectiveBowlVolume(1 - ratio);
          if (ratio >= 1) {
            clearInterval(this.fadeTimer); this.fadeTimer = null; this.fadeRatio = null;
            oldAudio.destroy(); this.retiringAudio = null;
          }
        }, 100);
      };
    }
    audio.src = src;
    if (this.visuals) this.visuals.watchBowl(audio, src);
    console.log('[songbo] bowl play', rec.audioId, audio.src);
    this.playing = false;
    audio.play();
    if (this.calibrationAudio) {
      const calibration = this.calibrationAudio;
      audio.onPlay(() => {
        if (this.calibrationAudio === calibration) this.stopCalibrationBowl();
      });
    }
    this.setData({
      trackTitle: rec.title || rec.audioTitle || this.data.trackTitle,
      debugText: `推荐颂钵：${rec.audioId}`
    });
    this.promptIfNotPlaying();
    } finally { this.switchingBowl = false; }
  },

  async startBackground() {
    if (this.backgroundStarted || !this.backgroundKind) return;
    if (this.backgroundAudio) { this.backgroundAudio.play(); this.backgroundStarted = true; return; }
    this.backgroundStarted = true;
    const generation = (this.backgroundGeneration || 0) + 1;
    this.backgroundGeneration = generation;
    try {
      const kinds = this.backgroundKind === 'mixed' ? ['nature', 'story']
        : this.backgroundKind === 'random'
          ? [['nature'], ['story'], ['nature', 'story']][Math.floor(Math.random() * 3)]
          : [this.backgroundKind];
      this.setData({ debugText: '正在下载完整背景音轨，颂钵继续播放…' });
      const audios = [];
      const owner = this;
      // 用户可能在第二条音轨下载完成前按下暂停。
      let paused = false;
      this.backgroundAudio = {
        play: () => { paused = false; audios.forEach(audio => audio.play()); },
        pause: () => { paused = true; audios.forEach(audio => audio.pause()); },
        setVolume: value => audios.forEach(audio => { audio.volume = owner.isMuted() ? 0 : value; }),
        stop: () => audios.forEach(audio => audio.stop()),
        destroy: () => audios.forEach(audio => audio.destroy())
      };
      const results = await Promise.allSettled(kinds.map(async kind => {
        const catalog = await api.companionCatalog(kind);
        const items = catalog.items || [];
        if (!items.length) throw new Error(`${kind === 'story' ? '故事声' : '自然声'}素材库为空`);
        // 自动抽取优先选择体积较小的完整素材，不截断、不循环短切片。
        const compact = items.filter(item => item.sizeBytes > 0 && item.sizeBytes <= 48 * 1024 * 1024);
        const pool = compact.length ? compact : items.slice().sort((a, b) => a.sizeBytes - b.sizeBytes).slice(0, 1);
        const item = pool[Math.floor(Math.random() * pool.length)];
        const index = item.index == null ? items.indexOf(item) : item.index;
        const src = await new Promise((resolve, reject) => wx.downloadFile({
          url: api.companionUrl(kind, index), timeout: 120000,
          success: res => res.statusCode === 200 ? resolve(res.tempFilePath) : reject(new Error(`背景声 HTTP ${res.statusCode}`)),
          fail: err => reject(new Error(err.errMsg || '背景声下载失败'))
        }));
        if (!this.pageActive || this.experienceEnded || generation !== this.backgroundGeneration) return null;
        const audio = wx.createInnerAudioContext();
        audio.__songboKind = kind;
        audio.loop = true;
        audio.volume = this.effectiveBackgroundVolume();
        audio.src = src;
        audio.onError(err => {
          console.warn('[songbo] background error', kind, err);
          wx.showToast({ title: `${kind === 'story' ? '故事声' : '自然声'}播放失败`, icon: 'none' });
        });
        audios.push(audio);
        if (!paused) audio.play();
        return { kind, item, src };
      }));
      if (generation !== this.backgroundGeneration) return;
      if (!this.pageActive || this.experienceEnded) { this.stopBackground(); return; }
      const tracks = results.filter(r => r.status === 'fulfilled' && r.value).map(r => r.value);
      if (results.some(r => r.status === 'rejected')) wx.showToast({ title: '部分背景声加载失败', icon: 'none' });
      if (!audios.length) { this.backgroundAudio = null; throw new Error('背景声未加载成功'); }
      this.setData({ debugText: `背景声：${tracks.map(track => track.item.title).join(' ＋ ')}` });
    } catch (error) {
      this.backgroundStarted = false;
      if (this.pageActive) {
        this.setData({ debugText: error.message });
        wx.showToast({ title: '背景声加载失败，颂钵继续播放', icon: 'none' });
      }
    }
  },

  stopBackground() {
    this.backgroundGeneration = (this.backgroundGeneration || 0) + 1;
    if (this.backgroundAudio) this.backgroundAudio.stop();
    this.backgroundStarted = false;
  },
  cancelCrossfade() {
    clearInterval(this.fadeTimer); this.fadeTimer = null;
    this.fadeRatio = null;
    this.pendingFade = null;
    if (this.retiringAudio) { this.retiringAudio.destroy(); this.retiringAudio = null; }
    if (this.audio) this.audio.volume = this.effectiveBowlVolume();
  },

  async startCalibrationBowl(rec) {
    if (this.calibrationAudio || this.calibrationLoading || !rec || !rec.audioId) return;
    this.calibrationLoading = true;
    const generation = (this.calibrationGeneration || 0) + 1;
    this.calibrationGeneration = generation;
    try {
      const src = await this.resolveAudioSrc(rec.audioId);
      if (!this.pageActive || this.experienceEnded || this.audioKind !== 'guide' || this.calibrationGeneration !== generation) return;
      const audio = wx.createInnerAudioContext();
      this.calibrationAudio = audio;
      audio.volume = this.calibrationVolume();
      audio.loop = true;
      audio.src = src;
      audio.onError(() => {
        if (this.calibrationAudio !== audio || !this.pageActive || this.experienceEnded) return;
        this.stopCalibrationBowl();
        this.startBaselineBowl(true);
        this.startBackground();
      });
      if (this.visuals) this.visuals.watchBowl(audio, src);
      audio.play();
      this.calibrationAudio = audio;
    } catch (error) {
      if (this.pageActive && !this.experienceEnded && this.calibrationGeneration === generation && this.audioKind === 'guide') {
        console.warn('[songbo] calibration download failed', error);
        this.startBaselineBowl(true);
      }
    } finally {
      this.calibrationLoading = false;
    }
  },

  stopCalibrationBowl() {
    this.calibrationGeneration = (this.calibrationGeneration || 0) + 1;
    if (this.calibrationAudio) {
      this.calibrationAudio.stop();
      this.calibrationAudio.destroy();
      this.calibrationAudio = null;
    }
  },

  async playNextSameType() {
    if (this.loadingNext || !this.isBowlRunning) return;
    const current = this.currentRecommendation || {};
    if (!current.emotion) {
      this.setData({ paused: true, statusText: '本段播放结束' });
      return;
    }
    this.loadingNext = true;
    try {
      if (!this.sameTypePlaylist || this.sameTypeEmotion !== current.emotion) {
        const data = await api.audioCatalog(current.emotion);
        this.sameTypeEmotion = current.emotion;
        this.sameTypePlaylist = (data.items || []).filter(item => !item.placeholder);
      }
      let choices = this.sameTypePlaylist.filter(item => item.id !== this.currentAudioId);
      // 优先完整音频，避免大量 4 秒样本造成频繁切换和“只播一小段”的感受。
      const fullLength = choices.filter(item => Number(item.durationSeconds || 0) >= 60);
      if (fullLength.length) choices = fullLength;
      if (!choices.length) choices = this.sameTypePlaylist;
      if (!choices.length) throw new Error('该类型暂无可续播音频');
      const next = choices[Math.floor(Math.random() * choices.length)];
      await this.playBowl({
        audioId: next.id,
        title: next.title,
        emotion: next.emotion
      });
    } catch (error) {
      this.setData({ paused: true, statusText: '续播失败，请点击播放重试' });
      wx.showToast({ title: error.message, icon: 'none' });
    } finally {
      this.loadingNext = false;
    }
  },

  showVolume(e) {
    const kind=e.currentTarget.dataset.kind;
    const opening=this.data.volumePanel!==kind;
    this.setData({volumePanel:opening?kind:''});
    clearTimeout(this.volumeHideTimer);
    if(opening)this.scheduleVolumeHide();
  },
  scheduleVolumeHide(){clearTimeout(this.volumeHideTimer);this.volumeHideTimer=setTimeout(()=>this.setData({volumePanel:''}),5000)},
  onVolumeChanging(e){const kind=e.currentTarget.dataset.kind;const value=Math.max(0,Math.min(1,Number(e.detail.value)/100));
    if(kind==='bowl'){this.bowlVolume=value;this.setData({bowlVolumePercent:Number(e.detail.value)});wx.setStorageSync('songbo_bowl_volume',value);if(this.audio)this.audio.volume=this.effectiveBowlVolume();if(this.calibrationAudio)this.calibrationAudio.volume=this.calibrationVolume()}
    else{this.backgroundVolume=value;this.setData({backgroundVolumePercent:Number(e.detail.value)});wx.setStorageSync('songbo_background_volume',value);if(this.backgroundAudio&&this.backgroundAudio.setVolume)this.backgroundAudio.setVolume(this.effectiveBackgroundVolume())}
    this.scheduleVolumeHide();
  },
  chooseOutput(e) {
    const output = e.currentTarget.dataset.value;
    app.globalData.session.output = output;
    this.setData({ output });
  },

  async toggle() {
    if (!this.sessionId && app.globalData.session.mode === 'generic') {
      const audio = this.ensureAudio();
      if (!this.data.paused) { audio.pause(); return; }
      if (!audio.src) {
        audio.src = await this.resolveAudioSrc(this.genericAudioId);
        this.audioKind = 'preview';
        audio.loop = false;
      }
      audio.play();
      return;
    }
    if (this.sessionId && ['baseline_collecting', 'steady'].includes(this.data.backendState)) {
      if (this.baselineGuideEnded) {
        const resume = this.data.paused;
        if (resume) {
          this.startBaselineBowl();
          if (this.backgroundAudio) this.backgroundAudio.play();
          else this.startBackground();
        } else {
          if (this.calibrationAudio) this.calibrationAudio.pause();
          if (this.backgroundAudio) this.backgroundAudio.pause();
        }
        this.setData({ paused: !resume });
        return;
      }
      if (this.audioKind === 'guide' && this.audio) {
        if (!this.data.paused) {
          this.audio.pause();
          if (this.calibrationAudio) this.calibrationAudio.pause();
          if (this.backgroundAudio) this.backgroundAudio.pause();
          this.setData({ paused: true });
          return;
        }
        this.audio.play();
        if (this.calibrationAudio) this.calibrationAudio.play();
        if (this.backgroundAudio) this.backgroundAudio.play();
        this.initialBaselineGuidePlaying = true;
        this.setData({ paused: false, statusText: '' });
        return;
      }
      if (!this.audio && ['simulated_device', 'real_device'].includes(this.dataMode)) {
        this.startInitialBaselineGuide();
        return;
      }
      if (this.calibrationAudio && !this.data.paused) {
        this.calibrationAudio.pause(); this.setData({ paused: true });
      } else this.startBaselineBowl();
      return;
    }
    // 通用试听模式：没有后端会话，直接播放卡片绑定的音频
    if (!this.sessionId) {
      if (this.experienceEnded) return;
      if (!this.genericAudioId) {
        wx.showToast({ title: '该声音暂未接入音频', icon: 'none' });
        return;
      }
      if (!this.data.paused) {
        this.stopQuestionnaireTimer();
        if (this.calibrationAudio) this.calibrationAudio.pause();
        if (this.audio) this.audio.pause();
        this.cancelCrossfade();
        if (this.backgroundAudio) this.backgroundAudio.pause();
        this.backgroundStarted = false;
        this.setData({ paused: true, statusText: '已暂停' });
        return;
      }
      const audio = this.ensureAudio();
      if (!audio.src) {
        // 问卷模式同样先播人声；其结束事件统一交给 finishVoiceGuide 衔接颂钵。
        this.currentRecommendation = {
          audioId: this.genericAudioId,
          title: this.data.trackTitle
        };
        this.audioKind = 'guide';
        audio.loop = false;
        audio.src = api.guideUrl((app.globalData.session || {}).guideId);
        if (this.visuals) this.visuals.watchBowl(audio, null);
        this.setData({ statusText: '' });
        this.startBaselineBowl(true);
      }
      if (this.audioKind === 'bowl') {
        audio.loop = true;
        this.startBackground();
      }
      this.playing = false;
      audio.play();
      if (this.calibrationAudio) this.calibrationAudio.play();
      this.startQuestionnaireTimer();
      this.promptIfNotPlaying();
      return;
    }
    // 后端已经结束声景、进入复测时不能再 resume；此前仍显示播放按钮会
    // 发送非法请求，出现“post_session 不允许操作 resume”的报错。
    if (['post_session', 'ended'].includes(this.data.backendState)) {
      wx.showToast({ title: '本次播放已完成，请点击结束体验进入复测', icon: 'none' });
      return;
    }
    if (!this.audio) { this.startRecommendedAudio(); return; }
    const guiding = this.audioKind === 'guide';
    if (this.data.paused) {
      // 直接在点击回调里 play，避免先 await 网络请求导致用户手势失效。
      this.playing = false;
      this.audio.play();
      if (this.backgroundAudio) this.backgroundAudio.play();
      if (this.calibrationAudio) this.calibrationAudio.play();
      this.setData({ statusText: guiding && this.sessionId ? '人声引导中…' : guiding ? '' : '正在恢复播放…' });
      this.promptIfNotPlaying();
      // 引导暂停/恢复只控制本端音频；resume 在后端表示“引导结束”，不能提前调用。
      if (!guiding) {
        api.intervention(this.sessionId, { action: 'resume' })
          .catch(error => wx.showToast({ title: error.message, icon: 'none' }));
      }
      return;
    }
    this.cancelCrossfade();
    this.audio.pause();
    if (this.backgroundAudio) this.backgroundAudio.pause();
    if (this.calibrationAudio) this.calibrationAudio.pause();
    if (!guiding) api.intervention(this.sessionId, { action: 'pause' }).catch(() => {});
    this.setData({ paused: true, statusText: guiding ? '人声引导已暂停' : '已暂停' });
  },

  finish() {
    wx.showModal({
      title: '结束体验',
      content: '确定要结束本次体验吗？结束后将记录本次感受。',
      confirmText: '结束',
      confirmColor: '#2864C7',
      cancelText: '继续体验',
      success: r => {
        if (r.confirm) this.endExperience();
      }
    });
  },

  async endExperience() {
        if (this.ending) return;
        this.ending = true;
        this.pageActive = false;
        clearTimeout(this.playTimer);
        this.stopBowlSwitch();
        clearTimeout(this.displayClockTimer);
        this.cancelCrossfade();
        if (this.audio) this.audio.stop();
        this.stopBackground(); this.stopQuestionnaireTimer(); this.stopCalibrationBowl();
        app.globalData.session.elapsedSeconds = this.dataMode === 'questionnaire'
          ? Math.floor((this.questionnaireElapsedMs || 0) / 1000)
          : Math.max(0, Number((app.globalData.session.backendStatus || {}).clock) || 0);
        this.isBowlRunning = false;
        this.stopPolling();
        if (this.sessionId) {
          try {
            const finalStatus = await api.intervention(this.sessionId, { action: 'stop', reason: '用户完成体验' });
            if (finalStatus.tensionTimeline) app.globalData.session.timeline = finalStatus.tensionTimeline;
            if (finalStatus.heartRateTimeline) app.globalData.session.heartRateTimeline = finalStatus.heartRateTimeline;
            if (finalStatus.clock != null) app.globalData.session.elapsedSeconds = Math.max(0, Number(finalStatus.clock) || 0);
          } catch (error) {
            // 尚未开始播放时后端不接受 stop，直接进入复测页关闭会话。
          }
        }
        wx.redirectTo({ url: '/pages/review/review', fail: () => {
          this.ending = false;
          wx.showToast({ title: '打开复盘失败，请重试', icon: 'none' });
        } });
  },

  async emergency() {
    this.stopBowlSwitch();
    clearTimeout(this.displayClockTimer);
    this.cancelCrossfade();
    if (this.audio) this.audio.stop();
        this.stopBackground(); this.stopCalibrationBowl();
    this.isBowlRunning = false;
    this.stopPolling();
    if (this.sessionId) {
      try {
        await api.intervention(this.sessionId, { action: 'stop', reason: '用户立即静音' });
      } catch (error) {
        // 未在播放中时忽略
      }
      try {
        await api.closeSession(this.sessionId);
      } catch (error) {
        // 会话已结束时忽略
      }
    }
    wx.showToast({ title: '已立即停止体验', icon: 'none' });
    setTimeout(() => wx.reLaunch({ url: '/pages/home/home' }), 500);
  }
};

