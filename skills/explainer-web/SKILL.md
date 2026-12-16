---
name: explainer-web
description: 把一个科普、历史或观点类题目做成“滚动叙事网页”，并从同一份代码录出带口播、音效和配乐的横屏或竖屏视频；也用于几个 AI 或产品做同一道题的对比测评片。用于：只有题目或口播稿、没有现成图片时自动找公有领域素材并统一画风；制作发光粒子、碎裂、打字机等动效页面；逐句跟着口播走的点评画面；Q 版角色小动画；让画面跟着录好的配音对时（短配音按字数，长配音或有漏读多读时用离线语音识别）；合成音效配乐、人声闪避混音；变速、删段、压体积、出封面并停在片头；部署到 GitHub Pages。已有一组图片只想剪成视频时用 image-to-video。
---

# 从题目到滚动叙事网页和成片

**一份代码，两种成品。** 每个镜头是一个只依赖时间的绘制函数 `draw(t)`。网页里滚动条驱动时间，录制时脚本逐帧驱动时间，配音来了只改时间锚点。所以不要写依赖实时播放、随机数或跨帧状态的动画。

**改已有项目时先分流。** 只换一句配音、只调音效、只出封面、只部署，各自只做那一步；画面已确认时不动镜头顺序。

## 流程

1. **先交执行稿，确认后再做画面。** 一张表：起止秒、口播、画面、屏幕大字、转入下一镜的方式、所用素材。同时定下美术约束（底色、三四种含义色、一种标题字体、每镜一个不超过 12 字的短语）和每种颜色代表什么。执行稿里逐句核对口播中的事实，与数据不符的句子给出改法。写法与本项目的复盘见 [策划与审美约束](references/story.md)。
2. **找素材并登记。** 按 [找素材](references/sourcing.md) 搜索公有领域和 CC 素材；每下载一个就用 `scripts/manifest.py add` 登记来源、作者、许可。发布前 `manifest.py check` 必须通过。
3. **统一画风。** 用 `scripts/process.py` 把照片转成版画排线稿（`engrave`）、把图形采样成光点（`points`）、把蒙版转成点阵（`dots`）、去背景（`cutout`）。不同来源的素材经过同一道处理才不像拼贴。
4. **写页面。** 复制 `template/`，只改 `story.js`：镜头函数、`SHOTS`、`ACTS`、`CAPTIONS`。动效从 `fx.js` 取，先打开 `template/gallery.html` 看有哪些。结构与写法见 [页面与动效](references/page.md)。
5. **抽帧检查。** `scripts/record.py sheet 项目 out.jpg --times …` 看每镜的开头、中段和每个转场前后。先看图再录全片。
6. **配音对时。** 短配音照稿念的，`scripts/voice.py align` 生成锚点贴进 `story.js`。配音长、TTS 生成、或和稿子有出入的，用 `scripts/asr_align.py transcribe` + `match --report` 逐句识别对齐，先把漏读、多读、改词报告给用户。逐句讲解的片段用 `scripts/timeline.py` 按实测时长重排后重录；录好的、带固定事件的视频用 `scripts/post.py plan-warp` + `warp` 变速对齐。见 [配音对齐与后期](references/voiceover.md)。
7. **音效配乐。** 写一张提示表，`scripts/sound.py mix` 合成并混音。提示表里的时间用设计时间，换了配音不用改。见 [声音](references/sound.md)。
8. **录制与交付。** `scripts/record.py video` 出成片，`gif` 出动图；`post.py vo` 摆人声、`mix` 闪避混音；`gaps`、`sections` 提速和删段，`fit` 压到体积上限；`cover.py` 出封面、`post.py prepend` 让封面停在片头。竖屏、部署和发布前检查见 [录制与交付](references/delivery.md)。

对比测评片（几个 AI 做同一道题、同屏回放、逐题点评、角色小反应）的结构和画面系统见 [对比测评片](references/review.md)。

用户只要其中一步就停在那一步。

## 必须守住的几条

- **真实人物**：只用公有领域的历史影像；不画在世人物的可辨认形象或剪影，用“身份剪影”（演讲者、工程师）代替，不加姓名。
- **素材许可**：作者不明的图当作保留所有权利，不去水印，不放进公开仓库；CC BY-SA、NC、ND 默认不用。
- **数据与引文**：图表数据写明来源；引文按原文，画面上署对作者；自己的推论不标成名人语录。
- **地图**：面向国内发布时只画陆地轮廓或点阵，不画国界。
- **声音**：听不了成品时如实说明，只报告响度和人声与配乐的电平差；拼接或改过的句子明确告诉用户并建议重录。
- **AI 标识**：口播是合成语音或画面含生成内容时，提醒用户按平台规则声明。
- **对比测评**：同一道题、同一套工具、档位和价格尽量拉平；发布时间差等不公平之处在片头说明。点评里每个问题先判定是硬件还是配置问题，再下结论。
- **变速放最后**：对齐全部按原速做；删段、提速、压体积在最后一次编码里完成。

## 依赖

Python 3.10+、FFmpeg、`pip install pillow numpy scipy soundfile playwright` 后 `python -m playwright install chromium`。去背景另需 `rembg`；角色叠加另需 `opencv-python`；语音识别对齐另需 `sherpa-onnx` 和中文模型（约 78 MB，见 voiceover.md）。页面本身不需要构建工具，三个 JS 文件直接引用。

## 试跑

```sh
cd skills/explainer-web
python3 scripts/record.py sheet template /tmp/moon.jpg --times 1.5,4.2,7.6,12,18.3,21
python3 scripts/record.py video template /tmp/moon.mp4
python3 scripts/sound.py demo /tmp/sounds.wav
python3 scripts/cover.py template /tmp/cover.png
python3 -m unittest discover -s scripts -p 'test_*.py'
```

示例《月亮为什么会变形》全部由程序绘制，不含任何第三方素材。
