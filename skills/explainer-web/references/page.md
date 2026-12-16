# 页面与动效

## 文件

| 文件 | 作用 | 换题材时 |
|---|---|---|
| `template/fx.js` | 动效工具箱和时间线 | 不改；缺的效果加在这里 |
| `template/player.js` | 滚动、有声播放、字幕、章节导航、录制接口 | 不改 |
| `template/story.js` | 镜头、时间、字幕 | 只改这个 |
| `template/index.html` | 版式与样式 | 改标题、字体子集、出处清单、`.track` 高度 |
| `template/gallery.html` | 八种动效的陈列页，鼠标可交互 | 参考用 |
| `template/sprite.js` | 帧动画角色：按时间画出某角色某动作的当前帧，带呼吸、摇摆、抖动 | 不改；角色和动作在 `SPRITE.setup` 里配 |
| `template/cover.html` `cover.json` | 封面版式：大标题、标签、举着作品的角色 | 只改 `cover.json` |

设计画布固定 1920×1080，CSS 负责缩放。竖屏版另写一套布局重录，不裁横屏。

## 镜头怎么写

```js
function shotMyth(t) {                       // t：这一镜已经过去的秒数
  FX.bg('#12100d', '#000');
  FX.shatter(BADGE, 960, 470, 512, FX.seg(t, 2.0, 2.9));     // 2.0–2.9 秒之间碎开
  FX.rise('那是月食，不是月相', 960, 850, 2.6, t, { size: 64, color: FX.COLOR.gold });
  FX.vignette();
}
const SHOTS = [[0, 5, shotHook], [5, 9.2, shotMyth], [9.2, 17.2, shotOrbit, { push: true }]];
```

- `FX.seg(t, a, b)` 把时间变成 0–1 的进度，`FX.ease` 缓动；所有动画都写成“进度的函数”。
- 随机用 `FX.rng(种子)`，不用 `Math.random()`；否则每一帧的粒子位置都不同，滚回去也对不上。
- 需要缓存的东西（采样好的点云、离屏画布）在第一次用到时生成并存在模块变量里。
- `{ push: true }` 的镜头以“推近并模糊上一镜”切入，其余镜头用短暗场。

## 动效清单

| 函数 | 效果 | 常见用法 |
|---|---|---|
| `glowDot` `rays` | 光斑；放射光芒与光环 | 光源、强调、神圣感 |
| `dust` | 贯穿全片的漂浮光尘 | 默认每镜都有 |
| `swarm` | 绕中心旋转的粒子团，可变色 | 把抽象概念拟成会移动的东西 |
| `river` | 沿路径流动的粒子河 | 流动、迁移、路线 |
| `points` `morph` `textPoints` `ringPoints` | 点云及其变形 | 图形 → 文字，A → B |
| `shatter` `medallion` | 圆窗徽章与碎裂 | 旧事物被取代、误解被打破 |
| `typewriter` | 逐字打出，末尾几个字可点亮 | 引文 |
| `glitch` | 故障字 | 转折、异样感 |
| `rise` | 上浮并去模糊的文字 | 每镜的短语 |
| `grain` `vignette` `bg` | 胶片颗粒、暗角、径向底色 | 统一质感 |

图片点云用 `process.py points` 预先算好存成 JSON，页面里 `fetch` 后交给 `FX.points`；文字点云用 `FX.textPoints` 现算。

## 时间线与配音

`FX.film({ shots, anchors })` 里 `shots` 用设计时间书写；`anchors` 是 `[[配音时间, 设计时间], …]`，两点之间线性插值。没有配音时两者相等。录音到了以后镜头代码一行不改，只换 `anchors` 和 `CAPTIONS`。

## 逐句时间线（讲解、点评）

“说到哪、画面指到哪”的片段不用设计时间加锚点，改用 `scripts/timeline.py`：台词表 `[[小节, 键, 文字], …]` 生成 `timeline.js`，镜头里用 `L('B2')` 取这句开始的秒数，`SS.S2` 取小节起点。

```js
const L = (k) => TL.T[k];
function shotSize(t) {                       // 小节 S2 的镜头，t 从小节起点算
  const A = (k) => L(k) - TL.SS.S2;
  FX.rise('Claude 最小', 960, 200, A('B2'), t);              // 说到 B2 这句时出现
  const k = FX.seg(t, A('B3'), A('B3') + 0.6);                // 说到 B3 时 0.6 秒内画出空白区域
}
```

先用字数估算出无声样片，配音来了用实测时长重新 build、重新录制（见 [配音对齐与后期](voiceover.md)）。字幕在 `overlay` 里画，文字为空的句子（录音里没有、只留画面）跳过。

## 角色小动画

`sprite.js` 让角色跟着剧情做表情：奋笔疾书、思考、慌张、沮丧、悠闲、得意。素材是每个动作 4 帧的透明 PNG（`{角色}_{动作}_{帧}.png`），一轮平均播完，再叠一个只依赖时间的附加动作，所以逐帧录制时每帧确定。

- 点评里用 `SPRITE.react` 按台词弹出，约 180 像素高放在角落，不挡主图；挡住时给这一条单独的位置。
- 录好的视频（四宫格录屏）上用 `scripts/sprite_overlay.py`，状态按事件切换，见 [对比测评片](review.md)。
- 别人的角色形象不放进公开仓库；仓库测试只用程序画的占位图。

## 网页播放

- 页面很长（`.track` 的高度），放映幕 `position: sticky` 固定在视口；滚动位置换算成时间。大约每秒 50–70vh。
- “有声播放”时以音频的 `currentTime` 为时钟推进画面并同步滚动条；用户一滚动就暂停。
- 音频先整段 `fetch` 成 Blob 再播放。静态托管不一定支持分段请求，直接给 `src` 会出现“只能从头播、无法从中间开始”。
- 字幕用 `textContent` 写入。外部数据、用户输入一律不拼进 HTML。
- 页面底部列出素材与出处。

## 检查

`record.py sheet` 抽帧时，每镜至少取开头、中段，以及每个转场前后 0.1 秒。重点看：文字是否压在图形上、是否超出画面、缩到手机宽度时大字还能不能读、颜色是否都在含义色表里。
