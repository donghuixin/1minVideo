# 1minVideo

一组做短视频的 Skill。每个栏目是 `skills/` 下一个独立目录，互不依赖，按需取用。助手负责看素材、选主线、写旁白和判断取舍，Python、FFmpeg 和浏览器负责构图、定时、合成和导出。

| 栏目 | 适合什么 | 入口 |
|---|---|---|
| **图片剪成视频** `image-to-video` | 手里已经有一组图：实验照片、原理图、数据图表、操作截图。剪成科普片或教程。 | [SKILL.md](skills/image-to-video/SKILL.md) |
| **科普类交互网页** `explainer-web` | 只有题目或口播稿。自动找素材、统一画风，做成滚动叙事网页，再从同一份代码录出带口播、音效和配乐的视频。 | [SKILL.md](skills/explainer-web/SKILL.md) |
| **电路卡点视频** `circuit-video` | 手里有 KiCad 板子文件、仿真结果或 EDA 素材。把摆件、扇出、逐层走线、过孔、铺铜拆成事件，排到音乐底鼓拍点上，配上像素角色和悬念进度条。 | [SKILL.md](skills/circuit-video/SKILL.md) |

把需要的栏目目录放进个人 Skills 目录即可使用。

- [图片剪成视频](#图片剪成视频-image-to-video)
- [科普类交互网页](#科普类交互网页-explainer-web)
- [电路卡点视频](#电路卡点视频-circuit-video)
- [新增栏目的约定](#新增栏目的约定)

---

## 图片剪成视频 `image-to-video`

把一组图片变成一条讲得清楚的**科普片或教程**。图可以是实验照片、原理示意图、数据图表、实物操作图，也可以是软件截图。

将 [image-to-video](skills/image-to-video/SKILL.md) 目录放入个人 Skills 目录后，可以直接说：**“用 $image-to-video，把这几张实验图做成一条 40 秒的竖屏科普，给没学过物理的人看。”** 也可以说：“用这组操作截图做一个横屏教程，保留真实按钮，暂时不要语音。”用户不需要写分镜 JSON。

**完整工作流**：定观众与主题 → 读图建索引 → [按科普或教程编排](skills/image-to-video/references/story.md) → 先看关键片段 → [导出干净母版和配音稿](skills/image-to-video/references/editing.md) → 有实录则用实际措辞、停顿定切点和外置字幕 → 单独做封面 → 复查编码后的文件。只要其中一项就停在那一项。[实录对齐、封面与发布验收](skills/image-to-video/references/release.md)。

**两张图试跑**（Python 3.10+、Pillow、带 libx264 的 FFmpeg）：

```sh
python3 -m pip install Pillow
cd skills/image-to-video
python3 scripts/demo.py /tmp/one-minute-demo
python3 scripts/cut.py render /tmp/one-minute-demo/plan.json /tmp/one-minute-demo/export
```

输出无声母版 `picture.mp4` 和外置 `captions.srt`、`captions.vtt`、`narration.txt`；示例使用现场生成的几何测试图，不是产品操作的替身。设置 `FFMPEG` 环境变量可指定编码器。真实项目的截图、语音和成片不包含在仓库中。

**跑一个不含任何聊天界面的科普片**：在同一目录运行 `python3 scripts/science_demo.py /tmp/shadow-demo`。脚本生成三张基于几何关系的投影示意图，剪成 12 秒对比短片，结果在 `/tmp/shadow-demo/project/export`。这是示意图，不是实测数据。

### 第一条片子的复盘

| 返工的地方 | 下次怎么做 |
|---|---|
| 想让聊天界面更利落，重画了气泡，还把另一项任务的压缩包当成当前任务的输出。 | 只裁原图。每条指令和对应附件放在分镜表同一行；没有截图的结果不补画。 |
| 用户认可原片的气泡节奏，只要求提高真实性；改版时却连开场顺序也动了。 | 写下“保留什么、只改什么”。先交一段手机上能看的开场：指令出现、真实文件返回，然后才讲下载。 |
| 界面讲解、底部旁白、标题重复说同一件事；先配完整音轨又让改词变得费时。 | 无声看片，只留读懂操作所需的元素。先用一句含产品名的真实台词选声音，锁定画面后才逐镜录制，字幕单独交付。 |

**后期才暴露的三个问题：**“不配音”并不等于“没有提示音”；画面内容真实，不代表把案例写成封面大标题就准确；一条录好的旁白，即使总长度相近，也可能改词或在不同地方停顿。现在改版前先记录需保留的段落及各轨状态，纯稿与时间对照稿分别交付，按已核实的实录重定切点。开场秒数、颜色、语速倍率属于单片决定，不是通用模板。

### 借鉴了哪些公开 Skill

| 核对的一手来源 | 我们采用什么 | 不照搬什么 |
|---|---|---|
| [Remotion · remotion-captions](https://github.com/remotion-dev/skills/blob/main/skills/remotion-captions/SKILL.md) | 录音转写、带起止时间的字幕数据、显示样式是三件事；从最终时间数据导出 SRT/VTT。 | 不强加动态字幕或 React 依赖。 |
| [HeyGen · HyperFrames](https://github.com/heygen-com/hyperframes/blob/main/skills/hyperframes/SKILL.md) | 按轨定义内容；局部改动看对应时间范围的成片抽帧。 | 不为简单截图剪辑迁移到浏览器渲染或默认配乐。 |
| [JimLiu · baoyu-cover-image](https://github.com/JimLiu/baoyu-skills/blob/main/skills/baoyu-cover-image/SKILL.md) | 把封面类型、颜色、文字密度分开决定。我们再加一道检查：缩小后最醒目的是否仍是教学主题。 | 它是文章封面 Skill；不沿用文章画幅，也不默认插片头。 |
| [Aaryan Kapoor · video-production](https://github.com/Aaryan-Kapoor/video-production-skill/blob/main/skills/video-production/SKILL.md) | 依据实际音段时长编排视觉，为复剪持久保存素材、脚本和检查帧。 | 不要求每片合成 TTS、使用 Manim 或发布到托管服务。 |

这些是对公开工作流的取舍，不是运行过四套工具的性能比较；仓库不需要安装它们。

---

## 科普类交互网页 `explainer-web`

从一个题目做出一个可以滚动观看的网页，并从同一份代码录出成片。可以直接说：**“用 $explainer-web，把这段口播稿做成一分钟的滚动科普网页，再录成横屏视频。”** 或者：“配音录好了，帮我对上画面，加音效。”

做法的核心是：**每个镜头是一个只依赖时间的绘制函数。** 网页里滚动条驱动时间，录制时脚本逐帧驱动时间，配音来了只改时间锚点。

| 步骤 | 做什么 | 工具 |
|---|---|---|
| 1 执行稿 | 分镜表、美术约束、逐句事实核查，确认后再做画面 | [策划与审美约束](skills/explainer-web/references/story.md) |
| 2 找素材 | 搜公有领域与 CC 素材，逐个登记来源和许可，发布前检查 | [找素材](skills/explainer-web/references/sourcing.md) · `manifest.py` |
| 3 处理素材 | 照片转版画线稿、图形采样成光点、蒙版转点阵、去背景 | `process.py` |
| 4 写页面 | 复制模板，只改 `story.js`；动效从 `fx.js` 取 | [页面与动效](skills/explainer-web/references/page.md) · `template/` |
| 5 声音 | 录音自动分句对时；按提示表合成音效配乐并混音 | [声音](skills/explainer-web/references/sound.md) · `voice.py` `sound.py` |
| 6 录制交付 | 抽帧检查、逐帧录制、动图、封面、部署 | [录制与交付](skills/explainer-web/references/delivery.md) · `record.py` `cover.py` |
| 7 配音与后期 | 识别对齐长配音、逐句重排、录屏变速、人声闪避混音、提速删段、压体积、封面停片头 | [配音对齐与后期](skills/explainer-web/references/voiceover.md) · `asr_align.py` `timeline.py` `post.py` |

### 模板：一个不含第三方素材的示例

`template/` 里是 22 秒的《月亮为什么会变形》，画面全部按几何关系绘制。换题材时只改 `story.js`。

![模板示例](docs/explainer-web/template-moon.gif)

```sh
cd skills/explainer-web
python3 -m pip install pillow numpy scipy soundfile playwright && python3 -m playwright install chromium
python3 scripts/record.py sheet template /tmp/moon.jpg --times 1.5,4.2,7.6,12,18.3,21    # 抽帧检查
python3 scripts/record.py video template /tmp/moon.mp4                                   # 录成视频
python3 -m http.server -d template 8000                                                  # 浏览器里滚动观看
```

### 发光动效资产

[`fx.js`](skills/explainer-web/template/fx.js) 是一个不依赖任何库的 Canvas 动效工具箱：光斑与圣光、粒子团、粒子河、碎裂、打字机、故障字、点云变形、浮现文字、光尘、胶片颗粒。[`gallery.html`](skills/explainer-web/template/gallery.html) 是它的陈列页，移动鼠标可以拖动光源和粒子，点击重新触发碎裂。

![动效陈列](docs/explainer-web/fx-gallery.gif)

### 案例：《下一个生产力的代表》

一条 79 秒的片子：从《共产党宣言》的一句引文讲到 AI。[在线网页](https://donghuixin.github.io/FutureCapital/) · [仓库](https://github.com/donghuixin/FutureCapital)。下面是其中几页和对应的做法。

| 页面 | 做法 |
|---|---|
| ![引文](docs/explainer-web/case-quote.gif) | **引文页。** 1875 年的公有领域照片经 `process.py engrave` 转成版画排线稿；引文用 `typewriter` 逐字打出，最后几个字点亮成金色。 |
| ![碎裂](docs/explainer-web/case-shatter.gif) | **时代更替。** 四幅不同来源的版画和照片统一处理后裁成圆窗（`medallion`），下一个出现时上一个 `shatter`；配玻璃碎声和一声轻铃。 |
| ![资本流动](docs/explainer-web/case-capital.gif) | **粒子河。** 开放地理数据画成不带国界的点阵大陆（`process.py dots`），金色粒子沿一条环球路径流动（`river`）。 |
| ![增长曲线](docs/explainer-web/case-curve.gif) | **数据页。** 两千年世界 GDP 曲线直接由数据文件绘制，画面标注来源。原口播“一百年超过几千年总和”与数据不符，核查后改了说法，并用两条累计对比条表达。 |
| ![两只手](docs/explainer-web/case-hands.gif) | **点云。** 湿壁画里的一只手保留原画，另一只用 `process.py points` 采样成五千多个光点；结尾光点上升散开。 |

素材处理前后：

![素材处理](docs/explainer-web/asset-pipeline.png)

配音对时：`voice.py align` 用静音检测把 74 秒的录音切成小段，再按每句字数合并成 23 句，生成时间锚点；画面随配音伸缩，镜头代码不用改。音效与配乐全部由 `sound.py` 合成，提示表写在设计时间上，重录配音后不用重排。

这里的动图只收录了由公有领域素材和程序绘制的页面。案例中作者未确认的角色图和各公司的产品标志没有放进本仓库。

### 这个案例的复盘

| 返工的地方 | 下次怎么做 |
|---|---|
| 第一版把照片、图标、粒子和立绘直接拼在一起，像拼贴。 | 外来素材先过同一道画风处理；动手前写好底色、含义色和字体的约束。 |
| 每镜都把整句口播排成大字，和字幕重复；所有转场都闪黑。 | 屏幕只留一个短语；以推进式转场为主，白闪留给一两个转折。 |
| 执行稿还没确认，整片已经录了一遍。 | 全片录制和混音放在确认之后；之前只出抽帧拼图。 |
| 一句口播与数据不符，做完画面才发现。 | 事实核查写进执行稿，逐句给出改法。 |
| 运行环境连不上素材站，只能从镜像下载。 | 登记镜像来源，交付时说明哪些文件还没和原件核对。 |
| 合成的声音没法试听。 | 报告电平而不是“听感”，同时交付分轨。 |

更多见 [策划与审美约束](skills/explainer-web/references/story.md#这个项目的复盘)。

### 案例二：三家 AI 画 PCB 对比（新增的能力）

一条约 6 分 40 秒的测评片：三家大模型用嘉立创 EDA 官方命令行，从空白工程各画一块蓝牙运动与声音采集板，过程同屏回放，原理图和 PCB 各点评三道题，最后拼板打样。配音是一条 9 分多钟的 TTS，和稿子有漏读、多读。这条片子给 `explainer-web` 加了下面这些能力：

| 类别 | 能做什么 | 怎么用 |
|---|---|---|
| **配音对齐** | 长配音逐句识别（离线，约 78 MB 模型），对到口播稿上；报告漏读、多读（例如把小节标题和时间码也念了）、英文名开头、两句粘连 | `asr_align.py transcribe 配音.mp3 segments.json` → `match segments.json 稿.txt aligned.json --report`；粘连处 `cut --before 词` 找切点 |
| **逐句时间线** | 讲解、点评类画面“说到哪、指到哪”：先按字数出无声样片，配音来了按实测时长重排再录 | `timeline.py build 台词.json 页面目录 [--dur dur.json]`；`timeline.py durations aligned.json 台词.json dur.json clips.json --first N` |
| **录屏变速对齐** | 录好的视频里有固定事件（某家完成），每个事件后说一句：等台词时放慢、台词短时加快，事件时刻不变 | `post.py plan-warp --events … --durs …` → `post.py warp 录屏.mp4 输出.mp4 --map …` |
| **人声与混音** | 把每句录音摆到新时间线上；人声归一到 -16 LUFS，音效在有人声时自动压低 | `post.py vo 配音.mp3 摆放.json 人声.wav --length 秒`；`post.py mix 画面.mp4 人声.wav 音效.wav 成片.mp4` |
| **提速与删段** | 没人说话的停顿 2 倍速；按区间删段、分段变速（片头 2 倍、正文 1.25 倍） | `post.py gaps 成片.mp4 输出.mp4 --voice 人声.wav`；`post.py sections 成片.mp4 输出.mp4 --keep 0-54.3:2,54.3-285.9:1.25` |
| **体积与封面** | 两遍编码压到体积上限；HTML 封面模板截图；封面在片头停几秒 | `post.py fit 输入 输出 --max-mb 100`；`cover.py 目录 封面.png`；`post.py prepend 成片.mp4 封面.png 输出.mp4 --hold 3` |
| **角色小动画** | Q 版角色按时间播帧并带呼吸、摇摆、抖动；点评里按台词弹出表情；录屏空格里放状态卡（奋笔疾书 → 摸鱼 → 得意） | 页面里 `template/sprite.js`（`SPRITE.react`）；视频上 `sprite_overlay.py 配置.json 输入.mp4 输出.mp4` |
| **对比测评的结构** | 开场叠甲与规则、提示词对话框、同屏回放、“选择题”式点评、复查分清硬件和配置问题、统一的深色画面系统 | [对比测评片](skills/explainer-web/references/review.md) |

一条典型的对齐链路：

```sh
cd skills/explainer-web
export ASR_MODEL=/path/to/sherpa-onnx-paraformer-zh-small-2024-03-09
python3 scripts/asr_align.py transcribe 配音.mp3 segments.json
python3 scripts/asr_align.py match segments.json 口播稿.txt aligned.json --report       # 先看报告，和用户确认怎么处理
python3 scripts/timeline.py durations aligned.json 点评台词.json dur.json clips.json --first 14
python3 scripts/timeline.py build 点评台词.json 点评页面 --dur dur.json && python3 scripts/record.py video 点评页面 点评.mp4
python3 scripts/post.py vo 配音.mp3 摆放.json 人声.wav --length 591.6
python3 scripts/post.py mix 画面.mp4 人声.wav 音效.wav 成片.mp4
python3 scripts/post.py sections 成片.mp4 剪辑.mp4 --keep 0-54.3:2,54.3-285.9:1.25,314.9-519.9:1.25
python3 scripts/post.py fit 剪辑.mp4 成片_100MB.mp4 --max-mb 100
```

封面模板（示例里的角色是占位图；真实项目换成角色图和作品图）：

![封面模板](docs/explainer-web/cover-template.jpg)

### 案例二的复盘

| 返工的地方 | 下次怎么做 |
|---|---|
| 把一个固件配置问题（麦克风时钟分频）说成了硬件问题 | 点评前先判定“改板还是改配置”，写进核查栏 |
| 样片按每秒 8 字排，用户实际语速快 1.5–2 倍 | 先拿一句真实配音测语速 |
| 按静音和字数对齐 9 分钟配音，有两段对不稳 | 长配音直接识别对齐，先看漏读、多读报告 |
| 配音把小节标题和时间码也念了 | 给配音的稿子只放口播 |
| 加速分段里混进了下一段：`-t` 写在了 `-i` 后面 | 分段一律输入端截取，拼完核对时长 |
| 一条滤镜图剪五段，内存不够 | 分段编码再拼接 |
| 用户最后要删段、分段提速、限 100 MB | 对齐全按原速做，变速、删段、压缩放在最后一次编码 |

更多见 [对比测评片](skills/explainer-web/references/review.md#这次的复盘) 和 [配音对齐与后期](skills/explainer-web/references/voiceover.md#踩过的坑)。角色形象、配音、录屏和板子设计文件属于用户的项目，没有放进本仓库；示例和测试只用程序生成的占位素材。

---

## 电路卡点视频 `circuit-video`

把一块真实 PCB 从空板到布满走线的全过程，剪成一条有角色、有倒计时悬念、严丝合缝卡在音乐底鼓上的短视频。可以直接说：**“用 $circuit-video，把这块 KiCad 板子和这首歌排成一条 45 秒的竖屏卡点视频，右上角挂一个用量额度条，结尾额度用完。”** 或者：“先帮我拆出板子事件和逐拍时间表，确认后再出样片。”

做法的核心是：**不靠手工录屏 K 帧，而是“真实板子数据 → 工程顺序事件 → 底鼓拍点”。** 脚本直接读 `.kicad_pcb` 里的真实焊盘坐标、扇出和各层走线，重事件（主芯片落地、扇出、换层、整面铜、进度跨色）只落重拍，轻事件落普通拍并留出呼吸空拍。

| 步骤 | 做什么 | 工具 |
|---|---|---|
| 1 选题与钩子 | “硬核电路 × 热点工具 × 打工人共鸣”一句话钩子、固定像素角色、贯穿全片的悬念进度条、结尾反转 | [选题与结构](skills/circuit-video/references/hook.md) |
| 2 找底鼓拍点 | 40–160 Hz 底鼓包络自相关估 BPM、起音时刻回归校准、标小节重拍和自定义重音 | [拍点与逐拍时间表](skills/circuit-video/references/beats.md) · `beats.py detect` |
| 3 板子拆事件 | 主芯片 → 接口电源 → 小件 → 主芯片扇出 → 信号层逐层走线（近的先出）→ 过孔 → 整面铜 → 规则检查 | [板子拆事件](skills/circuit-video/references/board.md) · `pcb_events.py` |
| 4 排逐拍时间表 | 一行一拍：重事件落重拍、隔几拍留空、算进度条增量与跨色闪白点，排不下自动合并同类轻事件 | `beats.py plan` |
| 5 逐帧样片与对拍 | 当前层高亮 + 生长线头亮点、已完成层压暗、扫光打勾、像素角色随拍起跳、结尾停音乐弹横幅 | `render.py sheet / gif / video` |
| 6 三维、仿真与系列化 | 2D/3D 对位切换、层叠爆炸视图、电流/散热/谐振仿真美化，再扩成制作教程和混剪合集 | [仿真与三维镜头](skills/circuit-video/references/simulation.md) · [系列化与发布](skills/circuit-video/references/series.md) |

### 最小可运行示例

`demo.py` 现场生成一块带 64 焊盘主芯片、接口、电源、扇出、三层信号走线与一层 GND 整面铜的四层 KiCad 板，以及一段 120 BPM 合成鼓点，不含任何第三方设计：

![四层示例板逐拍动画](docs/circuit-video/demo.gif)

关键拍抽帧检查表（从开头立规则、主芯片落地、115 根线扇出、逐层换层扫光打勾、整面铜压暗，到规则检查通过与结尾“额度 5 小时后重置”）：

![逐拍抽帧拼图](docs/circuit-video/demo-sheet.jpg)

```sh
cd skills/circuit-video
python3 -m pip install numpy pillow
python3 scripts/demo.py /tmp/circuit-demo
python3 scripts/beats.py detect /tmp/circuit-demo/beat.wav /tmp/circuit-demo/beats.json
python3 scripts/pcb_events.py events /tmp/circuit-demo/demo.kicad_pcb /tmp/circuit-demo/events.json --batch 16
python3 scripts/beats.py plan /tmp/circuit-demo/beats.json /tmp/circuit-demo/events.json /tmp/circuit-demo/timeline.json --table /tmp/circuit-demo/时间表.md
python3 scripts/render.py sheet /tmp/circuit-demo/demo.kicad_pcb /tmp/circuit-demo/timeline.json /tmp/circuit-demo/sheet.jpg
python3 scripts/render.py video /tmp/circuit-demo/demo.kicad_pcb /tmp/circuit-demo/timeline.json /tmp/circuit-demo/demo.mp4 --audio /tmp/circuit-demo/beat.wav
```

### 对标案例的归纳与复盘

这一栏目的方法归纳自抖音硬核电路系列爆款（14 层开源板 AI 绘板与仿真主片、第 8 集五步制作教程、多作品混剪；教程集收藏/点赞比达 62%）。把案例拆成代码和规范时，最容易踩的坑如下：

| 容易踩的坑 | 现在的做法 |
|---|---|
| 直接录 EDA 画板过程再快进，画面乱、节奏散，看不清在干什么。 | 不录屏快进，脚本直接读板子文件拆成事件；正在画的这一层全亮、线头带亮点，画完的层压暗到 38%，图层列表扫光打勾。 |
| 把所有铜层都当走线层一拍拍画，内行一眼看出外行。 | `pcb_events.py` 自动识别几乎只有铜皮的电源/地平面层（如 14 层板里的 6 层整面铜），整层一次半透明压上，不假装成走线。 |
| 每一拍都塞满同一种动作，观众很快审美疲劳；或者动作开始帧对在拍点上，看起来慢半拍。 | `beats.py plan` 强制重事件只落重拍、连续轻事件后留空拍；`render.py` 默认提前 `0.08` 秒起跳，让“落地帧”正对底鼓。 |
| 进度条匀速线性往上涨，像假加载条，没有悬念。 | 按每拍真实工作量（焊盘数、线段数）累计增量；重拍放大 `×1.06`、轻拍 `×1.03`，跨过 50%/80% 阈值那一拍外圈亮一圈、条闪白，结尾停音乐弹反转。 |
| 仿真画面只有炫酷流线，像特效不像工程。 | 先让仿真软件真实界面（带风速、频率等工况参数）停 1–2 秒，再切到黑底流线/热力可视化，角落写明软件名与峰值。 |
| 花大力气做完一条主片就结束，单条流量见顶。 | 一份素材用三次：主片拿播放和转发 → 顶部带章节条的“五步制作教程”拿高收藏和关注 → 多板高光混剪拿完播。 |

参考案例的原片画面、角色与第三方开源板文件不收录在本仓库。

---

## 新增栏目的约定

这个仓库会继续加栏目。为了让各栏目互不影响：

- 每个栏目一个目录 `skills/<名称>/`，自带 `SKILL.md`、`references/`、`scripts/`，需要时加 `template/`。不引用别的栏目的脚本；要共用的代码先复制，出现第三个使用者时再抽成公共模块。
- `SKILL.md` 的 `description` 写清“什么时候用我、什么时候用别的栏目”，正文只放流程和必须守住的规则，细节放 `references/`。
- 脚本用子命令，单文件可独立运行，带 `test_*.py`。仓库里的示例和测试只用程序生成的素材。
- 教程用的动图和图片放 `docs/<名称>/`，只收录有权公开的内容。
- README 顶部的表加一行，正文加一节：一句话说明、怎么说、最小可运行示例、一个真实案例的复盘。

可能的后续栏目：录屏教程（真实点击录制与标注）、数据动画（从表格到图表动画）、口播剪辑（气口、重复句检测与粗剪）、多语言字幕与配音。

## 测试

```sh
python3 -m unittest discover -s skills/image-to-video/scripts -p 'test_*.py'
python3 -m unittest discover -s skills/explainer-web/scripts -p 'test_*.py'
python3 -m unittest discover -s skills/circuit-video/scripts -p 'test_*.py'
```

第一条复验：示意图科普、界面动画、只有音效的开场、实录替换、独立字幕，以及超时拒绝导出。第二条复验：许可判断与素材清单、录音分句与锚点、版画与点云处理、音色与混音，以及识别结果与稿子的对齐报告、逐句时间线、录屏变速规划、停顿提速、删段变速、封面停片头。第三条复验：KiCad 多层板工程顺序拆事件与平面层识别、底鼓 BPM 检测与重拍排期、跨色节点与拍数不足自动合并、横竖屏纯时间函数逐帧渲染与音画合成。
