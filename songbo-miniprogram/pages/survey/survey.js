const app = getApp();
const scale = ['完全不符合', '不太符合', '一般', '比较符合', '非常符合'].map((text, i) => ({ code: 'ABCDE'[i], text: `${'ABCDE'[i]}. ${text}` }));
const questions = [
  { id: 'Q1', title: 'Q1.  此刻打开声音，您最想要哪一种陪伴？（单选）', options: [
    { code: 'A', text: 'A.  心情不错，随便听听今天的专属声音' }, { code: 'B', text: 'B.  给大脑留点白，静心放空一会儿' }, { code: 'C', text: 'C.  沉淀一下思绪，更专注地做手头的事' }, { code: 'D', text: 'D.  卸下忙碌的节奏，让身心慢慢舒缓' }, { code: 'E', text: 'E.  轻轻蓄个电，找回松弛轻盈的状态' }, { code: 'F', text: 'F.  告别白天喧嚣，安稳迎接好眠' }] },
  { id: 'Q2', title: 'Q2.  近期常态与此刻感受：喜欢利落推进、舒展开阔的感觉；久坐后爱伸个大懒腰、吹吹风，有想法就想马上动起来。（单选）', options: scale },
  { id: 'Q3', title: 'Q3.  近期常态与此刻感受：反应敏锐、热情明亮，容易被新鲜有趣的事点亮；哪怕安静坐着，脑海里也常有跳跃的灵感。（单选）', options: scale },
  { id: 'Q4', title: 'Q4.  近期常态与此刻感受：做事周全踏实，习惯把前因后果理顺；喜欢温暖安稳的节奏，吃饱饭后总想慢下来小憩一会儿。（单选）', options: scale },
  { id: 'Q5', title: 'Q5.  近期常态与此刻感受：很在意环境的整洁和分寸感，喜欢把空间与思绪归置利落；容易被细腻、清透、有留白感的事物触动。（单选）', options: scale },
  { id: 'Q6', title: 'Q6.  近期常态与此刻感受：享受独处和留余地，习惯先安静观察、蓄好力再出发；偏爱深邃沉静、有包裹感的安全氛围。（单选）', options: scale },
  { id: 'Q7', title: 'Q7.  如果用画面形容您此刻的内在能量，更接近哪一种？（单选）', options: [
    { code: 'A', text: 'A.  正盛·偏外放：脑子转得快、能量挺足，想把节奏慢慢收稳下来' }, { code: 'B', text: 'B.  平缓·刚刚好：不紧不慢、挺自在，想顺着当下状态或时令听听' }, { code: 'C', text: 'C.  微蓄·偏内收：忙了一阵略感倦意，想被温和地托住、轻轻充电' }] },
  { id: 'Q8', title: 'Q8.  您今天更想听见哪种颂钵声音质地？（单选）', options: [
    { code: 'A', text: 'A.  低沉浑厚：慢慢漾开的深层共振，适合放空与安眠' }, { code: 'B', text: 'B.  清脆空灵：透亮绵长的泛音，适合净心与轻盈提神' }, { code: 'C', text: 'C.  自然融音：颂钵搭配轻柔的雨声、溪流或微风声' }] }
];
const goals = { A: '放松安定', B: '冥想', C: '恢复专注', D: '放松安定', E: '放松安定', F: '准备入睡' };
Page({
  data: { showNotice: true, index: 0, current: questions[0], selected: '', answers: {}, duration: '10 分钟', durations: ['3 分钟', '10 分钟', '20 分钟', '40 分钟'], customMinutes: 15, showDurationPicker: false },
  onShow() { wx.hideTabBar(); }, startSurvey() { this.setData({ showNotice: false }); }, stopTap() {},
  choose(e) { const code = e.currentTarget.dataset.code; const answers = { ...this.data.answers, [questions[this.data.index].id]: code }; this.setData({ answers, selected: code }); },
  next() { if (this.data.index < 8 && !this.data.selected) { wx.showToast({ title: '请选择一项', icon: 'none' }); return; } if (this.data.index < 8) { const index = this.data.index + 1; this.setData({ index, current: questions[index] || null, selected: questions[index] ? (this.data.answers[questions[index].id] || '') : '' }); return; } const answers = this.data.answers; app.globalData.survey = { answers, event: '没有补充', discomfort: '没有' }; app.globalData.preferences = { ...app.globalData.preferences, goal: goals[answers.Q1], duration: this.data.duration, sound: answers.Q8 === 'B' ? '节奏更清晰' : '轻柔、留白多' }; app.globalData.session.beforeLevel = null; app.globalData.session.mode = 'bowl'; wx.navigateTo({ url: '/pages/devices/devices' }); },
  back() { if (this.data.index === 0) { wx.navigateBack(); return; } const index = this.data.index - 1; this.setData({ index, current: questions[index], selected: this.data.answers[questions[index].id] || '' }); },
  selectDuration(e) { this.setData({ duration: e.currentTarget.dataset.value }); }, openDurationPicker() { this.setData({ showDurationPicker: true }); }, closeDurationPicker() { this.setData({ showDurationPicker: false }); },
  customMinuteChange(e) { this.setData({ customMinutes: Number(e.detail.value) }); }, confirmCustomDuration() { this.setData({ duration: `${this.data.customMinutes} 分钟`, showDurationPicker: false }); }
});
