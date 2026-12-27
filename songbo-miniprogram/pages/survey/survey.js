const app = getApp();
const previewFactory = require('../../utils/prototype-preview');
const store = require('../../utils/prototype-store');
const survey = require('../../utils/prototype-survey');
const experienceFlow = require('../../utils/experience-flow');

const { COPY, QUESTIONS, TOTAL_QUESTIONS } = survey;

function consumeEntryPreset() {
  const globalData = app && app.globalData;
  if (!globalData || !globalData.surveyPreset) return '';
  const preset = globalData.surveyPreset;
  delete globalData.surveyPreset;
  return preset;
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
    playingId: ''
  },

  onLoad(options) {
    this.preview = previewFactory.createPreview(this, { maxPlayMs: 4000 });
    this._pendingTimer = null;
    this._resumeAdvance = null;
    this._draft = null;

    const explicit = options && options.preset ? options.preset : '';
    const rawPreset = explicit || consumeEntryPreset();
    const directionId = survey.directionForPreset(rawPreset);
    let draft = null;
    if (!directionId && !explicit) draft = survey.restoreDraft(store.surveyDraft());
    if (!draft) draft = survey.createDraft({ directionId });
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
      return {
        title: COPY.header.survey,
        kicker: COPY.hero.kicker,
        heading: COPY.hero.direction.heading,
        lead: draft.entryPreset ? COPY.hero.direction.presetLead : COPY.hero.direction.lead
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
      selectedId: question ? draft.answers[question.id] || '' : '',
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

  backHome() {
    this.cancelAdvance();
    if (this.preview) this.preview.pause();
    wx.switchTab({ url: '/pages/home/home' });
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
    this.preview.toggle(`q8-${id}`);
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
    if (this.data.step !== 8 || !survey.isComplete(this._draft)) return;
    this.cancelAdvance();
    if (this.preview) this.preview.pause();
    const draft = survey.clone(this._draft);
    draft.status = 'completed';
    draft.step = 9;
    draft.completedAt = Date.now();
    const completion = survey.buildCompletion(draft);
    const legacy = survey.toLegacyState(draft, completion);
    this.applyLegacyState(legacy, draft);
    wx.showLoading({ title: '正在生成方案' });
    try {
      const plan = await experienceFlow.initialPlan(app);
      this.render(draft, { showCustom: false, completed: {
        ...completion,
        cardTitle: plan.title || plan.trackTitle || '个性化定制颂钵',
        meta: `${completion.minutes} 分钟 · 根据问卷推荐`,
        feedback: plan.reason || '已根据本次问卷生成颂钵方案'
      } });
    } catch (error) {
      draft.step = 8;
      draft.status = 'in_progress';
      this.render(draft);
      wx.showModal({ title: '方案生成失败', content: `${error.message}。请确认后端已运行，然后重试。`, showCancel: false });
    } finally { wx.hideLoading(); }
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
      completedAt: draft.completedAt
    };
    globalData.survey = Object.assign({}, globalData.survey || {}, legacy.survey, { prototype });
    globalData.preferences = Object.assign({}, globalData.preferences || {}, legacy.preferences, { prototype });
    globalData.session = Object.assign({}, globalData.session || {}, legacy.session);
  },

  toggleMatchPreview() {
    if (this.data.step !== 9) return;
    this.preview.toggle('match');
  },

  openPlan() {
    wx.navigateTo({ url: '/pages/plan/plan' });
  },

  openDevices() {
    wx.navigateTo({ url: '/pages/devices/devices' });
  },

  noop() {}
});
