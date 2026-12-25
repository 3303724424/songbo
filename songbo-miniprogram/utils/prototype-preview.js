const { previewAudio } = require('./prototype-data');

// 纯本地短音频试听控制器：同一页面只保留一个 InnerAudioContext；隐藏/卸载时暂停或销毁。
function createPreviewController(onChange, onError, options) {
  let audio = null;
  let playingId = '';
  let limitTimer = null;
  const maxPlayMs = options && Number(options.maxPlayMs) > 0 ? Number(options.maxPlayMs) : 0;

  function emit() {
    if (typeof onChange === 'function') onChange({ playingId });
  }

  function clearTimer() {
    if (limitTimer) {
      clearTimeout(limitTimer);
      limitTimer = null;
    }
  }

  function ensureAudio() {
    if (audio) return audio;
    audio = wx.createInnerAudioContext();
    audio.src = previewAudio;
    audio.onEnded(() => {
      clearTimer();
      playingId = '';
      emit();
    });
    audio.onError(() => {
      clearTimer();
      playingId = '';
      emit();
      if (typeof onError === 'function') onError();
    });
    return audio;
  }

  function stop() {
    clearTimer();
    if (audio) {
      try { audio.stop(); } catch (error) { /* ignore */ }
    }
    playingId = '';
    emit();
  }

  function pause() {
    clearTimer();
    if (audio && playingId) {
      try { audio.pause(); } catch (error) { /* ignore */ }
    }
    playingId = '';
    emit();
  }

  function toggle(id, override) {
    if (!id) return false;
    const context = ensureAudio();
    if (playingId === id) {
      pause();
      return false;
    }
    clearTimer();
    try { context.stop(); } catch (error) { /* ignore */ }
    try { context.seek(0); } catch (error) { /* ignore */ }
    playingId = id;
    context.play();
    emit();
    const limit = Number(override && override.maxPlayMs) > 0 ? Number(override.maxPlayMs) : maxPlayMs;
    if (limit > 0) {
      limitTimer = setTimeout(() => {
        if (playingId === id) pause();
      }, limit);
    }
    return true;
  }

  function destroy() {
    clearTimer();
    if (audio) {
      try { audio.stop(); } catch (error) { /* ignore */ }
      try { audio.destroy(); } catch (error) { /* ignore */ }
      audio = null;
    }
    playingId = '';
    emit();
  }

  return { toggle, pause, stop, destroy };
}

module.exports = { createPreviewController };
