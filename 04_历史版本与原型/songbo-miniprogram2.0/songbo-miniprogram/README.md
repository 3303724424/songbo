# 钵语知心小程序

在微信开发者工具中导入本目录即可运行。当前版本提供本地交互闭环：体验定制、演示设备连接、播放方式选择、试听播放、体验后自评和本机记录保存。

## 当前边界

- 手环连接为演示状态，不读取真实设备数据；心率趋势未接入。
- 播放页使用 `assets/singing-bowl-preview.wav` 作为统一试听音源，尚未为每首内容配置独立音频。
- 体验记录与个人资料保存在当前设备，不提供云端同步。
- 声音体验仅用于日常自我照顾，不构成医疗建议。

## 图片场景规范

- `cover-still-water.jpg`：静水流深，首页推荐、体验库推荐、定制方案与默认播放页。
- `cover-morning-light.jpg`：晨间清音，首页晨间场景与颂钵纯音列表。
- `cover-moonlight.jpg`：月色微光，睡前轻音乐场景。
- `cover-focus-echo.jpg`：专注回声，专注场景与书桌声景。
- `cover-pine-wind.jpg`：云间松风，自然声与不适时的替代方案。
- `cover-rain-eaves.jpg`：雨落檐下，檐雨自然声场景。
- `article-sound-rhythm.jpg`：声音节奏与留白科普。
- `article-volume-check.jpg`：舒适音量科普。
- `article-pause-care.jpg`：不适暂停与自我照顾科普。

真实硬件接入时，应将 `pages/devices` 的演示状态替换为蓝牙扫描、配对、授权与订阅逻辑，并在获得明确授权后处理数据。原始人脸、生理与健康相关数据应最小化采集。
