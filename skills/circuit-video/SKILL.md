---
name: circuit-video
description: 把电路设计过程剪成卡点短视频：PCB 从空板到布满走线、多层板逐层点亮、三维爆炸视图、电流/散热/谐振仿真可视化，配上拟人角色、进度或额度条和音乐卡点。用于：用户有 KiCad 板子文件（或能导出成 KiCad）、仿真结果、EDA 录屏，想做“AI 画板”“14 层板是怎么画出来的”这类硬核又好看的竖屏或横屏短片；从板子文件拆出摆件、扇出、逐层走线、过孔、铺铜事件并排到音乐拍点上；找底鼓拍点、写逐拍时间表；把一条主片扩成制作教程和混剪合集。只有一组静态图要剪成科普或教程时用 image-to-video；做滚动叙事网页、口播对时、对比测评点评页时用 explainer-web。
---

# 电路卡点视频

**核心做法：画面不是手工 K 帧，而是“真实数据 → 事件 → 拍点”。** 让脚本读板子文件，把摆件、扇出、走线、过孔、铺铜拆成一条条事件；再按音乐拍点一拍放一批。真实坐标让内行信服，卡点让外行看得爽，脚本生成让下一条片子成本很低。

**改已有片时先分流。** 只换歌、只改额度条、只出封面、只剪教程版，各做那一步；已确认的拍点表不重排。

## 流程

1. **先定钩子和一条悬念线。** 一句话写清“谁要在什么限制下干完一件难事”（例：AI 要在额度用完前画完一块 14 层板）。选一个贯穿全片的可视进度（额度、电量、预算、倒计时），定好开头 3 秒的冲突台词和结尾反转。选题公式、角色和结构见 [选题与结构](references/hook.md)。
2. **拿到真实素材并登记。** 板子文件（`.kicad_pcb`；其他 EDA 先导出 KiCad 格式）、仿真结果截图或场数据、EDA 录屏、3D 渲染。记录许可：开源板子保留许可证，画面上署原设计；用户自己的板子不放进公开仓库。
3. **先定歌，再找拍点。** `scripts/beats.py detect 歌.wav beats.json` 找底鼓、估 BPM、标出小节重拍；用户指定的卡点位置可以手工加进 `accents`。见 [拍点与逐拍时间表](references/beats.md)。
4. **板子拆成事件。** `scripts/pcb_events.py events 板子.kicad_pcb events.json`：大芯片先落 → 接口和电源 → 小件分批扫满 → 主芯片扇出 → 按层逐层走线（离主芯片近的先出）→ 过孔 → 整面铜压暗 → 规则检查。每个事件带权重（重/轻），重事件只放重拍。见 [板子拆事件](references/board.md)。
5. **排到拍点上，出逐拍时间表。** `scripts/beats.py plan beats.json events.json timeline.json --table 时间表.md`：重事件落重拍，隔几拍留一拍空，同一种动作不占满所有拍；同时算出每拍的进度条数值和变色点。先把时间表给用户看，确认后再渲染。
6. **出样片与发光成片舞台，抽帧检查。**
   - **快速 2D 节奏检视**：`scripts/render.py sheet` / `video`（2D 逐层点亮、当前层高亮、其他层压暗、层号 `In2.Cu 3/8`、进度条随拍弹跳）。
   - **电影级发光 Canvas 舞台（推荐出成片）**：`scripts/stage.py build 板子.kicad_pcb timeline.json 舞台目录 --audio 歌.wav --cues cues.json`，自动把真实坐标与拍点装进 `template/`（自带 `fx.js`：Apple 深色毛玻璃终端开场、点云 `morph` 聚合成主芯片焊盘 + `rays` 光环、发光走线 + `river` 电流粒子河、2.5D 多层悬浮晶格展开、DRC 报错玻璃 `shatter` 碎裂、额度爆表 `glitch` 故障字、胶片颗粒与漂浮光尘），双击 `index.html` 可拖动预览，配合 `explainer-web` 的 `record.py` 逐帧录出 60fps 无损成片、`sound.py` 按 `cues.json` 合成重拍 `boom`/`whoosh`/`shatter`/`bell` 增强音效。三维与仿真高光见 [仿真与三维镜头](references/simulation.md)。
7. **对拍。** 抽帧对照时间表逐个核对重拍：差一帧就挪一帧，直到全部落在拍上。镜头之间的接缝也放在重拍上；结尾停音乐只留音效。
8. **扩成系列。** 主片之后出“这条是怎么做的”教程版（章节进度条、先收藏、资料获取），再出混剪合集。封面、标题、发布节奏见 [系列化与发布](references/series.md)。

用户只要其中一步就停在那一步。

## 必须守住的几条

- **画面上的板子必须是真的。** 坐标、层数、器件位号来自真实文件；示意画面要标“示意”。没跑过的仿真不编数值，仿真软件、工况、峰值写在画面角落。
- **事件顺序符合工程逻辑。** 先摆件后走线、先扇出后布线、整面铜和电源层不画成走线层；不懂的地方宁可略过，不要让内行一眼看出假。
- **开源设计保留出处。** 画面或简介写原设计者和许可证（如 Apache-2.0、CERN-OHL）；改板只删 logo 也要说明。
- **拟人角色和品牌。** 借用某个 AI 产品的吉祥物或界面时，只做风格致敬，不冒充官方；模型名、用量数字若是虚构的，要在简介或画面说明。
- **AI 标识。** 脚本、画面或配音含 AI 生成内容时，提醒用户按平台规则声明（抖音“作者声明：内容 AI 生成”）。
- **卡点先于特效。** 节奏不对时先改时间表，不靠加转场掩盖。

## 依赖

Python 3.10+、`pip install numpy pillow`；出 MP4 视频与解码 mp3 需要带 libx264 的 FFmpeg（系统安装 `ffmpeg`，或 `pip install imageio-ffmpeg`，或设 `FFMPEG` 环境变量）。没有 FFmpeg 时仍可出抽帧拼图（`sheet`）和动图（`gif`）。读板子不需要安装 KiCad。

## 试跑

```sh
cd skills/circuit-video
python3 scripts/demo.py /tmp/circuit-demo            # 生成一块四层示例板和一段 120 BPM 鼓点
python3 scripts/beats.py detect /tmp/circuit-demo/beat.wav /tmp/circuit-demo/beats.json
python3 scripts/pcb_events.py events /tmp/circuit-demo/demo.kicad_pcb /tmp/circuit-demo/events.json
python3 scripts/beats.py plan /tmp/circuit-demo/beats.json /tmp/circuit-demo/events.json /tmp/circuit-demo/timeline.json --table /tmp/circuit-demo/时间表.md
python3 scripts/render.py sheet /tmp/circuit-demo/demo.kicad_pcb /tmp/circuit-demo/timeline.json /tmp/circuit-demo/sheet.jpg
python3 scripts/render.py video /tmp/circuit-demo/demo.kicad_pcb /tmp/circuit-demo/timeline.json /tmp/circuit-demo/demo.mp4 --audio /tmp/circuit-demo/beat.wav
python3 scripts/stage.py build /tmp/circuit-demo/demo.kicad_pcb /tmp/circuit-demo/timeline.json /tmp/circuit-demo/stage --audio /tmp/circuit-demo/beat.wav --cues /tmp/circuit-demo/cues.json
python3 -m unittest discover -s scripts -p 'test_*.py'
```

示例板和鼓点全部由程序生成，不含第三方设计。
