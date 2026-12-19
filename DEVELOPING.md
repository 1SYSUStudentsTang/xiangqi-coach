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

当前应为 **48 项全部通过**（约 2–10 秒，取决于是否启用 Pikafish）。改了棋谱数据后，这项测试会逐着重放所有主线与变式并检查合法性、终局标注。

---

## 2. 目录与模块职责

```
xiangqi-coach/
├─ app.py              Tkinter 界面与交互：首页 / 对弈视图 / 棋谱学堂切换、棋盘绘制、动画、线程调度、AI 设置
├─ board_layout.py     棋盘自适应布局、翻转坐标换算与棋子尺寸档位（对弈/课堂共用）
├─ eval_display.py     优劣势条（EvalBar）与后台评估控制器（EvalDisplay）
├─ board_setup.py      摆棋对话框（选棋子放置/右键删除/清空/初始局面/先后手）
├─ rules.py            规则内核：FEN、棋盘表示、走法生成、将军判断、中文/ICCS 记谱
├─ game.py             对局状态：走子、悔棋、三次重复、长将判负、自然限着、认输/同意和棋
├─ engine.py           自研 Python 引擎：局面评估 + Alpha-Beta + 置换表 + 静止搜索 + 迭代加深（Pikafish 不可用时回退）
├─ pikafish.py         Pikafish UCI 子进程封装（启动/选项/搜索/超时重启/退出）
├─ ai_engine.py        统一引擎入口：Pikafish 优先，异常/缺失时回退 engine.Engine
├─ coach.py            本地教练：解析中文指令（走法/提示/威胁/局势/规则……），组织讲解与建议
├─ llm.py              可选 AI 自由问答（OpenAI 兼容接口，纯 urllib）；读写 config.json
├─ sound.py            CC0 WAV 音效播放器（winsound）
├─ lesson.py           LessonSession + LessonPractice + LessonView（内嵌课堂，含练习 AI 对话）
├─ lesson_data.py      55 课课程数据（主线 + 逐着讲解 + 变式 + 终局标注）与棋谚
├─ assets/pieces/      gmchess 木质棋子 SVG、32–184px PNG 与 CC BY 4.0 说明
├─ assets/sounds/      7 个 CC0 纯音效 WAV 与来源说明
├─ assets/engine/pikafish/  Pikafish 2026-09-06 Windows 引擎、NNUE 权重、GPL-3.0/NNUE 许可
├─ DESIGN.md           首页、棋子、配色、布局与音效约定
├─ tests/test_core.py  核心逻辑自测（48 项）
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
- **引擎接口**：`engine.evaluate(board)` 返回**红方视角**静态分；`engine.Engine().search(board, side, max_depth=..., time_limit=...)` 返回 `move / score / depth / scores`，其中 `score` 是**走棋方视角**。实际对弈/教练/课堂统一调用 `ai_engine.search(...)`：优先通过 `pikafish.py` 用 UCI 子进程调用 `assets/engine/pikafish/pikafish.exe`（`Threads=2`、`Hash=128`、`MultiPV=5`、`EvalFile=pikafish.nnue`），返回结构保持一致；缺失或异常时自动回退自研引擎。Pikafish 是 GPL-3.0，NNUE 许可见 `assets/engine/pikafish/`。
- **界面视图**：`app.XiangqiApp` 有 `home_view`（首页两卡片 + 右下角 `AI设置`）、`game_view`（对弈）、`lesson_view`（懒加载的棋谱学堂内嵌视图）；切换统一走 `_show_view('home' | 'game' | 'lesson')`。首页卡片：`学棋谱` → `_open_lessons()`；`人机对战` → `_enter_play_from_home()`。
- **模式与摆棋**：`MODE_OPTIONS` 为 `我执红 vs 电脑`、`我执黑 vs 电脑`、`两边由我接手`（`mode_key='pvp'`，红黑双方都由玩家走）。对弈页 `摆棋` 调用 `board_setup.open_board_setup()` 返回 FEN 后由 `_apply_setup_fen()` 重建 `Game`。
- **课堂练习两边都由我下**：`LessonPractice(..., both_sides=True)` 时 `controls(side)` 对红黑双方都为真，`undo()` 只撤一步；`LessonView` 练习控制区的 `both_chk`（“两边都由我下”）调用 `_on_practice_both_toggle()` 切换：勾选时取消 AI 计时/队列、`coach.human_sides={RED,BLACK}`、`_start_practice_ai()` 直接返回；取消勾选时若轮到电脑则恢复跟谱或较强 AI 应手。课堂练习不再提供摆棋。
- **课堂电脑节奏**：`LESSON_PACE_OPTIONS=['快','标准','慢']`，`LESSON_PACE_DELAY_MS={'快':220,'标准':900,'慢':1800}`，默认 `慢`。`_start_practice_ai()` 记录 `practice_ai_started`；书谱应手用 `after(delay)`，引擎结果到达后在 `_poll_practice_ai()` 补足剩余等待时间，统一由 `_finish_practice_ai()` 落子；切换节奏下一手生效，`_cancel_practice_after()`/版本号处理悔棋、重来、退出。练习布局隐藏自动播放按钮与快捷键提示，显示“电脑节奏”下拉框和“两边都由我下”。
- **棋盘方向与缩放**：对弈模式 `black_ai` 自动 180° 翻转；课堂用 `LessonView.flipped`（左侧“翻转棋盘”）独立控制。显示/点击统一经 `BoardLayout.point(..., flipped)` 与 `square_at(..., flipped)` 换算。画布 `<Configure>` 时重建 `BoardLayout`，按实际宽高计算格距、边距、棋子直径并重绘；棋子从 32–184px 预渲染 PNG 中取最接近的一档。
- **对局进行中回首页**：保留当前对局；已结束的对局回到首页后再点“人机对战”会开新局。
- **棋谱学堂在当前界面练习**：`LessonPractice(fen, book_nodes=..., book_idx=...)` 保存起始局面、玩家执方、独立 `Game` 与跟谱状态；点击“在课堂内和电脑练”进入练习，不离开 `LessonView`。玩家走对当前主线谱着或某个变式首着时，电脑按谱延迟约 0.22 秒应手；玩家脱谱或棋谱/变式到结尾后，改用 `PRACTICE_OFFBOOK_SEARCH = (6, 2.6)` 的较强 AI 在线程中搜索；每次 `play` 前保存跟谱快照，`悔棋` 撤回玩家与电脑一轮并恢复对应状态，`重来` 恢复起始局面与跟谱状态，`返回讲解` 恢复原 `LessonSession` 步数。
- **课堂练习 AI 对话**：`LessonView` 接收主程序的 `llm_client`，内部维护独立 `Coach`；进入练习时切换为练习布局（隐藏棋谚/变式/底部说明，压缩讲解与着法记录），在右侧显示 `AI 对话` 面板（`practice_chat_text` + `practice_chat_entry` + 发送按钮 + `practice_quick_btns` 四个快捷按钮：`提示一步 / 分析局面 / 对方威胁 / 换一个`）。提问在线程中调用 `Coach.respond(text, practice.game.clone())`，用 `practice_chat_version` 与历史长度判断回答是否过期；`提示` 的 `highlight` 会在练习棋盘上画箭头，`走/悔棋/重来` 的 `action` 会作用于当前练习。`app._open_settings` 保存后调用 `lesson_view.set_llm()` 同步新配置。
- **优劣势显示**：`eval_display.EvalDisplay.update(board, side, result)` 对同一局面去重，先同步 `engine.evaluate` 显示静态分，再后台调用 `ai_engine.evaluate_for_red`（Pikafish 短搜索并换算为红方视角）更新 `EvalBar`；版本号忽略过期结果，`close()` 取消耗时回调。对弈页在 `_update_status` 中刷新，课堂在 `_refresh` / `_refresh_practice` 中刷新；终局直接显示红/黑胜势或均势。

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

- 共 55 课：开局棋理 3（《橘中秘》2 + 《梅花谱》顺炮 1）+ 当头炮对屏风马 6 + 冷门奇兵 6 + 名局赏析 14 + 基本杀法 2 + 古谱残局 24。
- 按起始局面自动标注类型：`全局` 26 课（标准开局 `START_FEN`），`残局` 26 课（自定义 FEN）；`LessonView` 顶部提供 `全部 / 全局 / 残局` 筛选，目录项与来源栏同步显示类型。
- **1844 着主线 + 22 个变式**；另含 10 条有出处的棋谚（4 条《橘中秘·全旨》、6 条常见象棋棋谚）。
- 当头炮对屏风马 6 局（《梅花谱》上卷屏风马破当头炮）：破巡河车吃卒用炮打象（38）、破炮先去象后上三路马（40）、破炮打象后换士上右马（44）、退炮破巡河车挺兵兑卒（60）、退右炮破过河车贪吃卒（38）、飞象进马破过河车边马（28）；全部从标准开局起手并逐着校验合法。
- 名局赏析 14 局：橘中秘全局谱 4 局、梅花谱其余全局 2 局、谢侠逊等近代名家对局 4 局、胡荣华—杨官璘名局 4 局；全部从标准开局起手并逐着校验合法。
- 古谱残局覆盖 8 部古谱：《橘中秘》《梅花谱》《适情雅趣》《梦入神机》《烂柯神机》《韬略元机》《蕉窗逸品》《四大名局》。
- 《蕉窗逸品》4 局（项庄舞剑、桃红柳绿、二炮争先、双擒四将）与《四大名局》4 局（千里独行、尺蚓降龙、七星聚会、野马操田）；后两局中千里独行、尺蚓降龙因公开数据后段含非法手，只收录前 55/63 着合法节选。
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

- 首页右下角 `AI设置` 填 OpenAI 兼容接口地址、模型名、API Key；设置保存到同目录 `config.json`（**已在 `.gitignore` 中，请勿提交密钥**）。OpenCode Go 用 `https://opencode.ai/inference/go/v1` + `deepseek-v4.1-flash`；`LLMClient` 会自动发送 `User-Agent` 和 `x-opencode-session` / `x-opencode-client` 请求头。保存后同步更新主对弈与课堂 `LessonView` 的 `Coach`。
- 不填 API Key 时只用本地教练，不联网。`llm.py` 里 `LLMClient` 只在用户发送自由问题且已配置时才发请求，网络请求不阻塞 Tkinter 主线程（`app.py` 用队列 + 后台线程，主循环 `_poll_queue` 处理消息）。
- 复制 `config.json.example`（如果以后加了示例）或直接在界面里保存即可。

---

## 5. 界面层容易踩的点

- 改动棋盘尺寸/布局时，几何计算集中在 `board_layout.py` 的 `BoardLayout`，`app.py` 和 `lesson.py` 各自只负责按布局绘制/换算点击；两处 `_draw_board` 的视觉比例要同步调整。画布实际尺寸变化由 `<Configure>` 重建 `BoardLayout` 并重绘，窗口默认 `1200×740`，最小 `1100×690`。
- 翻转只改变显示坐标，不改变 `game.board` / 着法坐标：所有绘制与点击都应通过 `_pt` / `BoardLayout` 换算，不要在别处直接拿行列当像素用。新增棋子尺寸时要同步生成 `assets/pieces/{red,black}_{name}_{size}.png` 并更新 `board_layout.PIECE_SIZES`。
- 对局视图的动画/电脑落子节奏在 `app.py`：`_do_move` → 动画 → `_maybe_play_pending_ai` / `_start_ai`；`_cancel_animations` 处理悔棋/新局时取消动画。
- 棋谱学堂的课程目录是可滚动的 `Canvas + Frame`（55 课后列表约 2850px 高，窗口内显示约 560px）：点课程/切换时 `_ensure_lesson_visible(index)` 会滚到当前课；`on_hide()` 里会解绑 `<MouseWheel>`，避免抢主界面的滚轮。
- 改 `lesson.py` 的 `LessonView` 时注意它是 `tk.Frame` 内嵌主窗口，**不是**独立 `Toplevel`；`on_show()` / `on_hide()` 由 `app._show_view` 调用。练习布局由 `_set_practice_layout(True/False)` 统一切换，新增控件时确保讲解模式与练习模式都能恢复；聊天回复必须走队列/`after`，不要从后台线程直接改 Tk 控件。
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

当前工作流：小改动改完直接跑 `python -X utf8 -m unittest discover -s tests`；动界面时再启动 `python -X utf8 app.py` 实际点一遍（首页 → AI设置/学棋谱/人机对战、两边接手与摆棋、课程走步/变式、练习两边都由我下/AI 对话、悔棋/新局、求和/认输、音效/节奏、执黑翻转、课堂翻转、放大窗口）。

---

## 7. 打包 Windows 免安装 exe（可选）

如果另一台电脑不想装 Python，可以用 PyInstaller 打包（开发机上的打包命令）：

```bash
python -X utf8 -m pip install pyinstaller
python -X utf8 -m PyInstaller --noconfirm --clean --onefile --windowed --add-data "assets;assets" --name "象棋助手" app.py
```

产物在 `dist/象棋助手.exe`（单文件、窗口程序，不弹控制台；会包含 `assets/engine/pikafish/` 的引擎与 NNUE 权重，体积约增加 56MB，并随附 GPL-3.0/NNUE 许可）。打包产物**不提交 git**，直接上传到 GitHub Releases 作为附件即可。
> 注意：exe 是在 Windows + Python 3.14 下打的；更新代码后要重新打一次，保证 exe 与源码一致。

---

## 8. 已知局限 / 后续可以做

- 规则：长捉、长杀、一将一捉、一将一杀等复杂棋例暂不自动判决（三次重复按和棋处理）；自然限着固定 60 回合，未区分快棋 50 回合。
- 音频：`sound.py` 在非 Windows 平台自动静音（winsound 仅 Windows 可用）；`move.wav` 为 CC0 棋类移动声，`capture.wav` 与 `check.wav` 为纯木质吃子/将军音效，不含语音。
- 引擎：默认优先 Pikafish（本地 UCI，NNUE）；`engine.py` 自研 Python 引擎仅作为缺失/失败回退。Pikafish 在 Windows x86-64 可用，其他平台需换对应可执行文件。
- 棋谱学堂：可继续加古谱（如《适情雅趣》更多局、《橘中秘》《梅花谱》其余局）或增加“遮住下一手自己猜”的练习模式；加课务必按上面第 3 节用完整原谱/对局并跑校验。
- AI 问答：`llm.py` 使用标准库 `urllib`，只支持 OpenAI 兼容的 `/chat/completions` 接口。
