const { previewAudio, audioForPreviewId } = require('./prototype-data');

// 纯本地短音频试听控制器：同一页面只保留一个 InnerAudioContext；隐藏/卸载时暂停或销毁。
// 试听 id 映射到各自本地片段（缺失时回退默认音），初始化/播放异常只回调 onError，不向页面抛出。
function createPreviewController(onChange, onError, options) {
  let audio = null;
  let playingId = '';
  let currentSrc = '';
  let limitTimer = null;
  let errorReported = false;
  const maxPlayMs = options && Number(options.maxPlayMs) > 0 ? Number(options.maxPlayMs) : 0;
  const schedule = options && typeof options.setTimeoutFn === 'function' ? options.setTimeoutFn : setTimeout;
  const unschedule = options && typeof options.clearTimeoutFn === 'function' ? options.clearTimeoutFn : clearTimeout;

  function emit() {
    if (typeof onChange === 'function') onChange({ playingId, src: currentSrc });
  }

  function reportError(error) {
    clearTimer();
    playingId = '';
    emit();
    if (!errorReported && typeof onError === 'function') {
      errorReported = true;
      onError(error);
      setTimeout(() => { errorReported = false; }, 0);
    }
  }

  function clearTimer() {
    if (limitTimer) {
      unschedule(limitTimer);
      limitTimer = null;
    }
  }

  function resolveSrc(id, override) {
    if (override && typeof override.src === 'string' && override.src) return override.src;
    return audioForPreviewId(id) || previewAudio;
  }

  function ensureAudio(src) {
    if (audio) {
      if (currentSrc !== src) {
        currentSrc = src;
        try { audio.src = src; } catch (error) { return null; }
      }
      return audio;
    }
    if (typeof wx === 'undefined' || typeof wx.createInnerAudioContext !== 'function') return null;
    try {
      const context = wx.createInnerAudioContext();
      context.src = src;
      currentSrc = src;
      if (typeof context.onEnded === 'function') {
        context.onEnded(() => {
          clearTimer();
          playingId = '';
          emit();
        });
      }
      if (typeof context.onError === 'function') {
        context.onError((error) => reportError(error));
      }
      audio = context;
      return audio;
    } catch (error) {
      return null;
    }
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
    const changed = Boolean(playingId);
    playingId = '';
    if (changed) emit();
  }

  function toggle(id, override) {
    if (!id) return false;
    if (playingId === id) {
      pause();
      return false;
    }
    clearTimer();
    const src = resolveSrc(id, override);
    const context = ensureAudio(src);
    if (!context) {
      reportError(new Error('AUDIO_INIT_FAIL'));
      return false;
    }
    try {
      if (typeof context.stop === 'function') context.stop();
      if (typeof context.seek === 'function') context.seek(0);
      playingId = id;
      currentSrc = src;
      context.play();
    } catch (error) {
      reportError(error);
      return false;
    }
    emit();
    const limit = Number(override && override.maxPlayMs) > 0 ? Number(override.maxPlayMs) : maxPlayMs;
    if (limit > 0) {
      limitTimer = schedule(() => {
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
    currentSrc = '';
    playingId = '';
    emit();
  }

  function getSrc() { return currentSrc; }

  return { toggle, pause, stop, destroy, getSrc };
}

// 兼容从旧原型转换迁入的 Batch 2 试听调用方式：createPreview(page, { maxPlayMs })。
function createPreview(page, options) {
  const controller = createPreviewController(
    ({ playingId }) => {
      if (page && typeof page.setData === 'function' && page.data && page.data.playingId !== playingId) {
        page.setData({ playingId });
      }
    },
    () => {
      if (typeof wx !== 'undefined' && typeof wx.showToast === 'function') {
        wx.showToast({ title: '试听暂不可用，请稍后重试', icon: 'none' });
      }
    },
    options
  );
  return {
    toggle(id, override) { return controller.toggle(id, override); },
    pause: controller.pause,
    destroy: controller.destroy
  };
}

module.exports = { createPreviewController, createPreview };
