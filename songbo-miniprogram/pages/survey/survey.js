const app = getApp();
const api = require('../../utils/api');
const previewFactory = require('../../utils/prototype-preview');
const store = require('../../utils/prototype-store');
const survey = require('../../utils/prototype-survey');
const experienceFlow = require('../../utils/experience-flow');
const persistence = require('../../utils/prototype-persistence');

const { COPY, QUESTIONS, TOTAL_QUESTIONS } = survey;

function consumeEntryPreset() {
  const globalData = app && app.globalData;
  if (!globalData || !globalData.surveyPreset) return '';
  const preset = globalData.surveyPreset;
  delete globalData.surveyPreset;
  return preset;
}

function readViewportFit() {
  try {
    const info = typeof wx.getWindowInfo === 'function' ? wx.getWindowInfo() : (typeof wx.getSystemInfoSync === 'function' ? wx.getSystemInfoSync() : null);
    return survey.viewportFit(info);
  } catch (error) {
    return { fitScale: 1, typeScale: 1, panelRpx: 1040, viewportRpx: 1493 };
  }
}

Page({
  data: {
    copy: COPY,
    step: 0,
    kind: 'direction',
    question: QUESTIONS[0],
    selectedId: '',
    counter: 'Q1 / 8',
    progress: [],
    showProgress: true,
    chrome: {},
    durationOptions: [],
    selectedDurationId: '10',
    durationSummary: '',
    customOptions: survey.customOptions(),
    sheetMinutes: 5,
    showCustom: false,
    completed: null,
    playingId: '',
    fitScale: 1,
    typeScale: 1
  },

  onLoad(options) {
    this.setData(readViewportFit());
    this.preview = previewFactory.createPreview(this, { maxPlayMs: 4000 });
    this._pendingTimer = null;
    this._resumeAdvance = null;
    this._draft = null;

    const explicit = options && options.preset ? options.preset : '';
    const rawPreset = explicit || consumeEntryPreset();
    const directionId = survey.directionForPreset(rawPreset);
    const emotionId = survey.emotionIdForPreset(rawPreset);
    let draft = null;
    if (!directionId && !emotionId && !explicit) draft = survey.restoreDraft(store.surveyDraft());
    if (!draft) draft = survey.createDraft({ directionId, emotionId });
    this.render(draft, { showCustom: false });
  },

  onHide() {
    // 页面隐藏时撤销计时器；若隐藏前正在等“选中态→下一题”的短停留，回来时续上，
    // 避免来电或切后台让 Q2–Q8 停在有选中项却没有“下一题”按钮的状态。
    if (this._pendingTimer !== null && this._pendingTimer !== undefined) {
      this._resumeAdvance = this.data.step + 1;
    }
    this.cancelAdvance();
    if (this.preview) this.preview.pause();
  },

  onShow() {
    if (this._resumeAdvance !== null && this._resumeAdvance !== undefined && this._draft) {
      const nextStep = this._resumeAdvance;
      this._resumeAdvance = null;
      this.scheduleAdvance(nextStep);
    }
  },

  onUnload() {
    this._resumeAdvance = null;
    this.cancelAdvance();
    if (this.preview) this.preview.destroy();
  },

  chromeFor(draft, kind) {
    if (kind === 'direction') {
      let lead = draft.entryPreset ? COPY.hero.direction.presetLead : COPY.hero.direction.lead;
      const emotion = survey.EMOTION_PRESETS[draft.emotionId];
      if (draft.entryPreset && emotion) {
        const direction = survey.DIRECTION_BY_ID[draft.answers.Q1] || survey.DIRECTIONS[0];
        lead = `已带入「${emotion.tag}」的感受，已预选「${direction.label}」，可修改后继续。`;
      }
      return {
        title: COPY.header.survey,
        kicker: COPY.hero.kicker,
        heading: COPY.hero.direction.heading,
        lead
      };
    }
    if (kind === 'scale' || kind === 'discomfort') {
      return {
        title: COPY.header.survey,
        kicker: COPY.hero.kicker,
        heading: COPY.hero.feeling.heading,
        lead: COPY.hero.feeling.lead
      };
    }
    if (kind === 'sound') {
      return {
        title: COPY.header.survey,
        kicker: COPY.hero.kicker,
        heading: COPY.hero.sound.heading,
        lead: COPY.hero.sound.lead
      };
    }
    if (kind === 'duration') {
      return {
        title: COPY.header.duration,
        kicker: COPY.hero.duration.kicker,
        heading: COPY.hero.duration.heading,
        lead: COPY.hero.duration.lead
      };
    }
    return {
      title: COPY.header.complete,
      kicker: COPY.hero.complete.kicker,
      heading: COPY.hero.complete.heading,
      lead: COPY.hero.complete.lead
    };
  },

  viewModel(draft) {
    const step = draft.step;
    const question = survey.questionAt(step);
    const kind = question ? question.kind : step === 8 ? 'duration' : 'complete';
    const showProgress = step < TOTAL_QUESTIONS || step === 9;
    const activeCount = step === 9 ? TOTAL_QUESTIONS : Math.min(step + 1, TOTAL_QUESTIONS);
    const progress = [];
    for (let index = 0; index < TOTAL_QUESTIONS; index += 1) {
      progress.push({ index, active: index < activeCount });
    }
    const model = {
      copy: COPY,
      step,
      kind,
      question,
      // OpenPencil 26:474 的 Q7 默认高亮首项“没有”；这里只预选展示，用户仍可改选并保存真实选择。
      selectedId: question ? draft.answers[question.id] || (question.id === 'Q7' ? 'none' : '') : '',
      counter: question ? `${question.id} / ${TOTAL_QUESTIONS}` : '',
      progress,
      showProgress,
      chrome: this.chromeFor(draft, kind),
      durationOptions: survey.durationOptionsFor(draft.selectedDurationId),
      selectedDurationId: draft.selectedDurationId,
      isCustomSelected: survey.isCustomDurationId(draft.selectedDurationId),
      durationSummary: survey.durationSummary(draft.selectedDurationId, draft.customMinutes),
      customOptions: survey.customOptions(),
      sheetMinutes: survey.sheetInitialMinutes(draft),
      completed: step === 9 ? survey.buildCompletion(draft) : null
    };
    return model;
  },

  render(draft, extra) {
    this._draft = survey.clone(draft);
    const next = Object.assign(this.viewModel(draft), extra || {});
    this.setData(next);
    store.saveSurveyDraft(this._draft);
    return next;
  },

  cancelAdvance() {
    if (this._pendingTimer !== null && this._pendingTimer !== undefined) clearTimeout(this._pendingTimer);
    this._pendingTimer = null;
  },

  scheduleAdvance(nextStep) {
    this.cancelAdvance();
    this._pendingTimer = setTimeout(() => {
      this._pendingTimer = null;
      if (this.data.step !== nextStep - 1) return;
      const draft = survey.clone(this._draft);
      draft.step = nextStep;
      draft.status = 'in_progress';
      this.render(draft);
    }, survey.ADVANCE_DELAY_MS);
  },

  choose(e) {
    const question = this.data.question;
    const id = e && e.currentTarget && e.currentTarget.dataset ? e.currentTarget.dataset.id : '';
    if (!question || !survey.isValidAnswer(question, id)) return;

    // 保留旧原型的题目与选项外观，但不把“明显不适”继续送入试听、方案或体验记录。
    if (question.id === 'Q7' && id === 'unwell') {
      this.cancelAdvance();
      if (this.preview) this.preview.pause();
      wx.showModal({
        title: '先停一下，照顾好自己',
        content: '你选择了“明显不适，不想继续”。本次不会进行听感试听、不会生成方案，也不会保存为体验。请先停止聆听，到安静通风处休息；如果不适持续、加重或伴有其他身体不适，请及时寻求专业医疗帮助。',
        confirmText: '重新选择',
        showCancel: false
      });
      return;
    }

    const wasAdvancing = this._pendingTimer !== null && this._pendingTimer !== undefined;
    const hadAnswer = Object.prototype.hasOwnProperty.call(this._draft.answers, question.id);
    this.cancelAdvance();
    if (this.preview) this.preview.pause();

    const draft = survey.clone(this._draft);
    draft.answers[question.id] = id;
    draft.status = 'in_progress';

    if (question.id === 'Q1') {
      // 首页带入或返回修改时保留可编辑态，由“下一题”确认；首次手工选择按原型短高亮后自动跳转。
      const autoAdvance = wasAdvancing || (!draft.entryPreset && !hadAnswer);
      this.render(draft);
      if (autoAdvance) this.scheduleAdvance(1);
      return;
    }

    this.render(draft);
    this.scheduleAdvance(this.data.step + 1);
  },

  nextDirection() {
    if (!this.data.selectedId) {
      wx.showToast({ title: COPY.toast.chooseDirection, icon: 'none' });
      return;
    }
    this.cancelAdvance();
    if (this.preview) this.preview.pause();
    this.goToStep(1);
  },

  goToStep(step) {
    const draft = survey.clone(this._draft);
    draft.step = step;
    draft.status = 'in_progress';
    this.render(draft);
  },

  goHome() {
    this.cancelAdvance();
    if (this.preview) this.preview.pause();
    const pages = typeof getCurrentPages === 'function' ? getCurrentPages() : [];
    if (pages.length > 1 && wx.navigateBack) wx.navigateBack({ delta: 1 });
    else wx.switchTab({ url: '/pages/home/home' });
  },

  back() {
    if (this.data.showCustom) {
      this.closeCustom();
      return;
    }
    this.cancelAdvance();
    if (this.preview) this.preview.pause();
    if (this.data.step === 0) {
      this.goHome();
      return;
    }
    this.goToStep(this.data.step - 1);
  },

  previewTone(e) {
    if (this.data.step !== 7) return;
    const id = e && e.currentTarget && e.currentTarget.dataset ? e.currentTarget.dataset.id : '';
    const question = QUESTIONS[7];
    if (!survey.isValidAnswer(question, id)) return;
    this.preview.toggle(`q8-${id}`, id === 'nature' ? { src: '/assets/audio/nature-stream.mp3' } : undefined);
  },

  selectDuration(e) {
    if (this.data.step !== 8) return;
    const id = e && e.currentTarget && e.currentTarget.dataset ? e.currentTarget.dataset.id : '';
    if (!survey.isPresetDuration(id)) return;
    const draft = survey.clone(this._draft);
    draft.selectedDurationId = id;
    draft.status = 'in_progress';
    this.render(draft);
  },

  openCustom() {
    if (this.data.step !== 8) return;
    this.setData({ showCustom: true, sheetMinutes: survey.sheetInitialMinutes(this._draft) });
  },

  closeCustom() {
    this.setData({ showCustom: false });
  },

  selectSheetPreset(e) {
    const minutes = Number(e && e.currentTarget && e.currentTarget.dataset ? e.currentTarget.dataset.minutes : 0);
    if (!survey.CUSTOM_PRESETS.includes(minutes)) return;
    this.setData({ sheetMinutes: minutes });
  },

  confirmCustom() {
    const minutes = Number(this.data.sheetMinutes);
    if (!survey.CUSTOM_PRESETS.includes(minutes)) return;
    const draft = survey.clone(this._draft);
    draft.selectedDurationId = `custom-${minutes}`;
    draft.customMinutes = minutes;
    draft.status = 'in_progress';
    this.render(draft);
    this.setData({ showCustom: false });
  },

  async confirmDuration() {
    if (this._submitting || this.data.step !== 8 || !survey.isComplete(this._draft)) return;
    this.cancelAdvance();
    if (this.preview) this.preview.pause();
    const draft = survey.clone(this._draft);
    draft.status = 'completed';
    draft.step = 9;
    draft.completedAt = Date.now();
    const completion = survey.buildCompletion(draft);
    const legacy = survey.toLegacyState(draft, completion);
    this.applyLegacyState(legacy, draft);
    app.globalData.initialRecommendation = null;
    this._submitting = true;
    wx.showLoading({ title: '正在生成方案', mask: true });
    try {
      // 后端据此准备后续方案所需推荐；完成页仍按原型展示固定样稿文案。
      await experienceFlow.initialPlan(app);
      this.render(draft, { showCustom: false });
    } catch (error) {
      draft.step = 8;
      draft.status = 'in_progress';
      this.render(draft);
      wx.showModal({ title: '方案生成失败', content: `${error.message}。请确认后端已运行，然后重试。`, showCancel: false });
    } finally { this._submitting = false; wx.hideLoading(); }
  },

  applyLegacyState(legacy, draft) {
    const globalData = app && app.globalData;
    if (!globalData) return;
    const prototype = {
      version: survey.VERSION,
      status: 'completed',
      answers: survey.clone(draft.answers),
      durationId: draft.selectedDurationId,
      durationMinutes: survey.selectedMinutes(draft),
      emotionId: draft.emotionId || '',
      completedAt: draft.completedAt
    };
    globalData.survey = Object.assign({}, globalData.survey || {}, legacy.survey, { prototype });
    globalData.preferences = Object.assign({}, globalData.preferences || {}, legacy.preferences, {
      prototype,
      duration: legacy.preferences.duration,
      durationId: draft.selectedDurationId,
      durationMinutes: prototype.durationMinutes,
      emotionId: draft.emotionId || ''
    });
    globalData.session = Object.assign({}, globalData.session || {}, legacy.session);
    if (draft.emotionId) globalData.emotionPreset = draft.emotionId;
    const existingPlan = globalData.plan || {};
    const plan = { ...existingPlan, guideId: existingPlan.guideId || 'morning',
      durationMinutes: prototype.durationMinutes, durationText: legacy.preferences.duration,
      durationId: draft.selectedDurationId, emotionId: draft.emotionId || '' };
    globalData.plan = plan;
    persistence.savePreferences(globalData.preferences);
    persistence.savePlan(plan);
  },

  toggleMatchPreview() {
    if (this.data.step !== 9) return;
    const plan = app.globalData.initialRecommendation || {};
    const id = plan.audioId || plan.trackId;
    if (id) this.preview.toggle('match', { src: api.audioUrl(id) });
  },

  openPlan() {
    wx.navigateTo({ url: '/pages/plan/plan' });
  },

  openDevices() {
    wx.navigateTo({ url: '/pages/devices/devices' });
  },

  noop() {}
});
