# 项目音效

本目录包含 7 个离线 WAV 音效，均为 CC0 1.0，运行时不联网、不依赖第三方包。

| 文件 | 用途 | 来源 |
| --- | --- | --- |
| `move.wav` | 落子 | sharechess `public/sfx/move.mp3`（mh2o，CC0 1.0）；解码后统一音量 |
| `capture.wav` | 吃子 | OpenGameArt《100 CC0 metal and wood SFX》`wood_hit_09.ogg` |
| `check.wav` | 将军 | 同上，`wood_slam_03.ogg` |
| `invalid.wav` | 无效操作 | OpenGameArt《Card Game sounds》`error.wav` |
| `win.wav` | 获胜 | 同上，`stagechangeoldnotification.wav` |
| `lose.wav` | 落败 | 同上，`Passturn.wav` |
| `draw.wav` | 和棋 | 同上，`draw.wav` |

来源页面：

- https://github.com/sharechess/sharechess/blob/main/public/CREDITS.md
- https://freesound.org/people/mh2o/sounds/351518/
- https://opengameart.org/content/100-cc0-metal-and-wood-sfx
- https://opengameart.org/content/card-game-sounds

处理：解码为 44.1kHz 单声道 16-bit PCM，裁掉尾部静音，加入极短淡入淡出并统一峰值音量。所有文件均为纯音效，不含语音播报。
