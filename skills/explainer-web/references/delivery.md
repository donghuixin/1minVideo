# 录制与交付

## 录制

```sh
python3 scripts/record.py sheet 项目 check.jpg --times 0.5,9.1,13.9,59.5     # 先看抽帧
python3 scripts/record.py video 项目 picture.mp4                             # 无声画面母版
python3 scripts/record.py gif   项目 clip.gif --start 12 --end 18            # 教程或 README 用的动图
```

录制是逐帧截图，不依赖实时播放；一分钟的片子约需四到八分钟。全片录制很贵，放在执行稿和抽帧都确认之后。

合成带声成片并归一响度：

```sh
ffmpeg -i picture.mp4 -i out/mix.wav -map 0:v -map 1:a -af "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000" \
  -c:v libx264 -crf 20 -pix_fmt yuv420p -c:a aac -b:a 192k -shortest -movflags +faststart final.mp4
```

动图体积：`record.py gif` 默认关掉胶片颗粒（逐帧噪点会让体积涨好几倍），宽 480、10–12 帧、64 色时，6–8 秒的片段约 1–3 MB。

## 交付清单

- 带声成片，以及无声画面母版
- 外挂字幕 SRT、纯文字口播稿
- 人声与音效配乐两条分轨
- 横屏、竖屏封面各一张
- 网页链接
- 署名清单（`manifest.py credits`）
- 没验证的事项：没听过的声音、没打开过的链接、拼接的句子、未核对的镜像素材、待拿授权的素材

## 封面

```sh
cp template/cover.html template/cover.json 封面目录/      # 改 cover.json：标题、标签、角色、手里举的作品
python3 scripts/cover.py 封面目录 封面.png
python3 scripts/post.py prepend 成片.mp4 封面.png 带封面.mp4 --hold 3    # 封面在片头停 3 秒
```

也可以取成片里最有辨识度的一帧做底（通常是结尾或高潮），主标题用片名，一行副标题给出反转或问题。竖屏不要裁横屏：按 1080×1920 重新摆主体，标题放在下三分之一。两张都缩到约 200 像素宽看一次，标题读不清就加大或加深底部压暗。

## 体积上限

平台或用户限定大小时用 `post.py fit 成片.mp4 输出.mp4 --max-mb 100`：两遍编码，按时长算码率并留 4% 余量。1080p 图表类画面 1.5 Mbps 以上就清楚；码率再低时先说明哪里会变软，再问要不要降到 720p。

## 大文件交给用户

单次传输有大小或时间限制时，切成 6 MB 一片逐片传，到对方机器上 `cat` 合并，再比对 md5。某些传输通道会改写以 MP4 文件头开头的那一片（体积变了），把第一片先 gzip 再传、到了再解压即可；所以每次都要比对 md5，而不是只看文件在不在。

## 部署到 GitHub Pages

网页是纯静态文件：把项目目录推到仓库，在 Settings → Pages 里选分支根目录即可；仓库根放一个空的 `.nojekyll`。有的环境不能调用 Pages 的设置接口，也打不开 `github.io`：这时推一个 `gh-pages` 分支，告诉用户链接没有亲自验证，以及打不开时去哪里设置。

公开仓库里只放有权公开的素材。作者不明或未授权的图片不要推上去；需要时先用占位图，或让用户自己决定并承担。

## 发布前

- 手机大小下看成片的开场、每个转场和结尾。
- 标题、封面、简介说的是同一件事；简介里贴署名清单和数据来源。
- 合成语音或生成画面按平台规则声明，必要时片头加一行文字标识。
