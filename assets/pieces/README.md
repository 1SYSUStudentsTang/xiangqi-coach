# gmchess 风格木质棋子

本目录使用 Kadagaden 的 **gmchess style wood piece set**，来源：

- 项目：https://github.com/Kadagaden/chess-pieces
- 原始目录：`xiangqi_gmchess_style_wood/`
- 作者：Kadagaden
- 授权：Creative Commons Attribution 4.0 International（CC BY 4.0）
- 授权链接：https://creativecommons.org/licenses/by/4.0/
- 完整许可证见同目录 `LICENSE.txt`

## 本项目的修改

- 14 枚 SVG 原样复制到 `svg/`，文件名按程序内部棋子代码重命名。
- 使用 Microsoft Edge 以 2 倍采样渲染，再用 Lanczos 缩小为 32–184px（每 8px 一档，共 20 档）透明 PNG；程序按棋盘格距自动选择最接近的尺寸。
- 程序运行时只加载 PNG，不需要网络、字体或第三方包。

## 棋子映射

| 内部代码 | 红方 | 黑方 | 文件前缀 |
| --- | --- | --- | --- |
| K | 帥 | 將 | king |
| A | 仕 | 士 | advisor |
| B | 相 | 象 | bishop |
| N | 馬 | 馬 | knight |
| R | 車 | 車 | rook |
| C | 炮 | 砲 | cannon |
| P | 兵 | 卒 | pawn |
