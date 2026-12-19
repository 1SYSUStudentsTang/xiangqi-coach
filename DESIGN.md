# 中国象棋 · AI 陪练 Design System

## 1. Atmosphere & Identity

像一张干净的浅米绿纸面，配青玉色按钮和温润木质棋盘。整体轻盈、克制、易读：首页以淡青圆章、两角棋盘格和柔和弧线点出棋文化；进入对弈后，白色面板与青绿状态栏把注意力留给棋盘和教练。

## 2. Color

### Palette

项目使用固定浅色主题，不提供系统主题切换。

| Role | Token | Value | Usage |
|------|-------|-------|-------|
| Surface/primary | --surface-primary | #F2F6F1 | 窗口与首页背景 |
| Surface/panel | --surface-panel | #FFFFFF | 对弈与课堂面板 |
| Surface/input | --surface-input | #FCFEFC | 聊天、讲解、输入框 |
| Surface/soft | --surface-soft | #E8F3EE | 提示条、变式按钮、选中项 |
| Board/background | --board-background | #F1D6A0 | 棋盘底色 |
| Text/primary | --text-primary | #263B34 | 主文字与首页标题 |
| Text/muted | --text-muted | #6E8178 | 标签、提示与次要文字 |
| Accent/primary | --accent-primary | #2F7D6A | 首页按钮、重点 |
| Accent/hover | --accent-hover | #3B917B | 按钮悬停 |
| Accent/pressed | --accent-pressed | #256A5A | 按钮按下 |
| Header/surface | --header-surface | #2F6F61 | 状态栏与课堂目录标题 |
| Header/text | --header-text | #F8FCFA | 深色标题栏文字 |
| Border/default | --border-default | #C8DDD5 | 面板、输入框、分隔线 |
| Status/hint | --status-hint | #267A67 | 推荐着法与课程箭头 |
| Status/proposal | --status-proposal | #D9772F | 用户提议着法 |
| Status/error | --status-error | #B23A32 | 警告、无效操作 |
| Piece/red | --piece-red | #B02A1E | 红方与选中反馈 |
| Piece/black | --piece-black | #20242B | 黑方 |

### Rules

- 青玉色只用于主要行动、状态栏和当前重点。
- 浅绿用于次级强调，不把整页染绿。
- 新增颜色先加入本表。

## 3. Typography

### Scale

| Level | Size | Weight | Usage |
|-------|------|--------|-------|
| Display | 34 | 700 | 首页“中国象棋” |
| H1 | 19 | 700 | 首页入口按钮 |
| H2 | 12 | 700 | 状态栏与课程目录标题 |
| Body | 10 | 400 | 聊天与课程正文 |
| Body/sm | 9 | 400 | 控件与辅助信息 |
| Caption | 8 | 400 | 来源、棋谚与快捷键提示 |

### Font Stack

- UI：微软雅黑、Microsoft YaHei、黑体、SimHei、Arial。
- 标题：楷体、KaiTi、华文楷体、STKaiti、微软雅黑。
- 棋子：gmchess 木质 PNG，运行时不依赖字体。

## 4. Spacing & Layout

### Base Unit

以 4px 为基础单位；棋盘几何按画布实际尺寸自适应计算，不再固定格距。

| Token | Value | Usage |
|-------|-------|-------|
| --space-1 | 4px | 紧凑控件间隔 |
| --space-2 | 8px | 同组标签与控件 |
| --space-3 | 12px | 面板内边距 |
| --space-4 | 16px | 按钮水平内边距 |
| --space-6 | 24px | 并列入口间距 |
| --space-8 | 32px | 标题与入口区间隔 |

### Layout

Layout: 首页 - 在空窗口中提供两个明确入口 -> cover + cluster (skipped: StyleGallery host unreachable); scroll owner: none; anti-patterns: 重复说明卡、装饰图标、标题下副标题和多层容器。

- 首页内容居中：标题在上，两个入口并排；右下角放一个轻量 `AI设置` 按钮，不抢占主入口。
- 首页没有滚动区域；对弈和课堂保持桌面窗口布局。
- 对弈与课堂的棋盘画布随窗口伸缩；放大窗口时格距、边距、棋子直径、河界文字与标注按同一比例放大。
- 对弈执黑（`black_ai`）时棋盘自动 180° 翻转，黑方在下；课堂左侧提供独立“翻转棋盘”开关，讲解、变式与练习共用该方向。

## 5. Components

### HomeEmblem

- **Structure**: 92px Canvas 圆章，淡青底、5x5 棋盘格、九宫斜线和一红一墨两枚小棋子。
- **Background**: 两角淡青棋盘格、柔和同心弧线与少量朱砂/青绿圆点，透明度低、不抢文字。
- **Accessibility**: 纯装饰不承载信息，标题和按钮仍是唯一操作入口。

### HomeEntryButton

- **Structure**: `ttk.Button`，青玉色填充，直接承载“学棋谱”或“人机对战”。
- **Spacing**: 水平 16px、垂直 12px；按钮间 24px；标题与按钮组 32px。
- **States**: default、hover、pressed、focus；本页不使用 disabled。
- **Accessibility**: 原生 Tab 导航、Space 激活、可见焦点；白字与青玉底满足对比度要求。
- **Motion**: 仅即时颜色反馈，不改变尺寸。

### PieceImage

- **Structure**: Canvas `create_image` 加载 gmchess 木质透明 PNG。
- **Variants**: 红方/黑方；预渲染 32–184px（8px 一档）透明 PNG，运行时按当前棋盘格距取最接近的尺寸档位。
- **States**: 静止、滑行、被吃缩小；选中与提示继续由 Canvas 图形叠加。
- **Accessibility**: 木质汉字与红黑配色共同区分阵营。
- **Motion**: 沿用既有滑动与吃子节奏。

### LessonTypeFilter

- **Structure**: 左侧目录顶部三枚紧凑筛选按钮 `全部 / 全局 / 残局`，显示数量。
- **States**: 当前项青玉底白字，未选项浅绿底深青字；切换筛选时保留当前课进度，若不匹配则跳到该类型第一课。
- **Labels**: 目录项以 `[全局]` / `[残局]` 开头，右侧来源栏同步显示类型。
- **Rule**: 起始 FEN 等于标准开局为“全局”，自定义局面为“残局”。

### LessonSaying

- **Structure**: 课堂右侧浅绿提示条，显示“棋谚 · 内容 —— 出处”。
- **Variants**: 10 条轮换；4 条《橘中秘·全旨》，6 条常见棋谚。
- **Accessibility**: 8px 以上辅助文字使用深青绿，保证浅底对比度。
- **Layout**: 位于课程来源下方、当前着法标题上方。

### BoardSetupDialog

- **Structure**: 模态摆棋窗口：左侧棋盘，右侧两排红/黑棋子调色板、删除/清空/初始局面、红黑先走单选与完成/取消。
- **Interaction**: 选棋子后点棋盘放置，右键删除；放置帅/将时自动移走同色旧帅/将；完成前校验棋盘恰有一个红帅和一个黑将。
- **Entry**: 对弈页第二行 `摆棋` 按钮；完成后返回标准 FEN。课堂练习不提供摆棋，而是“两边都由我下”开关。
- **States**: 未选工具、已选棋子/删除工具、校验失败提示。

### LessonPractice

- **Structure**: 课堂内练习状态，不离开当前 `LessonView`；复用棋盘点击与本地引擎，并记录从进入练习处开始的主线/变式跟谱状态。
- **States**: 未选择、已选子（合法目标点提示）、跟谱应手、脱谱后较强 AI 思考、结束；右侧状态栏显示“跟谱中 / 已脱谱 / 棋谱已到结尾”。
- **Behavior**: 默认玩家走对谱着或变式首着时电脑按棋谱下一着应手；玩家走出谱外或棋谱/变式到结尾后，电脑切换 `PRACTICE_OFFBOOK_SEARCH=(6, 2.6)` 的较强 AI（默认由 Pikafish 执行），且本局后续不再回谱。勾选 **两边都由我下** 后红黑双方都由玩家走、电脑不自动应手，悔棋只撤一步；取消勾选后恢复电脑应手。
- **Chat**: 练习模式右侧内嵌 `AI 对话` 面板（对话记录 + 快捷按钮 `提示一步 / 分析局面 / 对方威胁 / 换一个` + 输入框 + 发送按钮），复用本地教练与已配置的 OpenAI 兼容模型；支持“提示/局势/对方有什么威胁”等指令及自由问答，推荐着法在棋盘上画箭头，`走/悔棋/重来` 可直接作用于练习。
- **Eval**: 对弈页、课堂讲解与课堂练习都常驻 `EvalBar` 优劣势条（红方视角）：静态评估立即显示，Pikafish 后台短搜索更新；红优/黑优/均势/终局胜势用颜色与条长区分。
- **Controls**: 重来、悔棋（撤回双方一轮并恢复跟谱快照）、返回讲解；原课程步数不变。练习控制区另有“电脑节奏（快 / 标准 / 慢，默认慢约 1.8 秒）”和“两边都由我下”开关；自动播放按钮在练习中隐藏。
- **Feedback**: 落子/吃子/将军使用纯木质音效，结束播放胜负和提示。

### 音频反馈

- 7 个 WAV 位于 `assets/sounds/`，由 `SoundPlayer` 异步播放。
- 落子使用 CC0 棋类移动声；吃子、将军使用纯木质敲击声；无效操作、胜负与和棋使用短提示音，全部不含语音。
- 非 Windows 或关闭开关时静默，不阻塞界面。

## 6. Motion & Interaction

| Type | Duration | Usage |
|------|----------|-------|
| Fast slide | 140ms | 快节奏落子 |
| Standard slide | 230ms | 默认落子 |
| Slow slide | 360ms | 慢节奏落子 |
| Settle | 110–260ms | 落定光环与吃子余韵 |
| Audio | 70–590ms | 棋类与界面音效 |

- 动画只由落子、吃子、将军或无效操作触发。
- 悬停与焦点只改变颜色或焦点环，不改变控件几何。
- 悔棋、新局和模式切换继续取消动画。

## 7. Depth & Surface

### Strategy

mixed：浅色面板使用 1px 淡青边框，木质棋子自带投影，不增加玻璃、模糊或发光效果。

## 8. Accessibility Constraints & Accepted Debt

- 首页入口支持键盘导航与 Space 激活，目标大于 24x24。
- 首页白字青玉底、状态栏浅字深青底、正文深墨白底满足 WCAG AA 对比度。
- 本变更保持桌面 Windows + Tkinter 范围，不虚构移动端或系统主题支持。

本变更不新增已接受债务。既有桌面固定主题、Tkinter 辅助功能树限制不在本次范围内。

## 9. Ideal State & Gap Ledger

- Persona: 第一次打开的棋友 -> 选择课程或对战；进入后 -> 看棋盘、问教练或学习古谱。
- Ideal state: 首页三秒内只呈现标题和两个入口；对弈/课堂清爽统一、文字不拥挤；音效自然短促；古谱课程有明确来源与逐步讲解。

| ID | Screen / state | Gap | Principle or rule broken | Evidence | Fix | Proof | Status |
|----|----------------|-----|--------------------------|----------|-----|-------|--------|
| G1 | 首页 / 默认 | 旧版副标题、六行介绍和底部提示重复功能 | 层级与信息精简 | `../qa-captures/xiangqi-home.png` | 仅保留标题和两个入口 | `../qa-captures/xiangqi-fresh-home.png` | closed |
| G2 | 对弈与课堂 / 棋子 | 旧圆形文字棋子缺乏质感 | 辨识度与一致性 | `../qa-captures/xiangqi-game.png` | 接入 gmchess 木质透明 PNG | `../qa-captures/xiangqi-fresh-game.png`、`../qa-captures/xiangqi-fresh-lesson.png` | closed |
| G3 | 全界面 / 配色 | 旧深褐背景偏沉重，欢迎语过长 | 简洁清新 | 旧版截图与源码 | 浅米绿、白色面板、青玉强调与三行欢迎语 | `../qa-captures/xiangqi-fresh-*.png` | closed |
| G4 | 音效 | 旧版为程序合成简单音 | 真实、克制的反馈 | `sound.py` 旧实现 | 接入 CC0 棋类移动、纯木质吃子/将军与界面提示音 | 资源格式校验与真实应用播放测试 | closed |
| G5 | 首页 | 只有标题和按钮，缺少棋文化识别 | 简洁但有记忆点 | `../qa-captures/xiangqi-fresh-home.png` | 淡青圆章、棋盘角格与柔和弧线 | `../qa-captures/xiangqi-home-patterns.png` | closed |
| G6 | 课堂练习 | 点练习会跳回主界面，切换和回退割裂 | 就地操作与可逆性 | 旧 `_play_from_lesson` 流程 | `LessonPractice` 当前界面练习、悔棋/重来/返回 | `../qa-captures/xiangqi-practice-selected.png`、`xiangqi-practice-ai.png` | closed |
| G7 | 古谱来源 | 来源集中、长名局缺失 | 课程广度 | 旧 28 课目录 | 新增《蕉窗逸品》4 局与《四大名局》4 局 | 36 课目录与全部主线校验 | closed |
| G8 | 棋谱类型 | 全局与残局混在同一目录，仅靠类别名区分 | 信息分类清晰 | 旧课程目录 | 类型字段 + `[全局]/[残局]` 标识 + 三态筛选 | `../qa-captures/xiangqi-lesson-types-*.png` | closed |
| G9 | 全局棋谱数量 | 全局仅 10 课，历史名局不足 | 课程广度 | 旧全局筛选 | 新增“名局赏析”16 局（橘中秘/梅花谱/近代名家/胡杨名局） | 全局筛选 26 课与全部主线校验 | closed |
| G10 | 执黑视角 / 课堂翻转 / 窗口放大 | 执黑仍红方在下；课堂无法翻转；放大窗口棋盘棋子固定不变 | 视角一致性与可读性 | 旧固定尺寸界面 | 执黑自动翻转；课堂“翻转棋盘”开关；`BoardLayout` 自适应格距与 32–184px 棋子档位 | `../qa-captures/xiangqi-black-flip.png`、`xiangqi-lesson-flip.png`、`xiangqi-game-large.png`、`xiangqi-lesson-large.png` | closed |
| G11 | 课堂练习跟谱 | 练习时电脑只按引擎走，照谱练习时电脑不按谱应手 | 按谱练习的可用性 | 旧 `LessonPractice` 仅按弱引擎应手 | 跟谱状态机：走对谱着/变式首着按谱应手，脱谱或到结尾切较强 AI，悔棋/重来恢复状态 | `../qa-captures/xiangqi-practice-follow-book.png`、`xiangqi-practice-offbook.png` | closed |
| G12 | 课堂练习 AI 对话 | 自己下棋时没有对话入口，无法边练边问 | 练习与问答连续性 | 旧 `LessonView` 无聊天区 | 练习布局内嵌 AI 对话面板，复用 Coach/OpenCode Go 设置，支持提示箭头与走/悔棋/重来动作 | `../qa-captures/xiangqi-practice-chat.png` | closed |
| G13 | 本地棋力引擎 | 自研 Python 引擎棋力有限，AI 问答只能依赖弱本地推演 | 棋力与推演可靠性 | `engine.py` 自研搜索 | 内置 Pikafish 2026-09-06 + NNUE，UCI 子进程统一接入教练/对弈/课堂，失败回退自研引擎 | 48 项测试、`engine_label` 显示 Pikafish、自由吃子/开局搜索验证 | closed |
| G14 | 自由摆棋 / 两边接手 / AI设置入口 | 人机对战无法两边接手摆棋，AI设置藏在游戏页 | 可控性与入口层级 | 旧固定模式与游戏页按钮 | 新增“两边由我接手”模式、`BoardSetupDialog`（对弈页摆棋）、首页右下角 `AI设置` | `../qa-captures/xiangqi-home-ai-settings.png`、`xiangqi-board-setup.png`、`xiangqi-takeover-setup.png` | closed |
| G15 | 课堂练习两边都由我下 | 课堂练习只能自己走一方，不能自己把红黑双方都走一遍 | 谱着演练自由度 | 旧 `LessonPractice` 单方人类控制 | 练习控制区“两边都由我下”开关：双边点击/单步悔棋/关闭后恢复 AI 跟谱，移除课堂摆棋 | `../qa-captures/xiangqi-lesson-both-sides.png` | closed |
| G16 | 常驻优劣势 + 课堂快捷对话 | 对弈/棋谱看不到局面优劣势；课堂练习对话只能手输 | 局面可读性与练习效率 | 旧无评估条与快捷按钮 | 共用 `EvalBar/EvalDisplay`（静态→Pikafish），对弈/讲解/练习常驻；练习 AI 对话加四个快捷按钮 | `../qa-captures/xiangqi-game-eval.png`、`xiangqi-lesson-eval.png`、`xiangqi-practice-quick-chat.png` | closed |
| G17 | 课堂练习电脑节奏 | 课堂切到自己对战时电脑应手太快 | 练习思考节奏 | 旧固定 220ms 应手 | 练习控制区“电脑节奏（快/标准/慢，默认慢约 1.8 秒）”，书谱与脱谱 AI 均遵守最小等待 | `../qa-captures/xiangqi-lesson-pace.png` | closed |
