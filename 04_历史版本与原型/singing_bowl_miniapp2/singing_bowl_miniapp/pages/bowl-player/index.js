// 将有使用权限的颂钵录音放入 assets/singing-bowl.mp3 后即可播放。
// 更换为在线地址时，需在微信小程序后台配置对应的合法域名。
const AUDIO_SRC = '/assets/singing-bowl.mp3';
const formatTime = (seconds) => {
  const n = Math.max(0, Math.floor(Number(seconds) || 0));
  return `${Math.floor(n / 60).toString().padStart(2, '0')}:${(n % 60).toString().padStart(2, '0')}`;
};

Page({
  data: {
    isPlaying: false,
    muted: false,
    audioReady: false,
    currentTime: 0,
    duration: 0,
    currentLabel: '00:00',
    durationLabel: '00:00'
  },
  onLoad() {
    const audio = wx.createInnerAudioContext();
    this.audio = audio;
    audio.src = AUDIO_SRC;
    audio.loop = true;
    audio.obeyMuteSwitch = true;
    audio.onCanplay(() => {
      this.setData({audioReady:true});
      // 部分基础库需要稍后才能读到 duration；onTimeUpdate 同样会更新。
      setTimeout(() => this.updateDuration(), 250);
    });
    audio.onTimeUpdate(() => {
      this.updateDuration();
      this.setData({currentTime:Math.floor(audio.currentTime || 0), currentLabel:formatTime(audio.currentTime)});
    });
    audio.onPlay(() => this.setData({isPlaying:true}));
    audio.onPause(() => this.setData({isPlaying:false}));
    audio.onStop(() => this.setData({isPlaying:false}));
    audio.onEnded(() => this.setData({isPlaying:false}));
    audio.onError((err) => { console.error('音频加载失败', err); this.setData({audioReady:false}); wx.showToast({title:'当前为动画演示模式',icon:'none'}); });
  },
  updateDuration() {
    const duration = this.audio ? Number(this.audio.duration) : 0;
    if (duration > 0 && Number.isFinite(duration)) this.setData({duration:Math.floor(duration),durationLabel:formatTime(duration)});
  },
  togglePlay() {
    if (!this.audio) return;
    if (!this.data.audioReady) {
      // 没有录音时仍可在开发者工具中预览人物敲击与声波动画。
      this.setData({isPlaying:!this.data.isPlaying});
      return;
    }
    if (this.data.isPlaying) this.audio.pause();
    else this.audio.play();
  },
  toggleMute() {
    if (!this.audio) return;
    const muted = !this.data.muted;
    this.audio.volume = muted ? 0 : .65;
    this.setData({muted});
  },
  restart() {
    if (!this.audio) return;
    this.audio.seek(0);
    if (!this.data.isPlaying) this.audio.play();
  },
  seekTo(e) {
    if (this.audio && this.data.duration > 0) this.audio.seek(Number(e.detail.value));
  },
  onUnload() {
    if (this.audio) {this.audio.destroy(); this.audio = null;}
  }
});
