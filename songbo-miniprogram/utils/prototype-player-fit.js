// 播放器是全屏固定构图：手机竖屏按原型 750rpx 等比显示。
// 在平板、折叠屏展开/外屏等更宽或更矮的视口，rpx 会随宽度放大导致控件超出首屏。
// 这里按“原型内容自然高度 ≈ 2.01 × 视口宽度”估算，仅在自然高度大于视口高度时等比缩小并水平居中；
// 普通手机（375×667 以上且比例足够高的常规机型）保持 scale=1，不改变原型观感。
const DESIGN_HEIGHT_FACTOR = 2.01;
const MIN_SAFE_SCALE = 0.25;

function computePlayerFit(windowWidth, windowHeight) {
  const width = Number(windowWidth);
  const height = Number(windowHeight);
  if (!(width > 0) || !(height > 0)) {
    return { scale: 1, left: 0, compact: false, style: '' };
  }
  const naturalHeight = width * DESIGN_HEIGHT_FACTOR;
  if (height >= naturalHeight) {
    return { scale: 1, left: 0, compact: false, style: '' };
  }
  const raw = Math.max(MIN_SAFE_SCALE, height / naturalHeight);
  // 向下取整，宁留极小余量也不让缩放后的自然高度超过视口。
  const scale = Math.floor(raw * 10000) / 10000;
  const left = (width - width * scale) / 2;
  const leftText = left.toFixed(2);
  return {
    scale,
    left: Number(leftText),
    compact: scale < 1,
    style: `transform: scale(${scale}); transform-origin: top left; left: ${leftText}px;`
  };
}

module.exports = { DESIGN_HEIGHT_FACTOR, MIN_SAFE_SCALE, computePlayerFit };
