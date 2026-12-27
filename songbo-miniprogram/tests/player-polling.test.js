// Run: node songbo-miniprogram/tests/player-polling.test.js
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

function fixture(api, wxOverrides = {}) {
  let definition;
  let scheduled = 0;
  const app = { globalData: { session: {} } };
  const module = { exports: {} };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../utils/backend-player-controller.js'), 'utf8'), {
    getApp: () => app, require: request => request === './api' ? api : class PlayerVisuals {}, module,
    wx: { showToast() {}, ...wxOverrides }, console,
    setTimeout: () => { scheduled++; return scheduled; }, clearTimeout() {},
    setInterval: () => { throw new Error('Overlapping interval polling is forbidden'); }, clearInterval() {}
  });
  definition = module.exports;
  const page = Object.assign({}, definition, {
    data: Object.assign({}, definition.data), pageActive: true, sessionId: 'test',
    setData(values) { Object.assign(this.data, values); }
  });
  return { page, scheduled: () => scheduled };
}

(async () => {
  let calls = 0;
  let release;
  const f = fixture({ getSession: () => { calls++; return new Promise(resolve => { release = resolve; }); } });
  const pending = f.page.refreshStatus();
  await f.page.refreshStatus();
  assert.equal(calls, 1, 'Only one status request may be in flight');
  f.page.pageActive = false;
  release({ state: 'steady' });
  await pending;
  assert.equal(f.scheduled(), 0, 'Hidden page must not restart polling');

  let starts = 0;
  const g = fixture({ getSession: async () => ({ state: 'relaxation_suggested' }) });
  g.page.startRecommendedAudio = () => { starts++; };
  await g.page.refreshStatus();
  await g.page.refreshStatus();
  assert.equal(starts, 1, 'An unsuccessful auto-start must wait for a user retry');
  assert.equal(g.scheduled(), 2, 'Status checks must be delayed rather than recursive');

  // In simulation the backend returns an empty PPG-only window. The chart
  // and the BPM number must still use the session's simulated samples.
  const simulatedSamples = [{ at: 207, bpm: 124 }, { at: 208, bpm: 126 }];
  const realSamples = [{ at: 207, bpm: 73 }, { at: 208, bpm: 74 }];
  for (const [dataMode, live, expected, label] of [
    ['simulated_device', [], simulatedSamples, '模拟心率'],
    ['real_device', realSamples, realSamples, ''],
    ['real_device', [], [], '等待手环心率']
  ]) {
    const h = fixture({ getSession: async () => ({
      state: 'intervention_running', dataMode, clock: 208,
      liveHeartRateTimeline: live, heartRateTimeline: simulatedSamples
    }) });
    let plotted;
    h.page.visuals = { setHeart: samples => { plotted = samples; } };
    await h.page.refreshStatus();
    assert.strictEqual(plotted, expected === simulatedSamples ? expected : live);
    assert.equal(h.page.data.heartRate, expected.length ? expected.at(-1).bpm : '--');
    assert.equal(h.page.data.heartSignalText, label);
  }

  const q = fixture({ guideUrl: () => 'http://localhost/api/audio/guide' });
  q.page.sessionId = null;
  q.page.genericAudioId = 'bowl-1';
  const audio = { src: '', play() {} };
  q.page.ensureAudio = () => audio;
  q.page.startCalibrationBowl = () => {};
  q.page.startBaselineBowl = () => {};
  q.page.stopCalibrationBowl = () => {};
  q.page.promptIfNotPlaying = () => {};
  let bowlStarts = 0;
  let timerStarts = 0;
  q.page.playBowl = async rec => { assert.equal(rec.audioId, 'bowl-1'); bowlStarts++; q.page.audioKind = 'bowl'; };
  q.page.startQuestionnaireTimer = () => { timerStarts++; };
  await q.page.toggle();
  assert.equal(q.page.audioKind, 'guide', 'Questionnaire playback must begin with the voice guide');
  assert.equal(audio.loop, false, 'Voice guide must play once');
  assert.equal(bowlStarts, 0, 'Formal bowl playback must wait for the guide');
  assert.equal(timerStarts, 1, 'Total experience time includes the guide');
  await q.page.finishVoiceGuide();
  await q.page.finishVoiceGuide();
  assert.equal(bowlStarts, 1, 'Guide completion must start the bowl exactly once');
  assert.equal(timerStarts, 2); // mock does not create the real idempotent timer
  let created = 0;
  let finishDownload;
  const race = fixture({}, { createInnerAudioContext() { created++; return {}; } });
  race.page.audioKind = 'guide';
  race.page.resolveAudioSrc = () => new Promise(resolve => { finishDownload = resolve; });
  const calibration = race.page.startCalibrationBowl({ audioId: 'bowl-1' });
  race.page.stopCalibrationBowl();
  race.page.audioKind = 'bowl';
  finishDownload('temp.wav');
  await calibration;
  assert.equal(created, 0, 'Late calibration download must not create an orphan audio track');
  console.log('PASS: late calibration cancellation');
  const switcher = fixture({});
  const oldTrack = { volume: 1, destroyed: false, destroy() { this.destroyed = true; } };
  switcher.page.audio = oldTrack;
  switcher.page.audioKind = 'bowl';
  switcher.page.currentAudioId = 'old';
  switcher.page.isBowlRunning = true;
  let downloadNew;
  switcher.page.resolveAudioSrc = () => new Promise(resolve => { downloadNew = resolve; });
  const nextTrack = { play() {}, volume: 1 };
  switcher.page.ensureAudio = () => { switcher.page.audio = nextTrack; return nextTrack; };
  switcher.page.startBackground = () => {};
  switcher.page.promptIfNotPlaying = () => {};
  const switching = switcher.page.playBowl({ audioId: 'new' });
  assert.equal(switcher.page.audio, oldTrack, 'Old track must remain during download');
  downloadNew('new.wav');
  await switching;
  assert.equal(oldTrack.destroyed, false, 'Old track must remain until new track plays');
  assert.equal(oldTrack.volume, 1);
  assert.equal(nextTrack.volume, 0);
  assert.equal(typeof switcher.page.pendingFade, 'function');
  console.log('PASS: old track preserved during loading and until new playback');

  const listeners = {};
  const transition = fixture({}, {
    createInnerAudioContext() {
      const audio = {};
      for (const event of ['Canplay', 'Play', 'Pause', 'Waiting', 'Ended', 'Error', 'TimeUpdate']) {
        audio['on' + event] = listener => { listeners[event] = listener; };
      }
      return audio;
    }
  });
  transition.page.isCustomized = true;
  transition.page.audioKind = 'bowl';
  transition.page.startBackground = () => {};
  transition.page.ensureAudio();
  transition.page.currentAudioId = 'first';
  listeners.Play();
  assert.equal(transition.page.data.bowlSwitching, false, 'First bowl begins without a switch');
  transition.page.currentAudioId = 'different';
  assert.equal(transition.page.data.bowlSwitching, false, 'Choosing a bowl is not playback');
  listeners.Play();
  assert.equal(transition.page.data.bowlSwitching, true, 'The new bowl triggers its visual on playback');
  const scheduledSwitches = transition.scheduled();
  listeners.Play();
  assert.equal(transition.scheduled(), scheduledSwitches, 'Replay of the current bowl must not retrigger the visual');
  listeners.Pause();
  assert.equal(transition.page.data.bowlSwitching, false, 'Pausing clears the transition visual');

  const backgroundTracks = [];
  let downloads = 0;
  const mixed = fixture({
    companionCatalog: async kind => ({ items: [{ index: 0, title: kind, sizeBytes: 1000 }] }),
    companionUrl: kind => `http://localhost/${kind}`
  }, {
    downloadFile(options) { downloads++; options.success({ statusCode: 200, tempFilePath: `local-${downloads}.mp3` }); },
    createInnerAudioContext() {
      const track = { plays: 0, stops: 0, play() { this.plays++; }, pause() {}, stop() { this.stops++; }, destroy() {}, onError() {} };
      backgroundTracks.push(track); return track;
    }
  });
  mixed.page.backgroundKind = 'mixed';
  mixed.page.backgroundVolume = 0.22;
  await mixed.page.startBackground();
  assert.equal(backgroundTracks.length, 2, 'Mixed mode must create nature and story tracks');
  assert.equal(downloads, 2);
  assert.ok(backgroundTracks.every(track => track.src.startsWith('local-') && track.plays === 1));
  await mixed.page.startBackground();
  assert.equal(downloads, 2, 'Repeated bowl starts must not restart background downloads');
  assert.ok(backgroundTracks.every(track => track.plays === 1 && track.stops === 0));
  mixed.page.stopBackground();
  assert.ok(backgroundTracks.every(track => track.stops === 1));
  console.log('PASS: complete local nature/story tracks start once and stop together');
  let baselineTrack;
  const baseline = fixture({}, { createInnerAudioContext() {
    baselineTrack = { onPlay(fn) { this.didPlay = fn; }, onEnded(fn) { this.ended = fn; }, onError() {}, play() { this.didPlay(); }, stop() {}, destroy() { this.destroyed = true; } };
    return baselineTrack;
  }});
  baseline.page.startBaselineBowl();
  assert.equal(baselineTrack.src, '/assets/singing-bowl-preview.wav');
  assert.equal(baselineTrack.loop, true);
  assert.equal(baseline.page.data.paused, false);
  baseline.page.stopCalibrationBowl();
  assert.equal(baselineTrack.destroyed, true, 'Baseline audio must be released before the guide');
  console.log('PASS: baseline bowl starts and is released for the guide');
  console.log('PASS: questionnaire guide precedes bowl and listening timer');
  console.log('PASS: single-flight polling, lifecycle cancellation, bounded auto-start');
})().catch(error => { console.error(error); process.exitCode = 1; });
