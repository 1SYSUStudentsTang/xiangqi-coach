# -*- coding: utf-8 -*-
"""中国象棋 · AI 陪练 —— Tkinter 图形界面。

运行：python app.py
"""

import os
import sys
import math
import time
import random
import threading
import queue
import tkinter as tk
from tkinter import ttk, messagebox, font as tkfont

if getattr(sys, 'frozen', False):
    # PyInstaller 打包后：__file__ 在临时解包目录，配置与日志应放在 exe 同目录
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import rules
import engine
import ai_engine
import llm as llm_mod
import sound as sound_mod
from game import Game
from coach import Coach, Reply
from rules import RED, BLACK, DISPLAY, other, side_name, move_to_notation
from board_layout import BoardLayout, PIECE_SIZES
from eval_display import EvalBar, EvalDisplay

CONFIG_PATH = os.path.join(BASE_DIR, 'config.json')

# ---------------- 配色与尺寸 ----------------
C_BG_DARK = '#F2F6F1'
C_FRAME = '#FFFFFF'
C_BOARD = '#F1D6A0'
C_BOARD_BORDER = '#9B7B55'
C_LINE = '#8B6C49'
C_PIECE_FACE = '#FAF1DC'
C_RED = '#B02A1E'
C_BLACK = '#20242B'
C_SELECT = '#2F8F78'
C_TARGET = '#2E8B6E'
C_CAPTURE = '#C84B3D'
C_HINT = '#267A67'
C_PROPOSAL = '#D9772F'
C_PANEL = '#FFFFFF'
C_TEXT = '#263B34'
C_ACCENT = '#2F7D6A'
C_ACCENT_HOVER = '#3B917B'
C_ACCENT_PRESSED = '#256A5A'
C_BORDER = '#C8DDD5'
C_MUTED = '#6E8178'
C_SOFT = '#E8F3EE'
C_HEADER = '#2F6F61'
C_HEADER_TEXT = '#F8FCFA'
C_HEADER_MUTED = '#D8ECE4'
C_INPUT_BG = '#FCFEFC'

MARGIN_X = 46
MARGIN_Y = 38
CELL = 58

MODE_OPTIONS = ['我执红 vs 电脑', '我执黑 vs 电脑', '两边由我接手']
MODE_KEYS = {
    '我执红 vs 电脑': ('red_ai', {RED}),
    '我执黑 vs 电脑': ('black_ai', {BLACK}),
    '两边由我接手': ('pvp', {RED, BLACK}),
}
LEVEL_OPTIONS = ['入门', '普通', '较强']
LEVEL_PARAMS = {'入门': (2, 0.3), '普通': (4, 1.2), '较强': (6, 2.6)}

# 节奏：落子滑行动画时长 slide(ms)、落定后的光环/吃子余韵时长 settle(ms)、
# 电脑从开始思考到真正落子的最短等待时间 ai_min(ms)——只影响观感，不影响棋力。
PACE_OPTIONS = ['快', '标准', '慢']
PACE_PARAMS = {
    '快': {'slide': 140, 'settle': 110, 'ai_min': 260},
    '标准': {'slide': 230, 'settle': 190, 'ai_min': 800},
    '慢': {'slide': 360, 'settle': 260, 'ai_min': 1500},
}


def pick_font(root, candidates, default='Arial'):
    try:
        fams = set(tkfont.families(root))
    except Exception:
        fams = set()
    for name in candidates:
        if name in fams:
            return name
    return default


def _blend(c1, c2, t):
    """两个 #RRGGBB 颜色按 t（0→c1，1→c2）线性混合。"""
    t = max(0.0, min(1.0, t))
    a = (int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16))
    b = (int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16))
    return '#%02X%02X%02X' % tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


class PieceImages:
    """按棋子与显示尺寸缓存透明 PNG，供对弈和课堂共用。"""

    def __init__(self) -> None:
        self._cache: dict[tuple[str, int], tk.PhotoImage] = {}

    def get(self, piece: str, diameter: int) -> tk.PhotoImage:
        size = min(PIECE_SIZES, key=lambda value: abs(value - diameter))
        key = (piece, size)
        if key not in self._cache:
            name = {
                'K': 'king', 'A': 'advisor', 'B': 'bishop', 'N': 'knight',
                'R': 'rook', 'C': 'cannon', 'P': 'pawn',
            }[piece.upper()]
            side = 'red' if piece.isupper() else 'black'
            resource_root = getattr(sys, '_MEIPASS', BASE_DIR)
            path = os.path.join(resource_root, 'assets', 'pieces', f'{side}_{name}_{size}.png')
            self._cache[key] = tk.PhotoImage(file=path)
        return self._cache[key]


class XiangqiApp:
    def __init__(self, root):
        self.root = root
        root.title('中国象棋 · AI 陪练')
        root.configure(bg=C_BG_DARK)
        root.geometry('1200x740')
        root.minsize(1100, 690)

        self.ui_font = pick_font(root, ['微软雅黑', 'Microsoft YaHei', '黑体', 'SimHei'])
        self.piece_font = pick_font(root, ['楷体', 'KaiTi', '华文楷体', 'STKaiti', '微软雅黑'])

        # 线程/状态与默认值（界面搭建前就需要）
        self.q = queue.Queue()
        self.version = 0
        self.coach_busy = False
        self.llm_waiting = False       # 教练正在等待 AI 接口（网络等待时不阻塞棋盘操作）
        self.ai_thinking = False
        self.selected = None
        self.legal_targets = {}        # (r,c) -> move
        self.hint = None               # (move, kind)
        self.level = LEVEL_OPTIONS[1]
        self.pace = PACE_OPTIONS[1]
        self.pace_params = dict(PACE_PARAMS[self.pace])
        self.mode_key, hs = MODE_KEYS[MODE_OPTIONS[0]]
        self.human_sides = set(hs)

        # 动画 / 反馈 / 电脑落子节奏相关状态
        self.sound = sound_mod.SoundPlayer(enabled=True)
        self.effect = None             # 正在播放的落子/吃子动画
        self.flash = None              # 无效点击的红色提示圈
        self.banner = None             # 胜负横幅 {'title', 'sub'}
        self.pending_result = None     # 动画播完后再宣布的胜负结果
        self.pending_ai = None         # 引擎已算好、等待“最短思考时间”到点的电脑着法
        self.ai_start_time = 0.0
        self._anim_timer = None
        self._pending_timer = None
        self._warned_keys = set()     # 已提醒过长将风险的“局面+方”
        self.lesson_view = None        # 棋谱学堂视图（首次进入时创建）
        self.current_view = None
        self.piece_images = PieceImages()

        self._setup_style()
        self._build_ui()

        # 配置与教练
        self.cfg = llm_mod.load_config(CONFIG_PATH)
        self.llm_client = llm_mod.LLMClient(self.cfg) if llm_mod.config_enabled(self.cfg) else None
        self.coach = Coach(self.llm_client)
        self.coach.status_cb = lambda msg: self.q.put(('status', msg))
        self.coach.human_sides = set(hs)

        self._new_game(silent=True)
        self._welcome()
        self.root.after(60, self._poll_queue)
        self.root.protocol('WM_DELETE_WINDOW', self._on_close)
        self._show_view('home')       # 启动先显示首页：学棋谱 / 人机对战

    # ==================================================================
    # 界面搭建
    # ==================================================================
    def _setup_style(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use('clam')
        except Exception:
            pass
        style.configure('TButton', font=(self.ui_font, 9), padding=(7, 5),
                        background='#F7FBF9', foreground='#2B4A40',
                        bordercolor=C_BORDER, focuscolor=C_ACCENT)
        style.map('TButton',
                  background=[('pressed', '#C4DED4'), ('active', '#D7EAE3')],
                  foreground=[('disabled', '#A7B4AE'), ('active', '#1E4D40')])
        style.configure('TCombobox', font=(self.ui_font, 9), padding=(4, 2),
                        fieldbackground=C_INPUT_BG, background=C_SOFT,
                        foreground=C_TEXT, arrowcolor=C_ACCENT)
        style.map('TCombobox', fieldbackground=[('readonly', C_INPUT_BG)],
                  selectbackground=[('readonly', C_SOFT)],
                  selectforeground=[('readonly', C_TEXT)])
        style.configure('Home.TButton', font=(self.ui_font, 19, 'bold'), padding=(16, 12),
                        background=C_ACCENT, foreground='#FFFFFF',
                        bordercolor=C_ACCENT, focuscolor='#F4FBF8')
        style.map('Home.TButton',
                  background=[('pressed', C_ACCENT_PRESSED), ('active', C_ACCENT_HOVER)],
                  foreground=[('pressed', '#FFFFFF'), ('active', '#FFFFFF')])
        style.configure('Vertical.TScrollbar', arrowsize=12)

    def _build_ui(self):
        self.game_view = main = tk.Frame(self.root, bg=C_BG_DARK)
        main.columnconfigure(0, weight=1)
        main.columnconfigure(1, weight=1)
        main.rowconfigure(0, weight=1)

        # ---------------- 左侧棋盘 ----------------
        left = tk.Frame(main, bg=C_FRAME, highlightbackground=C_BORDER, highlightthickness=1)
        left.grid(row=0, column=0, sticky='nsew', padx=(0, 10))
        cw = MARGIN_X * 2 + 8 * CELL
        ch = MARGIN_Y * 2 + 9 * CELL
        self.layout = BoardLayout(cw, ch)
        self.canvas = tk.Canvas(left, width=cw, height=ch, bg=C_BOARD,
                                highlightthickness=0, cursor='arrow')
        self.canvas.pack(fill='both', expand=True, padx=10, pady=10)
        self.canvas.bind('<Configure>', self._on_canvas_configure)
        self.canvas.bind('<Button-1>', self._on_click)
        self.canvas.bind('<Motion>', self._on_motion)

        # ---------------- 右侧面板 ----------------
        right = tk.Frame(main, bg=C_PANEL, highlightbackground=C_BORDER, highlightthickness=1)
        right.grid(row=0, column=1, sticky='nsew')
        right.columnconfigure(0, weight=1)
        right.rowconfigure(4, weight=1)

        # 状态栏
        head = tk.Frame(right, bg=C_HEADER)
        head.grid(row=0, column=0, sticky='ew')
        self.turn_label = tk.Label(head, text='', font=(self.ui_font, 12, 'bold'),
                                   bg=C_HEADER, fg=C_HEADER_TEXT, anchor='w', padx=12, pady=8)
        self.turn_label.pack(side='left', fill='x', expand=True)
        self.engine_label = tk.Label(head, text='', font=(self.ui_font, 8),
                                     bg=C_HEADER, fg=C_HEADER_MUTED, padx=10)
        self.engine_label.pack(side='right')

        # 控制栏（第一行：模式 / 难度 / 节奏）
        ctrl = tk.Frame(right, bg=C_PANEL)
        ctrl.grid(row=1, column=0, sticky='ew', padx=10, pady=(8, 2))
        tk.Label(ctrl, text='模式', font=(self.ui_font, 9), bg=C_PANEL, fg=C_MUTED).pack(side='left')
        self.mode_var = tk.StringVar(value=MODE_OPTIONS[0])
        self.mode_box = ttk.Combobox(ctrl, textvariable=self.mode_var, values=MODE_OPTIONS,
                                     state='readonly', width=13, font=(self.ui_font, 9))
        self.mode_box.pack(side='left', padx=(4, 8))
        self.mode_box.bind('<<ComboboxSelected>>', self._on_mode_change)
        tk.Label(ctrl, text='难度', font=(self.ui_font, 9), bg=C_PANEL, fg=C_MUTED).pack(side='left')
        self.level_var = tk.StringVar(value=self.level)
        self.level_box = ttk.Combobox(ctrl, textvariable=self.level_var, values=LEVEL_OPTIONS,
                                      state='readonly', width=4, font=(self.ui_font, 9))
        self.level_box.pack(side='left', padx=(4, 8))
        self.level_box.bind('<<ComboboxSelected>>', self._on_level_change)
        tk.Label(ctrl, text='节奏', font=(self.ui_font, 9), bg=C_PANEL, fg=C_MUTED).pack(side='left')
        self.pace_var = tk.StringVar(value=self.pace)
        self.pace_box = ttk.Combobox(ctrl, textvariable=self.pace_var, values=PACE_OPTIONS,
                                     state='readonly', width=4, font=(self.ui_font, 9))
        self.pace_box.pack(side='left', padx=(4, 8))
        self.pace_box.bind('<<ComboboxSelected>>', self._on_pace_change)

        # 控制栏（第二行：新局 / 悔棋 / 音效 / AI设置）
        actions = tk.Frame(right, bg=C_PANEL)
        actions.grid(row=2, column=0, sticky='ew', padx=10, pady=(2, 2))
        ttk.Button(actions, text='首页', command=self._show_home, width=4).pack(side='left', padx=1)
        ttk.Button(actions, text='新局', command=self._on_new_click, width=5).pack(side='left', padx=1)
        ttk.Button(actions, text='悔棋', command=lambda: self._do_undo(True), width=5).pack(side='left', padx=1)
        ttk.Button(actions, text='摆棋', command=self._open_board_setup, width=5).pack(side='left', padx=1)
        self.sound_var = tk.BooleanVar(value=bool(self.sound.enabled))
        self.sound_chk = tk.Checkbutton(actions, text='音效', variable=self.sound_var,
                                        command=self._on_sound_toggle, font=(self.ui_font, 9),
                                        bg=C_PANEL, fg='#4D625A', activebackground=C_PANEL,
                                        activeforeground='#2F5A4C', selectcolor='#F2FAF6',
                                        highlightthickness=0, bd=0, padx=2, cursor='hand2')
        self.sound_chk.pack(side='left', padx=(5, 2))
        ttk.Button(actions, text='求和', command=self._on_draw_offer, width=4).pack(side='left', padx=1)
        ttk.Button(actions, text='认输', command=self._on_resign, width=4).pack(side='left', padx=1)

        self.eval_bar = EvalBar(right, self.ui_font, bg=C_PANEL)
        self.eval_bar.grid(row=3, column=0, sticky='w', padx=10, pady=(4, 2))
        self.eval_display = EvalDisplay(self.eval_bar, self.root)

        # 聊天区
        chat_wrap = tk.Frame(right, bg=C_PANEL)
        chat_wrap.grid(row=4, column=0, sticky='nsew', padx=10, pady=(6, 2))
        chat_wrap.rowconfigure(0, weight=1)
        chat_wrap.columnconfigure(0, weight=1)
        self.chat_text = tk.Text(chat_wrap, wrap='word', font=(self.ui_font, 10), bg=C_INPUT_BG,
                                 fg=C_TEXT, relief='flat', padx=10, pady=8, spacing1=1, spacing3=3,
                                 width=20, highlightthickness=1, highlightbackground=C_BORDER,
                                 state='disabled', cursor='arrow')
        self.chat_text.grid(row=0, column=0, sticky='nsew')
        sb = ttk.Scrollbar(chat_wrap, orient='vertical', command=self.chat_text.yview)
        sb.grid(row=0, column=1, sticky='ns')
        self.chat_text.configure(yscrollcommand=sb.set)
        self.chat_text.tag_configure('you', foreground='#1F6B80', font=(self.ui_font, 10, 'bold'))
        self.chat_text.tag_configure('coach', foreground=C_TEXT, font=(self.ui_font, 10))
        self.chat_text.tag_configure('sys', foreground=C_MUTED, font=(self.ui_font, 9))
        self.chat_text.tag_configure('warn', foreground='#B23A32', font=(self.ui_font, 10, 'bold'))

        # 快捷按钮
        quick = tk.Frame(right, bg=C_PANEL)
        quick.grid(row=5, column=0, sticky='ew', padx=10, pady=(4, 2))
        quick_buttons = [
            ('提示一步', lambda: self._send_text('提示')),
            ('分析局面', lambda: self._send_text('分析局面')),
            ('对方威胁', lambda: self._send_text('对方有什么威胁')),
            ('复制局面', self._copy_position),
            ('学棋谱', self._open_lessons),
        ]
        for text, cmd in quick_buttons:
            ttk.Button(quick, text=text, command=cmd, width=8).pack(side='left', padx=1)

        # 输入区
        inp = tk.Frame(right, bg=C_PANEL)
        inp.grid(row=6, column=0, sticky='ew', padx=10, pady=(4, 10))
        inp.columnconfigure(0, weight=1)
        self.entry = tk.Entry(inp, font=(self.ui_font, 11), relief='flat', bg='#FFFFFF',
                              highlightthickness=1, highlightbackground=C_BORDER,
                              highlightcolor=C_ACCENT)
        self.entry.grid(row=0, column=0, sticky='ew', ipady=6, padx=(0, 6))
        self.entry.bind('<Return>', lambda e: self._on_send())
        self.send_btn = ttk.Button(inp, text='发送', command=self._on_send, width=6)
        self.send_btn.grid(row=0, column=1)
        tip = tk.Label(inp, text='直接点棋子走棋，或输入“炮二平五”“提示”“局势”',
                       font=(self.ui_font, 8), bg=C_PANEL, fg=C_MUTED, anchor='w')
        tip.grid(row=1, column=0, columnspan=2, sticky='w', pady=(4, 0))

        self._build_home()

    # ==================================================================
    # 首页（入口选择：学棋谱 / 人机对战）
    # ==================================================================
    def _build_home(self):
        self.home_view = tk.Frame(self.root, bg=C_BG_DARK)
        bg = tk.Canvas(self.home_view, bg=C_BG_DARK, highlightthickness=0, bd=0)
        bg.pack(fill='both', expand=True)
        self._home_bg = bg
        bg.bind('<Configure>', self._draw_home_decor)
        wrap = tk.Frame(self.home_view, bg=C_BG_DARK)
        wrap.place(relx=0.5, rely=0.46, anchor='center')
        emblem = tk.Canvas(wrap, width=92, height=92, bg=C_BG_DARK, highlightthickness=0, bd=0)
        emblem.pack(pady=(0, 6))
        self._draw_home_emblem(emblem)
        tk.Label(wrap, text='中国象棋', font=(self.piece_font, 34, 'bold'),
                 bg=C_BG_DARK, fg='#263F37').pack()
        entries = tk.Frame(wrap, bg=C_BG_DARK)
        entries.pack(pady=(28, 0))
        ttk.Button(entries, text='学棋谱', command=self._open_lessons,
                   style='Home.TButton', width=14).pack(side='left')
        ttk.Button(entries, text='人机对战', command=self._enter_play_from_home,
                   style='Home.TButton', width=14).pack(side='left', padx=(24, 0))
        sep = tk.Canvas(wrap, width=200, height=16, bg=C_BG_DARK, highlightthickness=0, bd=0)
        sep.pack(pady=(26, 0))
        sep.create_line(16, 8, 82, 8, fill='#C4DDD4')
        sep.create_line(118, 8, 184, 8, fill='#C4DDD4')
        sep.create_oval(84, 6, 88, 10, fill='#9AC2B3', outline='')
        sep.create_oval(112, 6, 116, 10, fill='#9AC2B3', outline='')
        sep.create_oval(94, 4, 106, 16, fill='#D9A28D', outline='')
        ttk.Button(self.home_view, text='AI设置', command=self._open_settings, width=8).place(
            relx=0.98, rely=0.97, anchor='se')

    @staticmethod
    def _draw_home_emblem(cv):
        """首页徽记：淡青圆章里的一角象棋棋盘与两枚棋子。"""
        cv.create_oval(4, 4, 88, 88, fill='#E2F0EA', outline='#BDD9CF', width=2)
        cv.create_oval(12, 12, 80, 80, outline='#CFE4DC', width=1)
        x0, y0, step = 29, 29, 9
        for i in range(5):
            cv.create_line(x0, y0 + i * step, x0 + 4 * step, y0 + i * step, fill='#7FAFA0', width=1)
            cv.create_line(x0 + i * step, y0, x0 + i * step, y0 + 4 * step, fill='#7FAFA0', width=1)
        cv.create_line(x0 + step, y0 + step, x0 + 3 * step, y0 + 3 * step, fill='#9AC2B3', width=1)
        cv.create_line(x0 + 3 * step, y0 + step, x0 + step, y0 + 3 * step, fill='#9AC2B3', width=1)
        cv.create_oval(41, 29, 51, 39, fill='#33403D', outline='#FFFFFF', width=1)
        cv.create_oval(42, 43, 54, 55, fill='#B23A32', outline='#FFFFFF', width=1)

    def _draw_home_decor(self, event):
        cv = self._home_bg
        w, h = event.width, event.height
        if w < 200 or h < 200:
            return
        cv.delete('all')
        cv.create_oval(w - 180, -120, w + 180, 240, outline='#DCEBE5', width=2)
        cv.create_oval(w - 116, -56, w + 116, 176, outline='#E4F0EC', width=2)
        cv.create_oval(-160, h - 240, 200, h + 120, outline='#DCEBE5', width=2)
        cv.create_oval(-96, h - 176, 136, h + 56, outline='#E4F0EC', width=2)
        for ox, oy in ((66, 64), (w - 154, h - 154)):
            for i in range(5):
                cv.create_line(ox, oy + i * 18, ox + 72, oy + i * 18, fill='#D8E9E2', width=1)
                cv.create_line(ox + i * 18, oy, ox + i * 18, oy + 72, fill='#D8E9E2', width=1)
            cv.create_line(ox + 18, oy + 18, ox + 54, oy + 54, fill='#D8E9E2', width=1)
            cv.create_line(ox + 54, oy + 18, ox + 18, oy + 54, fill='#D8E9E2', width=1)
            cv.create_oval(ox + 30, oy + 30, ox + 42, oy + 42, outline='#C9DFD7', width=1)
        cv.create_oval(w - 230, 104, w - 222, 112, fill='#C9DFD7', outline='')
        cv.create_oval(120, h - 118, 128, h - 110, fill='#DDB8A3', outline='')

    def _show_view(self, name):
        """切换主窗口视图：home（首页）/ game（对弈）/ lesson（棋谱学堂）。"""
        if self.lesson_view is not None:
            self.lesson_view.on_hide()
        self.home_view.pack_forget()
        self.game_view.pack_forget()
        if self.lesson_view is not None:
            self.lesson_view.pack_forget()
        if name == 'game':
            self.game_view.pack(fill='both', expand=True, padx=10, pady=10)
            self.root.title('中国象棋 · AI 陪练')
            self._redraw()
            self._update_status()
        elif name == 'lesson' and self.lesson_view is not None:
            self.lesson_view.pack(fill='both', expand=True)
            self.root.title('棋谱学堂 · 中国象棋 AI 陪练')
            self.lesson_view.on_show()
        else:
            name = 'home'
            self.home_view.pack(fill='both', expand=True)
            self.root.title('中国象棋 · AI 陪练')
        self.current_view = name

    def _show_home(self):
        self._show_view('home')

    def _enter_play_from_home(self):
        """首页点“人机对战”：进入对弈界面（进行中的对局继续；已结束则开新局）。"""
        self._show_view('game')
        if self.game.result() is not None:
            self._new_game(silent=False)
        self._update_status()
        if self._is_ai_turn() and not self.ai_thinking:
            self._start_ai()

    # ==================================================================
    # 聊天与状态
    # ==================================================================
    def chat(self, who, text, raw=False):
        if not text:
            return
        prefix = '' if raw else {'you': '你：', 'coach': '教练：', 'sys': '', 'warn': '⚠ '}.get(who, '')
        self.chat_text.configure(state='normal')
        self.chat_text.insert('end', prefix + text + '\n\n', who)
        self.chat_text.configure(state='disabled')
        self.chat_text.see('end')

    def _welcome(self):
        self.chat('coach',
                  '你好！我是你的中国象棋陪练。\n'
                  '直接点棋盘走子，或输入着法让我分析；不知道走什么就问“该我走什么”。\n'
                  '也可以问“局势怎么样”“对方有什么威胁”，或点“学棋谱”进入课程。')

    def _set_input_enabled(self, enabled):
        state = 'normal' if enabled else 'disabled'
        self.entry.configure(state=state)
        self.send_btn.configure(state=state)
        if enabled:
            self.entry.focus_set()

    def _update_status(self, extra=None):
        game = self.game
        res = game.result()
        if res:
            self.turn_label.configure(text=f'● 对局结束：{res["text"]}', fg=C_HEADER_TEXT)
        elif self.ai_thinking:
            self.turn_label.configure(text=f'● {side_name(game.turn)}（电脑）思考中…', fg='#FFE29A')
        elif self.effect is not None:
            eff = self.effect
            if eff['source'] == 'ai':
                who = '电脑'
            elif self.mode_key == 'pvp':
                who = side_name(eff['side'])
            else:
                who = '你'
            self.turn_label.configure(text=f'● {who}落子中…', fg=C_HEADER_TEXT)
        else:
            side = game.turn
            if self.mode_key == 'pvp':
                who = '（红方）' if side == RED else '（黑方）'
            elif side in self.human_sides:
                who = '（轮到你）'
            else:
                who = '（电脑）'
            color = '#FFD6CF' if side == RED else C_HEADER_MUTED
            text = f'● {side_name(side)}走棋{who}'
            if extra:
                text += f'  ·  {extra}'
            elif self.coach_busy:
                text += '  ·  思考中…'
            self.turn_label.configure(text=text, fg=color)
        self.engine_label.configure(
            text=f'引擎：{ai_engine.engine_name()} · AI问答：{"已开启" if self.llm_client else "本地教练"}')
        if hasattr(self, 'eval_display'):
            self.eval_display.update(self.game.board, self.game.turn, self.game.result())

    # ==================================================================
    # 棋盘绘制
    # ==================================================================
    def _on_canvas_configure(self, event):
        if event.width <= 1 or event.height <= 1:
            return
        self.layout = BoardLayout(event.width, event.height)
        if hasattr(self, 'game') and self.current_view == 'game':
            self._redraw()

    def _board_flipped(self):
        return self.mode_key == 'black_ai'

    def _pt(self, r, c):
        return self.layout.point(r, c, self._board_flipped())

    def _pixel_to_square(self, x, y):
        return self.layout.square_at(x, y, self._board_flipped(), tolerance=0.55)

    def _draw_board(self, cv):
        L = self.layout
        x0, y0, cell, s = L.x0, L.y0, L.cell, L.scale
        x1, y1 = x0 + 8 * cell, y0 + 9 * cell
        lw1 = max(1, int(round(s)))
        lw2 = max(2, int(round(2 * s)))
        border1, border2 = cell * 0.42, cell * 0.27
        cv.create_rectangle(x0 - border1, y0 - border1, x1 + border1, y1 + border1,
                            outline=C_BOARD_BORDER, width=max(2, int(round(3 * s))))
        cv.create_rectangle(x0 - border2, y0 - border2, x1 + border2, y1 + border2,
                            outline=C_BOARD_BORDER, width=lw1)
        for r in range(10):
            cv.create_line(x0, y0 + r * cell, x1, y0 + r * cell, fill=C_LINE,
                           width=lw2 if r in (0, 9) else lw1)
        for c in range(9):
            if c in (0, 8):
                cv.create_line(x0 + c * cell, y0, x0 + c * cell, y1, fill=C_LINE, width=lw2)
            else:
                cv.create_line(x0 + c * cell, y0, x0 + c * cell, y0 + 4 * cell, fill=C_LINE, width=lw1)
                cv.create_line(x0 + c * cell, y0 + 5 * cell, x0 + c * cell, y1, fill=C_LINE, width=lw1)
        for (ra, ca, rb, cb) in ((0, 3, 2, 5), (0, 5, 2, 3), (7, 3, 9, 5), (7, 5, 9, 3)):
            cv.create_line(x0 + ca * cell, y0 + ra * cell, x0 + cb * cell, y0 + rb * cell,
                           fill=C_LINE, width=lw1)
        river_font = max(10, int(round(cell * 0.40)))
        cv.create_text(x0 + 2 * cell, y0 + 4.5 * cell, text='楚  河', fill='#9A7A4F',
                       font=(self.piece_font, river_font, 'bold'))
        cv.create_text(x0 + 6 * cell, y0 + 4.5 * cell, text='汉  界', fill='#9A7A4F',
                       font=(self.piece_font, river_font, 'bold'))
        # 兵、炮位小标记
        marks = [(2, 1), (2, 7), (7, 1), (7, 7), (3, 0), (3, 2), (3, 4), (3, 6), (3, 8),
                 (6, 0), (6, 2), (6, 4), (6, 6), (6, 8)]
        d, ln = cell * 0.103, cell * 0.12
        for (r, c) in marks:
            x, y = x0 + c * cell, y0 + r * cell
            for sx in (-1, 1):
                for sy in (-1, 1):
                    if (c == 0 and sx < 0) or (c == 8 and sx > 0):
                        continue
                    cv.create_line(x + sx * d, y + sy * d, x + sx * (d + ln), y + sy * d,
                                   fill=C_LINE, width=lw1)
                    cv.create_line(x + sx * d, y + sy * d, x + sx * d, y + sy * (d + ln),
                                   fill=C_LINE, width=lw1)

    def _redraw(self):
        cv = self.canvas
        cv.delete('all')
        self._draw_board(cv)
        game = self.game
        now = time.perf_counter()
        L = self.layout
        R = L.piece_radius
        s = L.scale

        # 动画相位：slide = 棋子飞行中（未落定）；settle = 已落定、播放收尾光环；None = 无动画
        eff = self.effect
        phase = None
        p_slide = 0.0
        if eff is not None:
            t_ms = (now - eff['t0']) * 1000.0
            if t_ms < eff['slide_ms']:
                phase = 'slide'
                p_slide = max(0.0, min(1.0, t_ms / float(eff['slide_ms'])))
            else:
                phase = 'settle'
        landed = phase != 'slide'

        # 上一步起止位置（落定后显示）
        if game.last_move and landed:
            fr, fc, tr, tc = game.last_move
            pad = R + 4 * s
            dash = (max(2, int(round(4 * s))), max(2, int(round(3 * s))))
            for (r, c) in ((fr, fc), (tr, tc)):
                x, y = self._pt(r, c)
                cv.create_rectangle(x - pad, y - pad, x + pad, y + pad,
                                    outline='#A9824F', width=max(2, int(round(2 * s))), dash=dash)

        # 选中棋子和可走点
        if self.selected:
            x, y = self._pt(*self.selected)
            pad = R + 4 * s
            cv.create_oval(x - pad, y - pad, x + pad, y + pad,
                           outline=C_SELECT, width=max(2, int(round(4 * s))))
            dot = max(3.0, 7 * s)
            for (tr, tc) in self.legal_targets:
                x, y = self._pt(tr, tc)
                if game.board[tr * 9 + tc] == '.':
                    cv.create_oval(x - dot, y - dot, x + dot, y + dot, fill=C_TARGET, outline='')
                else:
                    pad = R + 3 * s
                    cv.create_oval(x - pad, y - pad, x + pad, y + pad,
                                   outline=C_CAPTURE, width=max(2, int(round(4 * s))))

        # 棋子（飞行途中先不画终点上的那枚，交给动画来画）
        fly_to = None
        if phase == 'slide':
            fly_to = eff['mv'][2] * 9 + eff['mv'][3]
        for idx, p in enumerate(game.board):
            if p == '.' or idx == fly_to:
                continue
            r, c = divmod(idx, 9)
            x, y = self._pt(r, c)
            self._draw_piece(cv, x, y, p, R)

        # 被将军的将/帅（落定后再显示提醒）
        over = game.result()
        if not over and landed and game.in_check(game.turn):
            kchar = 'K' if game.turn == RED else 'k'
            if kchar in game.board:
                idx = game.board.index(kchar)
                r, c = divmod(idx, 9)
                x, y = self._pt(r, c)
                pad = R + 5 * s
                cv.create_oval(x - pad, y - pad, x + pad, y + pad,
                               outline='#E53935', width=max(2, int(round(4 * s))),
                               dash=(max(2, int(round(5 * s))), max(2, int(round(3 * s)))))

        # 落子 / 吃子动画特效
        if eff is not None:
            self._draw_effect(cv, eff, now, phase, p_slide)

        # 建议 / 提议 箭头（不在动画中）
        if self.hint and not over and eff is None:
            mv, kind = self.hint
            if mv in game.legal_moves():
                fr, fc, tr, tc = mv
                x1, y1 = self._pt(fr, fc)
                x2, y2 = self._pt(tr, tc)
                col = C_HINT if kind == 'hint' else C_PROPOSAL
                dx, dy = x2 - x1, y2 - y1
                dist = math.hypot(dx, dy) or 1.0
                ux, uy = dx / dist, dy / dist
                sx, sy = x1 + ux * (R - 3 * s), y1 + uy * (R - 3 * s)
                ex, ey = x2 - ux * (R + 2 * s), y2 - uy * (R + 2 * s)
                dash = () if kind == 'hint' else (max(2, int(round(9 * s))), max(2, int(round(6 * s))))
                arrowshape = (max(8, int(round(16 * s))), max(10, int(round(20 * s))),
                              max(4, int(round(9 * s))))
                cv.create_line(sx, sy, ex, ey, fill=col, width=max(2, int(round(4 * s))),
                               arrow=tk.LAST, arrowshape=arrowshape, dash=dash, capstyle=tk.ROUND)
                pad = R + 4 * s
                cv.create_oval(x2 - pad, y2 - pad, x2 + pad, y2 + pad,
                               outline=col, width=max(2, int(round(3 * s))), dash=dash)

        # 无效点击的红色提示圈
        if self.flash is not None:
            self._draw_flash(cv, now)

        # 胜负横幅（动画结束后）
        if self.banner and eff is None:
            self._draw_banner(cv)

    def _draw_piece(self, cv, x, y, p, rad):
        """在 (x, y) 画一枚棋子；正常尺寸使用素材，缩小特效沿用矢量绘制。"""
        L = self.layout
        R = L.piece_radius
        s = L.scale
        color = C_RED if p.isupper() else C_BLACK
        if abs(rad - R) < 1e-6:
            cv.create_image(x, y, image=self.piece_images.get(p, L.piece_diameter))
            return
        sh = rad / float(R) if R else 1.0
        shadow = 2 * s * sh
        cv.create_oval(x - rad + shadow, y - rad + shadow * 1.5,
                       x + rad + shadow, y + rad + shadow * 1.5,
                       fill='#B8935A', outline='')
        cv.create_oval(x - rad, y - rad, x + rad, y + rad,
                       fill=C_PIECE_FACE, outline='#7A5A36', width=max(1, int(round(2 * s))))
        inset = 4 * s * sh
        cv.create_oval(x - rad + inset, y - rad + inset, x + rad - inset, y + rad - inset,
                       outline=color, width=max(1, int(round(s))))
        fs = max(8, int(round(L.cell * 0.36 * sh)))
        cv.create_text(x, y, text=DISPLAY[p], fill=color, font=(self.piece_font, fs, 'bold'))

    def _draw_effect(self, cv, eff, now, phase, p):
        """落子/吃子动画：滑行、残影、被吃棋子红闪缩小、冲击波、落定光环。"""
        L = self.layout
        R = L.piece_radius
        s = L.scale
        fr, fc, tr, tc = eff['mv']
        x1, y1 = self._pt(fr, fc)
        x2, y2 = self._pt(tr, tc)
        piece = eff['piece']
        captured = eff['captured']

        def ease_out(t):
            t = max(0.0, min(1.0, t))
            return 1.0 - (1.0 - t) ** 3

        if phase == 'slide':
            e = ease_out(p)
            mx, my = x1 + (x2 - x1) * e, y1 + (y2 - y1) * e

            # 残影：沿路径拖出两个逐渐淡入棋盘底色的圆
            for k, lag in ((1, 0.10), (2, 0.20)):
                pe = ease_out(max(0.0, p - lag))
                tx, ty = x1 + (x2 - x1) * pe, y1 + (y2 - y1) * pe
                col = _blend(C_PIECE_FACE, C_BOARD, 0.45 + 0.22 * k)
                rr = R - 4 * s - 2 * k * s
                cv.create_oval(tx - rr, ty - rr, tx + rr, ty + rr, fill=col, outline='')

            # 被吃的棋子：先红闪，再缩小消失；同时向外扩散一圈冲击波
            if captured != '.':
                flash = max(0.0, 1.0 - p / 0.45) if p < 0.45 else 0.0
                shrink = 0.0 if p < 0.22 else ease_out((p - 0.22) / 0.78)
                rad = R * max(0.0, 1.0 - shrink * 0.96)
                face = _blend(C_PIECE_FACE, '#F2645A', flash)
                if rad > 3 * s:
                    shadow = 2 * s
                    cv.create_oval(x2 - rad + shadow, y2 - rad + shadow * 1.5,
                                   x2 + rad + shadow, y2 + rad + shadow * 1.5,
                                   fill='#B8935A', outline='')
                    cv.create_oval(x2 - rad, y2 - rad, x2 + rad, y2 + rad,
                                   fill=face, outline='#7A3A2A', width=max(1, int(round(2 * s))))
                    fs = max(8, int(round(L.cell * 0.36 * rad / R)))
                    cv.create_text(x2, y2, text=DISPLAY[captured],
                                   fill=C_RED if captured.isupper() else C_BLACK,
                                   font=(self.piece_font, fs, 'bold'))
                ring_r = R + 4 * s + p * 26 * s
                ring_col = _blend('#E53935', C_BOARD, 0.12 + 0.80 * p)
                cv.create_oval(x2 - ring_r, y2 - ring_r, x2 + ring_r, y2 + ring_r,
                               outline=ring_col, width=max(1.0, (4.2 - 2.8 * p) * s))

            # 飞行中的棋子沿用同一素材，避免动画前后样式跳变
            self._draw_piece(cv, mx, my, piece, R)
        else:
            # 落定收尾：从落点向外扩散一圈光环，逐渐融入棋盘底色
            t_ms = (now - eff['t0']) * 1000.0
            sp = max(0.0, min(1.0, (t_ms - eff['slide_ms']) / max(1.0, float(eff['settle_ms']))))
            if captured != '.':
                base_col = C_CAPTURE
                ring_r = R + 3 * s + ease_out(sp) * 24 * s
                width0 = 4.2 * s
            else:
                base_col = '#D98A1F'
                ring_r = R + 3 * s + ease_out(sp) * 13 * s
                width0 = 3.2 * s
            cv.create_oval(x2 - ring_r, y2 - ring_r, x2 + ring_r, y2 + ring_r,
                           outline=_blend(base_col, C_BOARD, 0.15 + 0.8 * sp),
                           width=max(1.0, width0 * (1.0 - sp) + 0.6 * s))

    def _draw_flash(self, cv, now):
        """无效点击：在被点的格子上闪一圈收缩的红圈。"""
        fl = self.flash
        ms = max(1.0, float(fl.get('ms', 340)))
        t = max(0.0, min(1.0, (now - fl['t0']) * 1000.0 / ms))
        L = self.layout
        s = L.scale
        r, c = fl['square']
        x, y = self._pt(r, c)
        rad = L.piece_radius + (8 - 6 * t) * s
        col = _blend('#E53935', C_BOARD, 0.10 + 0.80 * t)
        cv.create_oval(x - rad, y - rad, x + rad, y + rad,
                       outline=col, width=max(2, int(round(3 * s))))

    def _draw_banner(self, cv):
        """对局结束横幅。"""
        b = self.banner
        L = self.layout
        s = L.scale
        cx = L.x0 + 4 * L.cell
        cy = L.y0 + 4.5 * L.cell
        w, h = 392 * s, 112 * s
        inset = 6 * s
        cv.create_rectangle(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2,
                            fill=C_HEADER, outline='#CFE7DF', width=max(2, int(round(3 * s))))
        cv.create_rectangle(cx - w / 2 + inset, cy - h / 2 + inset,
                            cx + w / 2 - inset, cy + h / 2 - inset,
                            outline='#6FA595', width=max(1, int(round(s))))
        cv.create_text(cx, cy - 16 * s, text=b['title'], fill='#FFFFFF',
                       font=(self.ui_font, max(10, int(round(22 * s))), 'bold'))
        if b.get('sub'):
            cv.create_text(cx, cy + 28 * s, text=b['sub'], fill='#D7EBE4',
                           font=(self.ui_font, max(8, int(round(11 * s)))))

    # ==================================================================
    # 动画 / 反馈 / 电脑落子节奏
    # ==================================================================
    def _schedule_frame(self):
        if self._anim_timer is None:
            self._anim_timer = self.root.after(16, self._anim_tick)

    def _cancel_anim_timer(self):
        if self._anim_timer is not None:
            try:
                self.root.after_cancel(self._anim_timer)
            except Exception:
                pass
            self._anim_timer = None

    def _cancel_pending_timer(self):
        if self._pending_timer is not None:
            try:
                self.root.after_cancel(self._pending_timer)
            except Exception:
                pass
            self._pending_timer = None

    def _cancel_animations(self):
        """取消正在播放的动画、待播放的电脑着法（悔棋 / 新局 / 换模式时用）。"""
        self._cancel_anim_timer()
        self._cancel_pending_timer()
        self.effect = None
        self.flash = None
        self.pending_ai = None
        self.pending_result = None

    def _anim_tick(self):
        """动画帧循环：约 60fps，驱动滑行、吃子特效、提示圈，并在结束时收尾。"""
        self._anim_timer = None
        now = time.perf_counter()
        finished = None
        eff = self.effect
        if eff is not None and (now - eff['t0']) * 1000.0 >= eff['total_ms']:
            self.effect = None
            finished = eff
        fl = self.flash
        if fl is not None and (now - fl['t0']) * 1000.0 >= fl.get('ms', 340):
            self.flash = None
        if finished is not None:
            self._redraw()
            self._on_effect_done(finished)
        elif eff is not None or fl is not None:
            self._redraw()
        if self.effect is not None or self.flash is not None:
            self._schedule_frame()

    def _on_effect_done(self, eff):
        """一次落子动画播完后：宣布胜负 / 提醒将军 / 开始电脑思考 / 播放等待中的电脑着法。"""
        game = self.game
        if self.pending_result is not None:
            res = self.pending_result
            self.pending_result = None
            self._announce_result(res)
        elif not game.result():
            if game.in_check(game.turn):
                self.sound.play('check')
                self.chat('warn', f'将军！{side_name(game.turn)}必须应将。')
            if self._is_ai_turn() and not self.ai_thinking:
                self._start_ai()  # 人类这步播完，电脑才开始想（动画期间不抢 CPU）
        self._check_repetition_warning()
        self._maybe_play_pending_ai()
        self._update_status()

    def _maybe_play_pending_ai(self):
        """电脑着法已算好：等“最短思考时间”到点、且当前动画播完后，再播放它的落子。"""
        p = self.pending_ai
        if p is None:
            return
        if p['ver'] != self.version or not self._is_ai_turn():
            self.pending_ai = None
            self._cancel_pending_timer()
            return
        if self.effect is not None:
            return  # 当前动画还没播完，_on_effect_done 会再次调用这里
        if self.coach_busy and not self.llm_waiting:
            return  # 本地教练在算，等它出结果（_handle_msg 里会再调用这里），避免两个计算线程打架
        wait_ms = (p['ready_at'] - time.perf_counter()) * 1000.0
        if wait_ms > 0:
            self._cancel_pending_timer()
            self._pending_timer = self.root.after(max(1, int(wait_ms) + 5), self._on_pending_timer)
            return
        self.pending_ai = None
        self._cancel_pending_timer()
        self.ai_thinking = False
        self._do_move(p['mv'], source='ai')

    def _on_pending_timer(self):
        self._pending_timer = None
        self._maybe_play_pending_ai()

    def _flash_square(self, r, c, ms=340):
        self.flash = {'square': (r, c), 't0': time.perf_counter(), 'ms': ms}
        self._schedule_frame()

    # ==================================================================
    # 鼠标交互
    # ==================================================================
    def _can_human_move(self):
        return ((not self.game.result()) and (self.game.turn in self.human_sides)
                and not self.ai_thinking and self.effect is None)

    def _on_motion(self, event):
        sq = self._pixel_to_square(event.x, event.y)
        cursor = 'arrow'
        if sq is not None and self._can_human_move():
            r, c = sq
            if (r, c) in self.legal_targets:
                cursor = 'hand2'
            else:
                p = self.game.board[r * 9 + c]
                if p != '.' and ((p.isupper() and self.game.turn == RED) or
                                 (p.islower() and self.game.turn == BLACK)):
                    cursor = 'hand2'
        self.canvas.configure(cursor=cursor)

    def _clear_selection(self):
        self.selected = None
        self.legal_targets = {}

    def _on_click(self, event):
        if self.coach_busy and not self.llm_waiting:
            return  # 本地教练正在计算（棋局快照已固定），此时不接受棋盘操作
        sq = self._pixel_to_square(event.x, event.y)
        if self.effect is not None:
            return  # 落子动画播放中，忽略点击
        if sq is None:
            if self.selected is not None:
                self._clear_selection()
                self._redraw()
            return
        if self.game.result():
            self.chat('sys', '棋局已经结束啦，点“新局”再来一盘，或者回复“悔棋”复盘。')
            return
        if not self._can_human_move():
            if self.ai_thinking:
                self.chat('sys', '电脑正在想棋，稍等一下…')
            elif self.mode_key != 'pvp':
                self.chat('sys', f'现在是{side_name(self.game.turn)}走棋。')
            return
        r, c = sq
        if self.selected is not None and (r, c) in self.legal_targets:
            mv = self.legal_targets[(r, c)]
            self._clear_selection()
            self._do_move(mv, source='human')
            return
        p = self.game.board[r * 9 + c]
        side = self.game.turn
        own = p != '.' and ((p.isupper() and side == RED) or (p.islower() and side == BLACK))
        if own:
            self.selected = (r, c)
            self.legal_targets = {}
            for mv in self.game.legal_moves():
                if mv[0] == r and mv[1] == c:
                    self.legal_targets[(mv[2], mv[3])] = mv
            self._redraw()
            return
        # 无效点击：已有选中棋子时点了走不到的位置，或者点了对方棋子 → 红圈提示
        had_selection = self.selected is not None
        self._clear_selection()
        if had_selection or p != '.':
            self._flash_square(r, c)
            if had_selection:
                self.sound.play('invalid')
        self._redraw()

    # ==================================================================
    # 走棋 / 悔棋 / 新局
    # ==================================================================
    def _is_ai_turn(self):
        return (self.mode_key != 'pvp' and self.game.turn not in self.human_sides
                and not self.game.result())

    def _do_move(self, mv, source='human'):
        game = self.game
        if game.result():
            return
        if mv not in game.legal_moves():
            return
        self._cancel_animations()  # 清掉可能残留的提示圈/等待中的旧任务
        side = game.turn
        fr, fc, tr, tc = mv
        piece = game.board[fr * 9 + fc]
        captured = game.board[tr * 9 + tc]
        nota = move_to_notation(game.board, mv, side)
        game.make_move(mv)
        self.version += 1
        self._clear_selection()
        self.hint = None
        self.banner = None
        self.coach.on_position_changed()

        # 安排落子/吃子动画（棋局逻辑已经更新，画面随后 ~0.3 秒内播完）
        slide_ms = self.pace_params['slide']
        settle_ms = self.pace_params['settle']
        self.effect = {
            'mv': mv, 'piece': piece, 'captured': captured, 'side': side, 'source': source,
            't0': time.perf_counter(), 'slide_ms': slide_ms, 'settle_ms': settle_ms,
            'total_ms': slide_ms + settle_ms,
        }
        # 立即的音效反馈：普通落子"嗒"，吃子"咔嚓"
        self.sound.play('capture' if captured != '.' else 'move')
        self._redraw()
        self._schedule_frame()

        # 聊天区同步记录（吃子时写清楚吃掉了什么）
        cap_note = f'（吃掉{DISPLAY[captured]}）' if captured != '.' else ''
        if source == 'human':
            if self.mode_key == 'pvp':
                self.chat('you', f'{side_name(side)}走：{nota}{cap_note}', raw=True)
            else:
                self.chat('you', f'你走：{nota}{cap_note}', raw=True)
        else:
            self.chat('coach', f'电脑走：{nota}{cap_note}', raw=True)

        result = game.result()
        if result:
            self.pending_result = result  # 等动画播完再宣布胜负
        # 电脑的搜索等这步动画播完再开始（见 _on_effect_done）：
        # 动画期间没有别的 CPU 线程抢 GIL，画面才顺滑；同时保证用户走完能先看清局面。
        self._update_status()

    def _announce_result(self, result):
        winner = result['winner']
        reason = result['reason']
        if winner is None:
            self.banner = {'title': '和棋', 'sub': reason}
            self.sound.play('draw')
            self.chat('warn', f'棋局结束：{result["text"]}。点“新局”可以再来一盘。')
        elif self.mode_key == 'pvp':
            self.banner = {'title': f'{side_name(winner)}胜！', 'sub': reason}
            self.sound.play('win')
            self.chat('warn', f'棋局结束：{result["text"]}。点“新局”可以再来一盘。')
        elif winner in self.human_sides:
            self.banner = {'title': '恭喜你赢了！', 'sub': f'{result["text"]}'}
            self.sound.play('win')
            self.chat('coach', f'🎉 棋局结束：{result["text"]}——恭喜你赢了！点“新局”再来一盘，或者回复“悔棋”复盘。')
        else:
            self.banner = {'title': '电脑获胜', 'sub': f'{result["text"]}'}
            self.sound.play('lose')
            self.chat('coach', f'棋局结束：{result["text"]}。这局电脑赢了，别灰心！可以点“新局”再来，或者回复“悔棋”看看哪里能改进。')
        self._redraw()

    def _start_ai(self):
        if not self._is_ai_turn() or self.ai_thinking:
            return
        game = self.game
        side = game.turn
        ver = self.version
        board = game.board[:]
        level = self.level
        max_depth, tl = LEVEL_PARAMS[level]
        snapshot = game.clone()
        self.ai_thinking = True
        self.ai_start_time = time.perf_counter()  # 用于“最短思考/展示时间”
        self.pending_ai = None
        self._cancel_pending_timer()
        self._update_status()

        def work():
            try:
                res = ai_engine.search(board, side, max_depth=max_depth, time_limit=tl)
                mv = res['move']
                scores = res.get('scores') or []
                # 只保留不会让自己立刻判负（如长将判负）或再循环就成己方长将的着法
                safe = [(m, sc) for m, sc in scores if self._ai_move_is_safe(snapshot, m, side)[0]]
                if safe:
                    if level == '入门':
                        best_sc = safe[0][1]
                        pool = [m for m, ss in safe[:3] if best_sc - ss <= 60]
                        mv = random.choice(pool) if pool else safe[0][0]
                    else:
                        mv = safe[0][0]
                self.q.put(('ai', ver, mv))
            except Exception as e:  # pragma: no cover
                self.q.put(('ai_error', ver, str(e)))

        threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def _ai_move_is_safe(snapshot, mv, side):
        '''电脑选着：避开走完自己立即判负、或再循环就形成己方长将的着法。'''
        try:
            g2 = snapshot.preview(mv)
        except Exception:
            return False, None
        r = g2.result()
        if r is not None:
            return (r.get('winner') != other(side)), r
        rs = g2.repetition_status()
        if rs['count'] >= 2 and rs['long_side'] == side:
            return False, None
        return True, None

    def _do_undo(self, announce=True):
        game = self.game
        if game.agreed_draw or game.resigned_by is not None:
            game.agreed_draw = False
            game.resigned_by = None
            self.version += 1
            self.ai_thinking = False
            self._cancel_animations()
            self.banner = None
            self._clear_selection()
            self.hint = None
            self.coach.on_position_changed()
            if announce:
                self.chat('sys', '已取消认输 / 和棋约定，继续对局。')
            self._redraw()
            if self._is_ai_turn():
                self._start_ai()
            self._update_status()
            return
        if not game.history:
            self.chat('sys', '现在还是开局，没有棋可以悔。')
            return
        game.undo()
        if self.mode_key != 'pvp':
            while game.history and game.turn not in self.human_sides:
                game.undo()
        self.version += 1
        self.ai_thinking = False
        self._cancel_animations()
        self.banner = None
        self._clear_selection()
        self.hint = None
        self.coach.on_position_changed()
        if announce:
            extra = '回到你走之前的局面。' if self.mode_key != 'pvp' else ''
            self.chat('sys', '已悔棋。' + extra)
        self._redraw()
        if self._is_ai_turn():
            self._start_ai()
        self._update_status()

    def _new_game(self, silent=False):
        self.game = Game()
        self.version += 1
        self.ai_thinking = False
        self._cancel_animations()
        self._warned_keys.clear()
        self.banner = None
        self._clear_selection()
        self.hint = None
        if hasattr(self, 'coach'):
            self.coach.on_position_changed()
        self._redraw()
        if not silent:
            if self.mode_key == 'red_ai':
                msg = '新的一局开始。你执红先走，直接点棋子走一步吧。'
            elif self.mode_key == 'black_ai':
                msg = '新的一局开始。你执黑，电脑（红方）先走。'
            else:
                msg = '新的一局开始。两边由你接手，红黑双方都由你走，红方先走。'
            self.chat('sys', msg)
        self._update_status()
        if self._is_ai_turn():
            self._start_ai()

    # ==================================================================
    # 聊天输入与后台任务
    # ==================================================================
    def _on_send(self):
        text = self.entry.get().strip()
        if not text:
            return
        self.entry.delete(0, tk.END)
        self._send_text(text)

    def _send_text(self, text):
        text = (text or '').strip()
        if not text:
            return
        if self.coach_busy:
            self.chat('sys', '我还在想上一条呢，稍等一下…')
            return
        self.chat('you', text)
        self.coach_busy = True
        self.llm_waiting = False
        self._set_input_enabled(False)
        self._update_status()
        ver = self.version
        snapshot = self.game.clone()

        def work():
            try:
                reply = self.coach.respond(text, snapshot)
            except Exception as e:  # pragma: no cover
                reply = Reply(f'哎呀，出了点小问题：{e}')
            self.q.put(('reply', ver, reply))

        threading.Thread(target=work, daemon=True).start()

    def _run_action(self, action):
        name = action[0]
        if name == 'play':
            mv = action[1]
            if self.effect is not None:
                self._cancel_animations()
                self._redraw()
            if self.game.result() or not self._can_human_move():
                self.chat('sys', '现在不能走这步（轮到电脑或棋局已结束）。')
                return
            self.hint = None
            self._do_move(mv, source='human')
        elif name == 'undo':
            self._do_undo(True)
        elif name == 'new':
            self._new_game(silent=False)
        elif name == 'offer_draw':
            self._on_draw_offer()
        elif name == 'resign':
            self._on_resign()

    def _poll_queue(self):
        try:
            while True:
                msg = self.q.get_nowait()
                self._handle_msg(msg)
        except queue.Empty:
            pass
        except Exception as e:  # pragma: no cover
            print('poll error:', e)
        try:
            self.root.after(50, self._poll_queue)
        except Exception:
            pass

    def _handle_msg(self, msg):
        kind = msg[0]
        if kind == 'reply':
            _, ver, reply = msg
            self.coach_busy = False
            self.llm_waiting = False
            self._set_input_enabled(True)
            if ver != self.version:
                if reply.text:
                    self.chat('coach', reply.text)
                self.chat('sys', '（提示：棋盘已经变化，上面这条分析是针对之前局面的，仅供参考。）')
                self.coach.on_position_changed()
                self._maybe_play_pending_ai()
                self._update_status()
                return
            self.hint = (reply.highlight, reply.kind or 'hint') if reply.highlight else None
            if reply.text:
                self.chat('coach', reply.text)
            if reply.action:
                self._run_action(reply.action)
            self._redraw()
            self._maybe_play_pending_ai()
            self._update_status()
        elif kind == 'ai':
            _, ver, mv = msg
            if ver != self.version:
                return  # 过期结果（已悔棋/新局/换模式），丢弃
            if not self._is_ai_turn() or mv is None:
                self.ai_thinking = False
                self._update_status()
                return
            # 不立刻落子：至少等够“最短思考时间”，并且等当前动画播完
            ready_at = self.ai_start_time + self.pace_params['ai_min'] / 1000.0
            self.pending_ai = {'ver': ver, 'mv': mv, 'ready_at': ready_at}
            self._maybe_play_pending_ai()
            self._update_status()
        elif kind == 'ai_error':
            _, ver, err = msg
            if ver != self.version:
                return
            self.ai_thinking = False
            self.chat('warn', f'电脑走棋出错：{err}。可以点“悔棋”或“新局”重试。')
            self._update_status()
        elif kind == 'status':
            if self.coach_busy:
                self.llm_waiting = bool(msg[1])
                self._update_status(extra=msg[1])
                if self.llm_waiting and self.pending_ai is not None:
                    self._maybe_play_pending_ai()  # 等 AI 接口期间不耽误电脑走棋

    # ==================================================================
    # 顶部按钮与设置
    # ==================================================================
    def _open_lessons(self):
        """进入“棋谱学堂”视图（52 课：4 开局 + 6 冷门 + 16 名局赏析 + 2 杀法 + 24 古谱残局）。"""
        if self.lesson_view is None:
            import lesson
            self.lesson_view = lesson.LessonView(self.root, piece_images=self.piece_images,
                                                 sound=self.sound, on_home=self._show_home,
                                                 llm_client=self.llm_client)
        self._show_view('lesson')

    def _on_new_click(self):
        self._new_game(silent=False)

    def _open_board_setup(self):
        if self.effect is not None or self.ai_thinking or (self.coach_busy and not self.llm_waiting):
            self.chat('sys', '等这步走完 / 电脑想完再摆棋吧。')
            return
        from board_setup import open_board_setup
        fen = open_board_setup(self.root, self.piece_images, self.ui_font, self.piece_font,
                               self.game.fen(), title='摆棋')
        if not fen:
            return
        self._apply_setup_fen(fen)

    def _apply_setup_fen(self, fen):
        self.game = Game(fen)
        self.version += 1
        self.ai_thinking = False
        self._cancel_animations()
        self._warned_keys.clear()
        self.banner = None
        self._clear_selection()
        self.hint = None
        self.coach.on_position_changed()
        self._redraw()
        self._update_status()
        self.chat('sys', f'已摆好局面，{side_name(self.game.turn)}先走。')
        res = self.game.result()
        if res is not None:
            self._announce_result(res)
        elif self._is_ai_turn():
            self._start_ai()

    def _check_repetition_warning(self):
        """同一局面第 2 次出现、再循环就成单方长将时，提醒将要被判负的一方变着。"""
        game = self.game
        if game.result():
            return
        rs = game.repetition_status()
        ws = rs.get('warning_side')
        if ws is None or rs.get('count') != 2:
            return
        if ws not in self.human_sides:
            return  # 电脑的长将风险由它自己选着时避开
        key = f'{game.position_key()}|{ws}|2'
        if key in self._warned_keys:
            return
        self._warned_keys.add(key)
        self.chat('warn', f'注意：{side_name(ws)}已经进入循环将军，继续不变着将被判“长将负”，请及时变着（换别的走法）。')

    def _finish_draw_agreement(self, note=''):
        game = self.game
        if game.result():
            return
        self._cancel_animations()
        self.ai_thinking = False
        self.version += 1
        self._clear_selection()
        self.hint = None
        self.game.agree_draw()
        self.coach.on_position_changed()
        res = self.game.result()
        if note:
            self.chat('sys', note)
        self._redraw()
        self._announce_result(res)
        self._update_status()

    def _on_draw_offer(self):
        """求和：双人对弈问对方是否同意；人机模式电脑按局势决定。"""
        game = self.game
        if game.result():
            self.chat('sys', '棋局已经结束了。')
            return
        if self.effect is not None or self.ai_thinking or (self.coach_busy and not self.llm_waiting):
            self.chat('sys', '等这步走完 / 电脑想完再提和吧。')
            return
        if self.mode_key == 'pvp':
            side = game.turn
            if messagebox.askyesno('求和', f'{side_name(side)}提议作和，对方同意吗？', parent=self.root):
                self._finish_draw_agreement(f'{side_name(side)}提议作和，对方同意，和棋。')
            else:
                self.chat('sys', '对方不同意作和，继续下吧。')
            return
        # 人机：电脑按静态评估——自己明显占优就拒绝，否则同意
        human_side = next(iter(self.human_sides))
        ai_side = other(human_side)
        sc = engine.evaluate(game.board)
        ai_sc = sc if ai_side == RED else -sc
        if ai_sc >= 120:
            self.chat('coach', '电脑觉得自己局面还可以，拒绝了求和，继续下吧。')
        else:
            self._finish_draw_agreement('电脑同意作和。')

    def _on_resign(self):
        """认输：双人对弈由当前走棋方认输；人机模式由你认输（认输后仍可点“悔棋”取消）。"""
        game = self.game
        if game.result():
            self.chat('sys', '棋局已经结束了。')
            return
        if self.mode_key == 'pvp':
            side = game.turn
            msg = f'轮到{side_name(side)}走棋，确定{side_name(side)}认输吗？'
        else:
            side = next(iter(self.human_sides))
            msg = '确定认输吗？'
        if not messagebox.askyesno('认输', msg + '\n（认输后还可以点“悔棋”取消）', parent=self.root):
            return
        self._cancel_animations()
        self.ai_thinking = False
        self.version += 1
        self._clear_selection()
        self.hint = None
        self.game.resign(side)
        self.coach.on_position_changed()
        self._redraw()
        self._announce_result(self.game.result())
        self._update_status()

    def _on_mode_change(self, event=None):
        opt = self.mode_var.get()
        if opt not in MODE_KEYS:
            return
        self.mode_key, hs = MODE_KEYS[opt]
        self.human_sides = set(hs)
        self.coach.human_sides = set(hs)
        self._new_game(silent=False)

    def _on_level_change(self, event=None):
        self.level = self.level_var.get()
        self.chat('sys', f'电脑难度已设为“{self.level}”。')

    def _on_pace_change(self, event=None):
        opt = self.pace_var.get()
        if opt not in PACE_PARAMS:
            return
        self.pace = opt
        self.pace_params = dict(PACE_PARAMS[opt])
        self.chat('sys', f'节奏已设为“{opt}”：动画时长和电脑最短思考时间一起调整（只影响观感，不影响棋力）。')

    def _on_sound_toggle(self):
        want = bool(self.sound_var.get())
        if want and not sound_mod.AVAILABLE:
            self.sound.enabled = False
            self.sound_var.set(False)
            self.chat('sys', '当前系统不支持播放提示音，音效保持关闭。')
            return
        self.sound.enabled = want
        if want:
            self.sound.play('move')

    def _copy_position(self):
        try:
            text = llm_mod.build_share_text(self.game)
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.root.update_idletasks()
            self.chat('sys', '已把当前局面（棋盘图 + FEN + 最近着法）复制到剪贴板，直接粘贴到和 AI 的对话里就能提问。')
        except Exception as e:
            self.chat('warn', f'复制失败：{e}')

    def _open_settings(self):
        win = tk.Toplevel(self.root)
        win.title('AI 问答设置')
        win.configure(bg=C_PANEL)
        win.resizable(False, False)
        win.transient(self.root)
        cfg = llm_mod.load_config(CONFIG_PATH)

        tk.Label(win, text='接入任意 OpenAI 兼容接口后，本地教练听不懂的问题会自动问 AI。\n不填 API Key 则只用本地教练（着法分析、提示、局势、威胁、应将都能用，且不联网）。',
                 bg=C_PANEL, fg=C_MUTED, font=(self.ui_font, 9), justify='left').grid(
            row=0, column=0, columnspan=2, sticky='w', padx=14, pady=(12, 4))

        rows = [
            ('base_url', '接口地址', '例如 https://api.deepseek.com/v1 或 https://api.openai.com/v1'),
            ('model', '模型名称', '例如 deepseek-chat 或 gpt-4o-mini'),
            ('api_key', 'API Key', '留空表示不启用 AI 问答（只保存后即关闭）'),
        ]
        vars_ = {}
        r = 1
        for key, label, tip in rows:
            tk.Label(win, text=label, bg=C_PANEL, fg=C_TEXT, font=(self.ui_font, 10)).grid(
                row=r, column=0, sticky='e', padx=(14, 6), pady=(8, 0))
            v = tk.StringVar(value=cfg.get(key, ''))
            e = tk.Entry(win, textvariable=v, width=40, font=(self.ui_font, 10),
                         show='*' if key == 'api_key' else '')
            e.grid(row=r, column=1, sticky='w', padx=(0, 14), pady=(8, 0))
            tk.Label(win, text=tip, bg=C_PANEL, fg='#7A8D85', font=(self.ui_font, 8)).grid(
                row=r + 1, column=1, sticky='w', padx=(0, 14))
            vars_[key] = v
            r += 2

        def save():
            new_cfg = {
                'base_url': vars_['base_url'].get().strip() or llm_mod.DEFAULT_CONFIG['base_url'],
                'model': vars_['model'].get().strip() or llm_mod.DEFAULT_CONFIG['model'],
                'api_key': vars_['api_key'].get().strip(),
            }
            try:
                llm_mod.save_config(CONFIG_PATH, new_cfg)
            except Exception as e:
                self.chat('warn', f'保存设置失败：{e}')
                return
            self.cfg = new_cfg
            self.llm_client = llm_mod.LLMClient(new_cfg) if llm_mod.config_enabled(new_cfg) else None
            self.coach.set_llm(self.llm_client)
            if self.lesson_view is not None:
                self.lesson_view.set_llm(self.llm_client)
            if self.llm_client:
                self.chat('sys', 'AI 设置已保存，AI 问答已开启：遇到本地教练答不上来的问题会自动问 AI。')
            else:
                self.chat('sys', 'AI 设置已保存（未填写 API Key），继续使用本地教练。')
            self._update_status()
            win.destroy()

        btns = tk.Frame(win, bg=C_PANEL)
        btns.grid(row=r, column=0, columnspan=2, pady=14)
        ttk.Button(btns, text='保存', command=save, width=10).pack(side='left', padx=6)
        ttk.Button(btns, text='取消', command=win.destroy, width=10).pack(side='left', padx=6)
        win.update_idletasks()
        # 居中到主窗口
        try:
            x = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_width()) // 2
            y = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_height()) // 3
            win.geometry(f'+{max(0, x)}+{max(0, y)}')
        except Exception:
            pass
        win.grab_set()
        win.focus_set()

    def _on_close(self):
        self._cancel_animations()
        if hasattr(self, 'eval_display'):
            self.eval_display.close()
        try:
            ai_engine.shutdown()
        except Exception:
            pass
        try:
            self.sound.stop()
        except Exception:
            pass
        self.root.destroy()


def _log_error(exc_type, exc_value, exc_tb):
    """把未捕获的异常写到 error.log（用 pythonw 启动时没有控制台可看）。"""
    import traceback
    import datetime
    try:
        with open(os.path.join(BASE_DIR, 'error.log'), 'a', encoding='utf-8') as f:
            f.write(datetime.datetime.now().isoformat(timespec='seconds') + '\n')
            traceback.print_exception(exc_type, exc_value, exc_tb, file=f)
            f.write('\n')
    except Exception:
        pass


def main():
    root = tk.Tk()
    root.report_callback_exception = _log_error
    sys.excepthook = _log_error
    try:
        threading.excepthook = lambda args: _log_error(args.exc_type, args.exc_value, args.exc_traceback)
    except Exception:
        pass
    try:
        XiangqiApp(root)
    except Exception:
        import traceback
        traceback.print_exc()
        _log_error(*sys.exc_info())
        raise
    root.mainloop()


if __name__ == '__main__':
    main()
