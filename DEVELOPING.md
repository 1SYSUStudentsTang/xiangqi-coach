# 开发说明（换电脑继续完善用）

本文件给“在另一台电脑上接着做这个项目”准备：怎么拉代码、怎么跑、代码怎么分层、如何加棋谱课、怎么测。

- 仓库：https://github.com/1SYSUStudentsTang/xiangqi-coach
- 主分支：`main`
- 运行环境：Windows 10/11 + Python 3.9 及以上（开发机用 Python 3.14.5）
- 运行时依赖：**纯 Python 标准库**（Tkinter、wave、winsound、urllib 等），不装任何第三方包也能运行和跑测试
- 开发期可选工具（仅做数据提取/截图核对，不是运行依赖）：`cchess`（读 XQF 棋谱）、`Pillow`（GUI 截图）、PyInstaller（打 Windows exe，见文末）

---

## 1. 第一次在别的电脑上搭建

```bash
git clone https://github.com/1SYSUStudentsTang/xiangqi-coach.git
cd xiangqi-coach
```

启动方式（任选其一）：

- 双击 `启动象棋助手.bat`（Windows 下用 `pythonw` 启动，不弹黑框）；
- 命令行：`python -X utf8 app.py`

> 如果双击没反应：看同目录有没有生成 `error.log`；或者直接命令行跑 `python -X utf8 app.py` 看报错。
> 如果 `python` 命令找不到，确认安装 Python 时勾选 “Add python.exe to PATH”，或改用 `py -3 -X utf8 app.py`。

修改代码后先自测：

```bash
python -X utf8 -m unittest discover -s tests
```

当前应为 **38 项全部通过**（约 10 秒）。改了棋谱数据后，这项测试会逐着重放所有主线与变式并检查合法性、终局标注。

---

## 2. 目录与模块职责

```
xiangqi-coach/
├─ app.py              Tkinter 界面与交互：首页 / 对弈视图 / 棋谱学堂切换、棋盘绘制、动画、线程调度、AI 设置
├─ rules.py            规则内核：FEN、棋盘表示、走法生成、将军判断、中文/ICCS 记谱
├─ game.py             对局状态：走子、悔棋、三次重复、长将判负、自然限着、认输/同意和棋
├─ engine.py           简易引擎：局面评估 + Alpha-Beta + 置换表 + 静止搜索 + 迭代加深
├─ coach.py            本地教练：解析中文指令（走法/提示/威胁/局势/规则……），组织讲解与建议
├─ llm.py              可选 AI 自由问答（OpenAI 兼容接口，纯 urllib）；读写 config.json
├─ sound.py            程序合成提示音（wave + winsound，临时目录生成 wav；非 Windows 自动静音）
├─ lesson.py           LessonSession（纯逻辑重放会话）+ LessonView（内嵌 Tkinter 视图）
├─ lesson_data.py      20 课课程数据（主线 + 逐着讲解 + 变式 + 终局标注）
├─ tests/test_core.py  核心逻辑自测（38 项）
├─ 启动象棋助手.bat    Windows 启动脚本
├─ README.md           面向使用者的说明（功能、玩法、课程表、规则口径）
└─ DEVELOPING.md       本文件（开发/交接说明）
```

### 关键约定（改代码前先看）

- **棋盘**：`board` 是长度 90 的扁平 `list[str]`，下标 `r*9+c`；`r=0` 黑方底线，`r=9` 红方底线。红方大写 `K A B N R C P`，黑方小写，空格 `.`。
- **着法**：用四元组 `(fr, fc, tr, tc)` 表示（起止行、列）。`rules.gen_legal_moves(board, side)` 生成合法着法。
- **走子/悔棋**：`Game.make_move(mv)` 返回一步记录字典（含 `notation`、`captured`、`check` 等）；`Game.undo()` 悔棋。
- **结果判定**：`Game.result()` 未结束返回 `None`；否则返回 `{'winner': 'r'/'b'/None, 'reason': ..., 'text': ...}`。
  目前 `reason` 有：`将死`、`困毙`、`认输`、`长将判负`、`三次重复局面`、`自然限着`、`双方无取胜可能`、`双方同意作和`。
- **规则口径**：按《象棋竞赛规则（2020 版）》的简化标准（长将判负、三次重复、60 回合自然限着、双方无进攻子力和棋等）；复杂棋例（长捉/长杀/一将一捉等）未自动裁决，出现三次重复按和棋处理。细节见 `game.py` 顶部注释与 `README.md` 的「规则与引擎说明」。
- **引擎接口**：`engine.evaluate(board)` 返回**红方视角**静态分；`engine.Engine().search(board, side, max_depth=..., time_limit=...)` 返回 `move / score / depth / scores`，其中 `score` 是**走棋方视角**。
- **界面视图**：`app.XiangqiApp` 有 `home_view`（首页两卡片）、`game_view`（对弈）、`lesson_view`（懒加载的棋谱学堂内嵌视图）；切换统一走 `_show_view('home' | 'game' | 'lesson')`。首页卡片：`学棋谱` → `_open_lessons()`；`人机对战` → `_enter_play_from_home()`。
- **对局进行中回首页**：保留当前对局；已结束的对局回到首页后再点“人机对战”会开新局。
- **棋谱学堂从任意一步去练习**：`LessonView` 的 `on_play` 回调 → `app._play_from_lesson(fen, title)`，把局面带回对弈视图，用户执“轮到走子的一方”。

---

## 3. 棋谱课程数据怎么改 / 怎么加课

数据在 `lesson_data.py`，结构：

```python
LESSON = {
    'id': '唯一英文id',
    'title': '课程名',
    'category': '开局棋理' | '冷门奇兵' | '基本杀法' | '古谱残局',   # 顺序见 CATEGORY_ORDER
    'source': '着法来源说明（务必写清楚，取自哪本古谱/哪盘公开对局）',
    'fen': START_FEN,            # 或任意残局 FEN
    'intro': '本课看点 / 导语（原创）',
    'main': [
        _node('着法', '逐步讲解'),
        _node('着法', '逐步讲解', variations=[
            _var('变式：……', [_node('着法', '讲解'), ...], note='变式小结（可选）',
                 expect={'winner': 'r', 'reason': '将死'}),        # 可选：变式终点校验
        ]),
        ...
    ],
    'expect': {'winner': 'r', 'reason': '将死'},   # 可选：主线终点校验（只有将死/困毙这类棋局结果才填）
    'ending': '本课小结（主线走完但未终局/认负时显示）',
}
```

规则与注意点：

- **着法写法**：红方用中文数字（`炮二平五`），黑方用阿拉伯数字（`马8进7`）；同列两子可用 `前炮平三`、`后炮进六`、`前马进8` 等；也接受 ICCS 坐标（如 `h2e2`）。推荐直接用引擎规范记谱（`rules.move_to_notation` 的输出）。
- **`variations` 语义**：挂在某个 node 上时，表示“**替换这个 node 的着法**”。校验/演示时前缀是 `nodes[:i]`（即走到该 node 之前），然后从变式 `moves` 的第一着开始走（轮到走哪方就由该 node 原本轮到哪方决定）。
- **`expect`**：只有终局是真实棋局结果（`将死`/`困毙`）才填；原谱结果写着“红胜/黑胜（认负）”、但最后局面不是将死的，**不要填 `expect`**，把结果写进 `ending` 即可。
- **来源与原创**：古谱/公开对局要写明来源；**逐着讲解、导语、变式点评必须自己写**，不要抄现代棋谱解说。
- **冷门奇兵的坑**：不要自己用引擎给开局续着、拼“示意线”充当棋谱（之前踩过这个坑，用户明确要求完整原谱/完整对局）。每课请用一盘完整对局或公版古谱原谱；逐着重放校验通过再提交。
- **加完课要做的检查**：
  1. 把新课程 `_LESSON_XXX` 加进 `LESSONS`（以及必要时 `CATEGORY_ORDER`）；
  2. 更新 `tests/test_core.py` 里的课程总数与分类计数断言、`README.md` 的课程表和“X 着主线 + Y 个变式”统计（可在项目目录跑下面脚本得到真实值）：

```bash
python -X utf8 - <<'EOF'
from lesson_data import LESSONS
def cv(nodes):
    n = 0
    for x in nodes:
        for v in x.get('variations', []):
            n += 1 + cv(v['moves'])
    return n
print('lessons', len(LESSONS), 'main', sum(len(l['main']) for l in LESSONS), 'vars', sum(cv(l['main']) for l in LESSONS))
from collections import Counter
print(Counter(l['category'] for l in LESSONS))
EOF
```

  3. 跑完整测试：`python -X utf8 -m unittest discover -s tests`（`test_all_moves_legal_and_expected_results` 会逐着重放所有主线与变式）；
  4. 手动打开软件，把新课程从开局走到结尾、进入/退出每个变式、点“用当前局面和电脑练”试一次。

### 最近的课程状态（2026-12）

- 共 20 课：开局棋理 4（《橘中秘》2 + 《梅花谱》2）+ 冷门奇兵 6 + 基本杀法 2 + 古谱残局 8（《适情雅趣》卷一）。
- **489 着主线 + 22 个变式**。
- 冷门奇兵 6 课已全部换成完整对局/古谱原谱并写清来源：
  - 铁滑车 ·「铁滑车实战」65 着（红方将死）+ 王天一 1 对 10 车轮战·双铁滑车变式；
  - 敢死炮 ·「老雷说象棋(120)」27 着演示对局；
  - 雷公炮盘头马 ·《自出洞来无敌手》“来”字第一局 31 着（将死）；
  - 瞎眼狗 ·《梅花变法谱》第 11 局 41 着（将死）；
  - 九尾龟 ·「20210418 九尾龟布局 付中天先胜刘诗哲」36 着；
  - 鸳鸯炮 · 1976 年全国团体赛 余贵桀 先负 胡荣华（48 着）+《象棋布局陷阱 100 局》第 43 局变式（33 着将死）。
- 古谱着法/公开对局仅作教学引用；讲解全部原创。

---

## 4. AI 问答（可选）

- 界面右上角 `AI设置` 填 OpenAI 兼容接口地址、模型名、API Key；设置保存到同目录 `config.json`（**已在 `.gitignore` 中，请勿提交密钥**）。
- 不填 API Key 时只用本地教练，不联网。`llm.py` 里 `LLMClient` 只在用户发送自由问题且已配置时才发请求，网络请求不阻塞 Tkinter 主线程（`app.py` 用队列 + 后台线程，主循环 `_poll_queue` 处理消息）。
- 复制 `config.json.example`（如果以后加了示例）或直接在界面里保存即可。

---

## 5. 界面层容易踩的点

- 改动棋盘尺寸/布局时，`app.py` 和 `lesson.py` 各有一份棋盘绘制/点击换算（`_pt`、`_pixel_to_square`、`_draw_board`），两处要保持一致（当前 `CELL=52`，窗口默认 `1200×740`，最小 `1100×690`）。
- 对局视图的动画/电脑落子节奏在 `app.py`：`_do_move` → 动画 → `_maybe_play_pending_ai` / `_start_ai`；`_cancel_animations` 处理悔棋/新局时取消动画。
- 棋谱学堂的课程目录是可滚动的 `Canvas + Frame`（20 课后列表约 1100px 高，窗口内显示约 560px）：点课程/切换时 `_ensure_lesson_visible(index)` 会滚到当前课；`on_hide()` 里会解绑 `<MouseWheel>`，避免抢主界面的滚轮。
- 改 `lesson.py` 的 `LessonView` 时注意它是 `tk.Frame` 内嵌主窗口，**不是**独立 `Toplevel`；`on_show()` / `on_hide()` 由 `app._show_view` 调用。
- `启动象棋助手.bat` 优先用 `pythonw`（不弹黑框），没有就用 `python`；启动失败的错误写到 `error.log`（`_log_error`）。

---

## 6. 提交代码 / 多机协作

```bash
git status
git diff
git add -A
git commit -m "说明这次改了什么"
git pull --rebase origin main   # 如果另一台电脑也推过
git push origin main
```

`.gitignore` 已忽略：`__pycache__/`、`*.py[cod]`、`error.log`、`config.json`（含 API Key）、`build/`、`dist/`、`*.spec`（打包产物放 GitHub Releases，不入库）。

当前工作流：小改动改完直接跑 `python -X utf8 -m unittest discover -s tests`；动界面时再启动 `python -X utf8 app.py` 实际点一遍（首页 → 学棋谱/人机对战、课程走步/变式、练习衔接、悔棋/新局、求和/认输、音效/节奏）。

---

## 7. 打包 Windows 免安装 exe（可选）

如果另一台电脑不想装 Python，可以用 PyInstaller 打包（开发机上的打包命令）：

```bash
python -X utf8 -m pip install pyinstaller
python -X utf8 -m PyInstaller --noconfirm --clean --onefile --windowed --name "象棋助手" app.py
```

产物在 `dist/象棋助手.exe`（单文件、窗口程序，不弹控制台）。打包产物**不提交 git**，直接上传到 GitHub Releases 作为附件即可。
> 注意：exe 是在 Windows + Python 3.14 下打的；更新代码后要重新打一次，保证 exe 与源码一致。

---

## 8. 已知局限 / 后续可以做

- 规则：长捉、长杀、一将一捉、一将一杀等复杂棋例暂不自动判决（三次重复按和棋处理）；自然限着固定 60 回合，未区分快棋 50 回合。
- 音频：`sound.py` 在非 Windows 平台自动静音（winsound 仅 Windows 可用）。
- 引擎：`engine.py` 是入门陪练级（Alpha-Beta + 置换表 + 静态评估），不是棋软级别。
- 棋谱学堂：可继续加古谱（如《适情雅趣》更多局、《橘中秘》《梅花谱》其余局）或增加“遮住下一手自己猜”的练习模式；加课务必按上面第 3 节用完整原谱/对局并跑校验。
- AI 问答：`llm.py` 使用标准库 `urllib`，只支持 OpenAI 兼容的 `/chat/completions` 接口。
