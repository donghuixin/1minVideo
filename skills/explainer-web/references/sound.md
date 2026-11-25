# 声音：配音对时、音效与配乐

## 让画面跟着配音走

```sh
python3 scripts/voice.py align 录音.mp3 cues.json out --speed 1.06 --lead 0.8 --narration-end 60 --tail 7.5
```

`cues.json` 是按顺序的口播句子和各自在设计时间线上的起点。脚本用静音检测把录音切成小段，按每句字数把小段合并成句（不需要语音识别），输出：

- `anchors.json`、`captions.json` → 贴进 `story.js`
- `captions.srt` → 外挂字幕
- `segments.json` → 每句在原录音里的位置
- `voice.wav` → 已加速、已留片头的人声

参数：`--speed` 整体加速（1.05–1.1 听感自然）；`--lead` 片头留白；`--narration-end` 最后一句说完时的设计时间；`--tail` 之后无人声的收尾秒数（放结尾画面和片名）。

核对输出的每句起止。朗读时改了词、漏了句，分句就会错位；有语音识别工具时用它复核一遍。

**改一句词而没有新录音时**，可以从同一条录音的其他句子里剪字拼接，交叉淡化 10–15 毫秒，音量对齐到被替换的字。拼完用语音识别确认读出来是对的，并且告诉用户：哪一句是拼的、语调可能不自然、建议单独重录这一句。

## 音效与配乐

所有声音由 `sound.py` 合成。`python3 scripts/sound.py list` 看音色，`demo` 试听。

| 画面 | 用什么 |
|---|---|
| 每次切镜 | `whoosh`，提前 0.5 秒开始；推进式转场再叠一个轻的 `boom` |
| 物体碎裂 | `shatter`；新物体出现时配一个高音 `bell` |
| 重要画面登场 | 之前 `riser`，登场那一帧 `boom` |
| 巨大、神圣的场面 | `braam` + `boom` + `choir` 同时进；收尾加低音 `bell` |
| 粒子、光点 | `shimmer` |
| 数字、失控、异样 | `glitch` |
| 高速、紧张 | `rumble` 垫底 |
| 等待、悬念 | `heartbeat`、`tick` |
| 配乐 | `pad` 铺底：前段低而暖（cutoff 700），转折后换冷色和弦（cutoff 1400），结尾只留一个高音长音 |

提示表：

```json
{"duration": 79.3, "cues": [
  {"at": 0.2,  "sound": "pad", "bus": "music", "gain": -15, "reverb": 0.3, "args": {"freqs": [73.4, 110, 146.8], "d": 14, "cutoff": 700}},
  {"at": 9.0,  "sound": "whoosh", "lead": 0.6, "gain": -11, "args": {"d": 1.1}},
  {"at": 10.3, "sound": "shatter", "gain": -9, "reverb": 0.35}
]}
```

```sh
python3 scripts/sound.py mix cues.json out --voice out/voice.wav --anchors out/anchors.json
```

`at` 写设计时间，`--anchors` 会换算到配音时间，所以重录配音后提示表不用改。`bus: music` 的声音在人声出现时自动压低约 6 dB。

## 电平

混音脚本会打印每 3 秒的人声与“音效配乐”电平。经验值：有人声时垫底声比人声低 8–12 dB；没有人声的高潮段可以到 -20 dB 上下。成片用 FFmpeg 的 `loudnorm=I=-14:TP=-1.5` 归一到平台常用响度。

合成的声音没法靠看来判断好坏。交付时如实写明“没有听过成品，只核对了电平”，并同时给出人声和音效配乐两条分轨，方便用户在剪辑软件里自己调。
