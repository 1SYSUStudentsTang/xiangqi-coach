# Pikafish（本地象棋引擎）

本目录内置开源中国象棋引擎 **Pikafish**，供象棋助手的教练分析、AI 问答提示、人机对弈与课堂练习使用。

- 版本：`Pikafish 2026-09-06`（`4c17cee`）
- 发布页：<https://github.com/official-pikafish/Pikafish/releases/tag/Pikafish-2026-09-06>
- 项目主页：<https://github.com/official-pikafish/Pikafish>
- 权重来源：发布包内自带 `pikafish.nnue`；权重仓库 <https://github.com/official-pikafish/Networks>

## 文件

| 文件 | 说明 |
| --- | --- |
| `pikafish.exe` | Windows x86-64 universal 可执行文件（由 `Pikafish-Windows-x86-64-universal.exe` 重命名） |
| `pikafish.nnue` | NNUE 评估权重 |
| `Copying.txt` | Pikafish 的 GNU GPL v3 许可证 |
| `NNUE-License.md` | NNUE 权重许可说明 |
| `Pikafish-README.md` | 上游 README |
| `AUTHORS` | 上游作者列表 |

## 许可

Pikafish 采用 **GNU General Public License v3.0**，详见 `Copying.txt`；NNUE 权重的使用条款见 `NNUE-License.md`。本项目仅将上游发布文件原样放入资源目录，未修改引擎源码或权重。

## 运行方式

程序通过本地子进程使用 UCI 协议与 Pikafish 通信，不联网；若文件缺失或启动失败，会自动回退到 `engine.py` 的自研 Python 引擎。
