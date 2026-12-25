const tracks = [
  { id: 'pure-1', title: '静水流深', duration: '10 分钟', minutes: 10, type: 'pure', cover: '/assets/cover-still-water.jpg', symbol: '⌁', description: '稀疏轻敲，留白更多', audioId: 'BF-ALPHA-043' },
  { id: 'nature-1', title: '云间松风', duration: '15 分钟', minutes: 15, type: 'nature', cover: '/assets/cover-pine-wind.jpg', symbol: '⌇', description: '松林风声，自然舒展', audioId: 'BF-ALPHA-036' },
  { id: 'music-1', title: '月色微光', duration: '20 分钟', minutes: 20, type: 'music', cover: '/assets/cover-moonlight.jpg', symbol: '♬', description: '柔和旋律，适合睡前', audioId: 'BF-BETA-011' },
  { id: 'nature-2', title: '雨落檐下', duration: '10 分钟', minutes: 10, type: 'nature', cover: '/assets/cover-rain-eaves.jpg', symbol: '∿', description: '檐雨轻落，稳定陪伴', audioId: 'BF-BETA-038' },
  { id: 'music-2', title: '专注回声', duration: '15 分钟', minutes: 15, type: 'music', cover: '/assets/cover-focus-echo.jpg', symbol: '◌', description: '轻度节奏，帮助收束注意力', audioId: 'BF-ALPHA-044' },
  { id: 'pure-2', title: '晨间清音', duration: '5 分钟', minutes: 5, type: 'pure', cover: '/assets/cover-morning-light.jpg', symbol: '✦', description: '清脆开场，温和唤醒', audioId: 'BF-DELTA-002' }
]

const articles = [
  { id: 'sound', tag: '声音与放松', title: '让声音慢一点', cover: '/assets/article-sound-rhythm.jpg' },
  { id: 'volume', tag: '舒适聆听', title: '听颂钵前，先检查音量', cover: '/assets/article-volume-check.jpg' },
  { id: 'pause', tag: '安全提示', title: '不舒服时，可以马上暂停', cover: '/assets/article-pause-care.jpg' }
]

module.exports = { tracks, articles }
