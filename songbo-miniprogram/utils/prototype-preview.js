const { previewAudio } = require('./prototype-data');

// 纯本地短音频试听控制器：同一页面只保留一个 InnerAudioContext；隐藏/卸载时暂停或销毁。
function createPreviewController(onChange, onError, options) {
  let audio = null;
  let playingId = '';
  let limitTimer = null;
  const maxPlayMs = options && Number(options.maxPlayMs) > 0 ? Number(options.maxPlayMs) : 0;
  const schedule = options && typeof options.setTimeoutFn === 'function' ? options.setTimeoutFn : setTimeout;
  const unschedule = options && typeof options.clearTimeoutFn === 'function' ? options.clearTimeoutFn : clearTimeout;

  function emit() {
    if (typeof onChange === 'function') onChange({ playingId });
  }

  function clearTimer() {
    if (limitTimer) {
      unschedule(limitTimer);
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
    playingId = '';
    emit();
  }

  return { toggle, pause, stop, destroy };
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
    toggle(id) { return controller.toggle(id); },
    pause: controller.pause,
    destroy: controller.destroy
  };
}

module.exports = { createPreviewController, createPreview };
