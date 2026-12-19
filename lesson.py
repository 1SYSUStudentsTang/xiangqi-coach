# -*- coding: utf-8 -*-
"""棋谱学堂：课程重放会话（LessonSession）与学习视图（LessonView）。

- LessonSession 为纯逻辑，可在无界面环境下做测试；
- LessonView 是嵌入主窗口的 Tkinter 视图：左侧课程目录、中间棋盘、右侧讲解/变式/控制；
- 支持上一步/下一步/自动播放、进入变式与返回主线、在当前课堂内练习和电脑下棋、返回首页。
"""

import math
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk, font as tkfont

import engine
import ai_engine
import llm
from coach import Coach, Reply
from eval_display import EvalBar, EvalDisplay
from game import Game
from rules import (RED, BLACK, DISPLAY, find_moves_by_notation,
                   move_to_notation, other, side_name)
from lesson_data import LESSONS, CATEGORY_ORDER, CHESS_SAYINGS
from board_layout import BoardLayout

# 与主界面一致的棋盘视觉参数
C_BG_DARK = '#F2F6F1'
C_FRAME = '#FFFFFF'
C_BOARD = '#F1D6A0'
C_BOARD_BORDER = '#9B7B55'
C_LINE = '#8B6C49'
C_PIECE_FACE = '#FAF1DC'
C_RED = '#B02A1E'
C_BLACK = '#20242B'
C_PANEL = '#FFFFFF'
C_TEXT = '#263B34'
C_BORDER = '#C8DDD5'
C_MUTED = '#6E8178'
C_SOFT = '#E8F3EE'
C_ACCENT = '#2F7D6A'
C_ACCENT_HOVER = '#3B917B'
C_HEADER = '#2F6F61'
C_HEADER_TEXT = '#F8FCFA'
PRACTICE_OFFBOOK_SEARCH = (6, 2.6)
LESSON_PACE_OPTIONS = ['快', '标准', '慢']
LESSON_PACE_DELAY_MS = {'快': 220, '标准': 900, '慢': 1800}
MARGIN_X = 40
MARGIN_Y = 34
CELL = 52


def _pick_font(widget, candidates, default='Arial'):
    try:
        fams = set(tkfont.families(widget))
    except Exception:
        fams = set()
    for name in candidates:
        if name in fams:
            return name
    return default


def resolve_move(game, text):
    """把课程数据里的中文记谱解析为当前局面唯一合法着法。"""
    hits = find_moves_by_notation(game.board, game.turn, text)
    if len(hits) != 1:
        raise ValueError(f'着法 “{text}” 在该局面无法唯一匹配（匹配 {len(hits)} 个）')
    return hits[0]


class LessonSession:
    """一课棋谱的重放状态：当前位置、变式栈、讲解获取。"""

    def __init__(self, lesson):
        self.lesson = lesson
        self.reset()

    # ---------- 状态 ----------
    def reset(self):
        self.game = Game(self.lesson['fen'])
        self.nodes = self.lesson['main']
        self.idx = 0
        self.frames = []         # 进入变式时保存父层 {'nodes','idx','label','var_note'}
        self.line_label = '主线'
        self.var_note = ''

    def total(self):
        return len(self.nodes)

    def can_next(self):
        return self.idx < len(self.nodes)

    def can_prev(self):
        return self.idx > 0 or bool(self.frames)

    def is_variation(self):
        return bool(self.frames)

    # ---------- 前进 / 后退 ----------
    def next_node(self):
        if not self.can_next():
            return None
        node = self.nodes[self.idx]
        mv = resolve_move(self.game, node['move'])
        side = self.game.turn
        entry = self.game.make_move(mv)
        self.idx += 1
        return {'node': node, 'notation': entry['notation'], 'side': side, 'entry': entry}

    def prev_node(self):
        if self.idx > 0:
            self.game.undo()
            self.idx -= 1
            return True
        if self.frames:
            self.exit_variation()
            return True
        return False

    def goto_start(self):
        self.reset()

    def goto_end(self):
        while self.can_next():
            self.next_node()

    # ---------- 变式 ----------
    def available_variations(self):
        if self.can_next():
            return self.nodes[self.idx].get('variations') or []
        return []

    def enter_variation(self, vi):
        node = self.nodes[self.idx]
        var = node['variations'][vi]
        self.frames.append({'nodes': self.nodes, 'idx': self.idx,
                            'label': self.line_label, 'var_note': self.var_note})
        self.nodes = var['moves']
        self.idx = 0
        self.line_label = var.get('name', '变式')
        self.var_note = var.get('note', '')
        return var

    def exit_variation(self):
        if not self.frames:
            return False
        for _ in range(self.idx):
            self.game.undo()
        f = self.frames.pop()
        self.nodes = f['nodes']
        self.idx = f['idx']
        self.line_label = f['label']
        self.var_note = f['var_note']
        return True

    # ---------- 展示信息 ----------
    def current_fen(self):
        return self.game.fen()

    def current_move_info(self):
        if self.idx <= 0:
            return None
        node = self.nodes[self.idx - 1]
        entry = self.game.history[-1]
        return {'node': node, 'notation': entry['notation'], 'side': entry['turn'],
                'captured': entry['captured'], 'check': entry.get('check', False)}

    def current_comment(self):
        lesson = self.lesson
        info = self.current_move_info()
        parts = []
        if info is None:
            parts.append('【起始局面】\n' + lesson.get('intro', ''))
            if self.frames:
                parts.append('\n【' + self.line_label + '】从这个局面开始演示变式。')
            return '\n'.join(parts)
        node = info['node']
        cap = f'（吃掉{DISPLAY[info["captured"]]}）' if info['captured'] != '.' else ''
        chk = '，将军' if info['check'] else ''
        parts.append(f"着法：{info['notation']}{cap}{chk}\n{node.get('comment', '')}")
        if not self.can_next():
            if self.frames:
                if self.var_note:
                    parts.append('\n【变式小结】' + self.var_note)
            else:
                res = self.game.result()
                if res is not None:
                    parts.append('\n【本课结束】' + res['text'])
                elif lesson.get('ending'):
                    parts.append('\n【本课小结】' + lesson['ending'])
        return '\n'.join(parts)

    def current_header(self):
        info = self.current_move_info()
        if info is None:
            return f'{self.line_label} · 起始局面'
        turn_no = (len(self.game.history) + 1) // 2
        cap = f'（吃{DISPLAY[info["captured"]]}）' if info['captured'] != '.' else ''
        chk = '，将军' if info['check'] else ''
        return f"第 {turn_no} 回合 · {side_name(info['side'])} {info['notation']}{cap}{chk}"

    def record_lines(self):
        hist = self.game.history
        lines = []
        i = 0
        while i < len(hist):
            no = i // 2 + 1
            a = hist[i]['notation'] if hist[i]['turn'] == RED else '…'
            b = hist[i + 1]['notation'] if (i + 1 < len(hist) and hist[i + 1]['turn'] == BLACK) else ''
            lines.append(f'{no}. {a}   {b}'.rstrip())
            i += 2
        return '\n'.join(lines)


class LessonPractice:
    """课堂内练习状态：保存起始局面、玩家执方、跟谱状态、悔棋与记录，不修改课程会话。"""

    def __init__(self, fen, book_nodes=None, book_idx=0, book_line_label='主线', both_sides=False):
        self.start_fen = fen
        self.human_side = Game(fen).turn
        self.both_sides = bool(both_sides)
        self.game = Game(fen)
        self.start_book_nodes = book_nodes
        self.start_book_idx = book_idx
        self.start_book_line_label = book_line_label
        self.book_nodes = book_nodes
        self.book_idx = book_idx
        self.book_line_label = book_line_label
        self.off_book = book_nodes is None
        self.book_ended = book_nodes is not None and book_idx >= len(book_nodes)
        self.last_book_event = None
        self._book_snapshots = []

    def controls(self, side):
        return self.both_sides or side == self.human_side

    def book_active(self):
        return (not self.off_book and not self.book_ended
                and self.book_nodes is not None and self.book_idx < len(self.book_nodes))

    def next_book_move(self):
        if not self.book_active():
            return None
        try:
            return resolve_move(self.game, self.book_nodes[self.book_idx]['move'])
        except ValueError:
            return None

    def _book_state(self):
        return (self.book_nodes, self.book_idx, self.off_book, self.book_ended,
                self.book_line_label, self.last_book_event)

    def _restore_book_state(self, state):
        (self.book_nodes, self.book_idx, self.off_book, self.book_ended,
         self.book_line_label, self.last_book_event) = state

    def play(self, mv):
        self._book_snapshots.append(self._book_state())
        event = 'deviated' if self.off_book else ('book_end' if self.book_ended else 'deviated')
        if self.book_active():
            node = self.book_nodes[self.book_idx]
            try:
                expected = resolve_move(self.game, node['move'])
            except ValueError:
                expected = None
            if expected is not None and mv == expected:
                self.book_idx += 1
                event = 'book'
                if self.book_idx >= len(self.book_nodes):
                    self.book_ended = True
            else:
                matched = False
                for var in node.get('variations') or []:
                    moves = var.get('moves') or []
                    if not moves:
                        continue
                    try:
                        first = resolve_move(self.game, moves[0]['move'])
                    except ValueError:
                        continue
                    if mv == first:
                        self.book_nodes = moves
                        self.book_idx = 1
                        self.book_line_label = var.get('name', '变式')
                        event = 'variation'
                        matched = True
                        if self.book_idx >= len(self.book_nodes):
                            self.book_ended = True
                        break
                if not matched:
                    self.off_book = True
                    event = 'deviated'
        captured = self.game.board[mv[2] * 9 + mv[3]]
        entry = self.game.make_move(mv)
        self.last_book_event = event
        return captured, entry, self.game.result()

    def undo(self):
        if not self.game.history:
            return False
        self.game.undo()
        if self._book_snapshots:
            self._restore_book_state(self._book_snapshots.pop())
        if not self.both_sides:
            while self.game.history and self.game.turn != self.human_side:
                self.game.undo()
                if self._book_snapshots:
                    self._restore_book_state(self._book_snapshots.pop())
        return True

    def reset(self):
        self.game = Game(self.start_fen)
        self.book_nodes = self.start_book_nodes
        self.book_idx = self.start_book_idx
        self.book_line_label = self.start_book_line_label
        self.off_book = self.start_book_nodes is None
        self.book_ended = (self.start_book_nodes is not None
                           and self.start_book_idx >= len(self.start_book_nodes))
        self.last_book_event = None
        self._book_snapshots = []

    def record_lines(self):
        hist = self.game.history
        lines = []
        i = 0
        while i < len(hist):
            no = i // 2 + 1
            a = hist[i]['notation'] if hist[i]['turn'] == RED else '…'
            b = hist[i + 1]['notation'] if (i + 1 < len(hist) and hist[i + 1]['turn'] == BLACK) else ''
            lines.append(f'{no}. {a}   {b}'.rstrip())
            i += 2
        return '\n'.join(lines)


class LessonView(tk.Frame):
    """棋谱学堂视图（嵌入主窗口）。

    支持在当前课堂内进入练习、悔棋、重来和返回讲解；
    on_home()：点击“返回首页”时回调主程序。
    """

    def __init__(self, parent, piece_images, on_home=None, lessons=None,
                 start_index=0, sound=None, llm_client=None):
        super().__init__(parent, bg=C_BG_DARK)
        self.piece_images = piece_images
        self.sound = sound
        self.on_home = on_home
        self.lessons = lessons or LESSONS
        self.llm_client = llm_client
        self.coach = Coach(llm_client)
        self.ui_font = _pick_font(self, ['微软雅黑', 'Microsoft YaHei', '黑体', 'SimHei'])
        self.piece_font = _pick_font(self, ['楷体', 'KaiTi', '华文楷体', '微软雅黑'])
        self.session = None
        self._play_after = None
        self.playing = False
        self.lesson_buttons = []
        self.current_index = 0
        self.type_filter = '全部'
        self.filter_buttons = {}
        self.flipped = False
        self.flip_var = tk.BooleanVar(value=False)
        self.both_var = tk.BooleanVar(value=False)
        self.practice = None
        self.practice_selected = None
        self.practice_thinking = False
        self.practice_message = ''
        self.practice_version = 0
        self.practice_queue = queue.Queue()
        self.practice_after = None
        self.practice_hint = None
        self.practice_ai_started = None
        self.practice_pace_var = tk.StringVar(value='慢')
        self.practice_chat_busy = False
        self.practice_chat_version = 0
        self.practice_chat_queue = queue.Queue()
        self.practice_chat_after = None

        self._build_ui()
        self.load_lesson(start_index)

        self.bind('<Left>', lambda e: self._manual(self._prev))
        self.bind('<Right>', lambda e: self._manual(self._next))
        self.bind('<Home>', lambda e: self._manual(self._goto_start))
        self.bind('<End>', lambda e: self._manual(self._goto_end))
        self.bind('<space>', lambda e: self._toggle_play())

    # ==================================================================
    # 界面搭建
    # ==================================================================
    def _build_ui(self):
        frame = tk.Frame(self, bg=C_BG_DARK)
        frame.pack(fill='both', expand=True, padx=10, pady=10)
        frame.columnconfigure(0, weight=0)
        frame.columnconfigure(1, weight=2)
        frame.columnconfigure(2, weight=1)
        frame.rowconfigure(0, weight=1)

        # ---------------- 左：课程目录 ----------------
        left = tk.Frame(frame, bg=C_PANEL, highlightbackground=C_BORDER, highlightthickness=1, width=198)
        left.grid(row=0, column=0, sticky='ns', padx=(0, 10))
        left.pack_propagate(False)
        tk.Label(left, text='课程目录', font=(self.ui_font, 12, 'bold'), bg=C_HEADER,
                 fg=C_HEADER_TEXT, anchor='w', padx=12, pady=8).pack(fill='x')
        filters = tk.Frame(left, bg=C_PANEL)
        filters.pack(fill='x', padx=8, pady=(8, 0))
        for kind in ('全部', '全局', '残局'):
            b = tk.Button(filters, text=kind, font=(self.ui_font, 8, 'bold'), relief='flat', bd=0,
                          cursor='hand2', takefocus=0, padx=2, pady=4,
                          command=lambda k=kind: self._set_filter(k))
            b.pack(side='left', fill='x', expand=True, padx=1)
            self.filter_buttons[kind] = b
        if self.on_home is not None:
            ttk.Button(left, text='⌂ 返回首页', command=self._home, takefocus=0).pack(
                fill='x', padx=8, pady=(6, 0))
        self.flip_check = tk.Checkbutton(
            left, text='翻转棋盘', variable=self.flip_var, command=self._on_flip_toggle,
            font=(self.ui_font, 9), bg=C_PANEL, fg='#4D625A', activebackground=C_PANEL,
            activeforeground='#2F5A4C', selectcolor='#F2FAF6', highlightthickness=0, bd=0,
            anchor='w', padx=4, cursor='hand2', takefocus=0)
        self.flip_check.pack(fill='x', padx=8, pady=(6, 0))
        tk.Label(left, text='← → 上一步 / 下一步\n空格 自动播放 / 暂停\nHome / End 回起点 / 到结尾',
                 font=(self.ui_font, 8), bg=C_PANEL, fg=C_MUTED, justify='left').pack(
            side='bottom', anchor='w', padx=10, pady=(0, 8))

        # 课程目录（可滚动，课程增多后也不挤）
        list_wrap = tk.Frame(left, bg=C_PANEL)
        list_wrap.pack(fill='both', expand=True, padx=(6, 2), pady=6)
        self.list_canvas = tk.Canvas(list_wrap, bg=C_PANEL, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(list_wrap, orient='vertical', command=self.list_canvas.yview)
        self.list_canvas.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        self.list_canvas.pack(side='left', fill='both', expand=True)
        self.list_frame = tk.Frame(self.list_canvas, bg=C_PANEL)
        self._list_win = self.list_canvas.create_window((0, 0), window=self.list_frame, anchor='nw')
        self.list_frame.bind('<Configure>',
                             lambda e: self.list_canvas.configure(scrollregion=self.list_canvas.bbox('all')))
        self.list_canvas.bind('<Configure>',
                              lambda e: self.list_canvas.itemconfigure(self._list_win, width=e.width))
        self.list_canvas.bind('<Enter>', lambda e: self.list_canvas.bind_all('<MouseWheel>', self._on_list_wheel))
        self.list_canvas.bind('<Leave>', lambda e: self.list_canvas.unbind_all('<MouseWheel>'))

        self._rebuild_course_list()

        # ---------------- 中：棋盘 ----------------
        mid = tk.Frame(frame, bg=C_FRAME, highlightbackground=C_BORDER, highlightthickness=1)
        mid.grid(row=0, column=1, sticky='nsew')
        cw = MARGIN_X * 2 + 8 * CELL
        ch = MARGIN_Y * 2 + 9 * CELL
        self.layout = BoardLayout(cw, ch)
        self.canvas = tk.Canvas(mid, width=cw, height=ch, bg=C_BOARD, highlightthickness=0, cursor='arrow')
        self.canvas.pack(fill='both', expand=True, padx=10, pady=(10, 4))
        self.canvas.bind('<Configure>', self._on_canvas_configure)
        self.canvas.bind('<Button-1>', self._on_board_click)
        self.line_label = tk.Label(mid, text='', font=(self.ui_font, 9), bg=C_FRAME,
                                   fg='#40695D', anchor='w', padx=12, pady=6)
        self.line_label.pack(fill='x')

        # ---------------- 右：讲解 / 变式 / 控制 ----------------
        right = tk.Frame(frame, bg=C_PANEL, highlightbackground=C_BORDER, highlightthickness=1)
        right.grid(row=0, column=2, sticky='nsew', padx=(10, 0))
        right.columnconfigure(0, weight=1)
        right.rowconfigure(5, weight=1)
        self.right_panel = right

        self.title_lbl = tk.Label(right, text='', font=(self.ui_font, 12, 'bold'), bg=C_PANEL,
                                  fg=C_TEXT, anchor='w', justify='left', wraplength=360, padx=12, pady=0)
        self.title_lbl.grid(row=0, column=0, sticky='ew', pady=(10, 0))
        self.source_lbl = tk.Label(right, text='', font=(self.ui_font, 8), bg=C_PANEL,
                                   fg=C_MUTED, anchor='w', justify='left', wraplength=360, padx=12, pady=0)
        self.source_lbl.grid(row=1, column=0, sticky='ew', pady=(2, 4))
        self.saying_lbl = tk.Label(right, text='', font=(self.ui_font, 8), bg='#F3F8F5', fg='#356B5C',
                                   anchor='w', justify='left', wraplength=360, padx=10, pady=5)
        self.saying_lbl.grid(row=2, column=0, sticky='ew', padx=12, pady=(0, 5))
        self.move_header = tk.Label(right, text='', font=(self.ui_font, 10, 'bold'), bg=C_SOFT,
                                    fg='#245B4D', anchor='w', justify='left', wraplength=360, padx=10, pady=5)
        self.move_header.grid(row=3, column=0, sticky='ew', padx=12, pady=(0, 4))

        self.eval_bar = EvalBar(right, self.ui_font, bg=C_PANEL)
        self.eval_bar.grid(row=4, column=0, sticky='w', padx=12, pady=(0, 4))
        self.eval_display = EvalDisplay(self.eval_bar, self.winfo_toplevel())

        self.comment_text = tk.Text(right, wrap='word', font=(self.ui_font, 10), bg='#FCFEFC', fg=C_TEXT,
                                    relief='flat', padx=10, pady=8, spacing1=2, spacing3=4, height=8, width=34,
                                    highlightthickness=1, highlightbackground=C_BORDER,
                                    state='disabled', cursor='arrow')
        self.comment_text.grid(row=5, column=0, sticky='nsew', padx=12, pady=(0, 4))

        self.var_frame = tk.Frame(right, bg=C_PANEL)
        self.var_frame.grid(row=6, column=0, sticky='ew', padx=12, pady=(2, 4))

        ctrl = tk.Frame(right, bg=C_PANEL)
        ctrl.grid(row=7, column=0, sticky='ew', padx=12, pady=(2, 4))
        crow1 = tk.Frame(ctrl, bg=C_PANEL)
        crow1.pack(fill='x')
        self.btn_start = ttk.Button(crow1, text='⏮ 开局', width=6, command=lambda: self._manual(self._goto_start), takefocus=0)
        self.btn_prev = ttk.Button(crow1, text='◀ 上一步', width=8, command=lambda: self._manual(self._prev), takefocus=0)
        self.btn_next = ttk.Button(crow1, text='下一步 ▶', width=8, command=lambda: self._manual(self._next), takefocus=0)
        self.btn_end = ttk.Button(crow1, text='终局 ⏭', width=6, command=lambda: self._manual(self._goto_end), takefocus=0)
        for b in (self.btn_start, self.btn_prev, self.btn_next, self.btn_end):
            b.pack(side='left', padx=1)
        crow2 = tk.Frame(ctrl, bg=C_PANEL)
        crow2.pack(fill='x', pady=(3, 0))
        self.btn_play = ttk.Button(crow2, text='▶ 自动播放', width=11, command=self._toggle_play, takefocus=0)
        self.btn_play.pack(side='left', padx=1)
        self.shortcut_lbl = tk.Label(crow2, text='（空格键）', font=(self.ui_font, 8),
                                     bg=C_PANEL, fg=C_MUTED)
        self.shortcut_lbl.pack(side='left', padx=4)
        self.both_chk = tk.Checkbutton(
            crow2, text='两边都由我下', variable=self.both_var, command=self._on_practice_both_toggle,
            font=(self.ui_font, 8), bg=C_PANEL, fg='#4D625A', activebackground=C_PANEL,
            activeforeground='#2F5A4C', selectcolor='#F2FAF6', highlightthickness=0, bd=0,
            padx=2, cursor='hand2', takefocus=0)
        self.practice_pace_lbl = tk.Label(crow2, text='电脑节奏', font=(self.ui_font, 8),
                                          bg=C_PANEL, fg=C_MUTED)
        self.practice_pace_box = ttk.Combobox(
            crow2, textvariable=self.practice_pace_var, values=LESSON_PACE_OPTIONS,
            state='readonly', width=4, font=(self.ui_font, 8))
        self.practice_pace_box.bind('<<ComboboxSelected>>', self._on_practice_pace_change)

        tk.Label(right, text='着法记录', font=(self.ui_font, 8), bg=C_PANEL, fg=C_MUTED, anchor='w').grid(
            row=8, column=0, sticky='w', padx=12)
        self.record_text = tk.Text(right, wrap='none', font=(self.ui_font, 9), bg='#FCFEFC', fg=C_TEXT,
                                   relief='flat', padx=10, pady=6, height=7, width=34, highlightthickness=1,
                                   highlightbackground=C_BORDER, state='disabled', cursor='arrow')
        self.record_text.grid(row=9, column=0, sticky='ew', padx=12, pady=(2, 6))

        self.btn_practice = ttk.Button(right, text='在课堂内和电脑练', command=self._practice, takefocus=0)
        self.btn_practice.grid(row=10, column=0, sticky='ew', padx=12, pady=(0, 4))
        self.practice_note = tk.Label(right, text='在任意一步进入课堂练习，直接在当前界面走子、悔棋或返回讲解。',
                                      font=(self.ui_font, 8), bg=C_PANEL, fg=C_MUTED, anchor='w', justify='left',
                                      wraplength=370)
        self.practice_note.grid(row=11, column=0, sticky='w', padx=12, pady=(0, 8))

        self.practice_chat_frame = tk.Frame(right, bg=C_PANEL)
        self.practice_chat_frame.grid(row=12, column=0, sticky='nsew', padx=12, pady=(6, 8))
        self.practice_chat_frame.columnconfigure(0, weight=1)
        self.practice_chat_frame.rowconfigure(1, weight=1)
        chat_head = tk.Frame(self.practice_chat_frame, bg=C_PANEL)
        chat_head.grid(row=0, column=0, sticky='ew', pady=(0, 3))
        tk.Label(chat_head, text='AI 对话', font=(self.ui_font, 9, 'bold'),
                 bg=C_PANEL, fg='#245B4D').pack(side='left')
        self.chat_status_lbl = tk.Label(chat_head, text='', font=(self.ui_font, 8),
                                        bg=C_PANEL, fg=C_MUTED)
        self.chat_status_lbl.pack(side='right')
        chat_wrap = tk.Frame(self.practice_chat_frame, bg=C_PANEL)
        chat_wrap.grid(row=1, column=0, sticky='nsew', pady=(0, 4))
        chat_wrap.rowconfigure(0, weight=1)
        chat_wrap.columnconfigure(0, weight=1)
        self.practice_chat_text = tk.Text(
            chat_wrap, wrap='word', font=(self.ui_font, 9), bg='#FCFEFC', fg=C_TEXT,
            relief='flat', padx=8, pady=6, spacing1=1, spacing3=3, height=5, width=20,
            highlightthickness=1, highlightbackground=C_BORDER, state='disabled', cursor='arrow')
        self.practice_chat_text.grid(row=0, column=0, sticky='nsew')
        chat_sb = ttk.Scrollbar(chat_wrap, orient='vertical', command=self.practice_chat_text.yview)
        chat_sb.grid(row=0, column=1, sticky='ns')
        self.practice_chat_text.configure(yscrollcommand=chat_sb.set)
        self.practice_chat_text.tag_configure('you', foreground='#1F6B80', font=(self.ui_font, 9, 'bold'))
        self.practice_chat_text.tag_configure('coach', foreground=C_TEXT, font=(self.ui_font, 9))
        self.practice_chat_text.tag_configure('sys', foreground=C_MUTED, font=(self.ui_font, 8))
        self.practice_chat_text.tag_configure('warn', foreground='#B23A32', font=(self.ui_font, 9, 'bold'))
        practice_quick = tk.Frame(self.practice_chat_frame, bg=C_PANEL)
        practice_quick.grid(row=2, column=0, sticky='ew', pady=(0, 4))
        self.practice_quick_btns = []
        for text, cmd in (
            ('提示一步', lambda: self._practice_quick('提示')),
            ('分析局面', lambda: self._practice_quick('分析局面')),
            ('对方威胁', lambda: self._practice_quick('对方有什么威胁')),
            ('换一个', lambda: self._practice_quick('换一个')),
        ):
            btn = ttk.Button(practice_quick, text=text, command=cmd, width=7, takefocus=0)
            btn.pack(side='left', padx=1)
            self.practice_quick_btns.append(btn)
        chat_input = tk.Frame(self.practice_chat_frame, bg=C_PANEL)
        chat_input.grid(row=3, column=0, sticky='ew')
        chat_input.columnconfigure(0, weight=1)
        self.practice_chat_entry = tk.Entry(
            chat_input, font=(self.ui_font, 9), relief='flat', bg='#FFFFFF',
            highlightthickness=1, highlightbackground=C_BORDER, highlightcolor=C_ACCENT)
        self.practice_chat_entry.grid(row=0, column=0, sticky='ew', ipady=3, padx=(0, 4))
        self.practice_chat_entry.bind('<Return>', self._practice_chat_send)
        self.practice_chat_send_btn = ttk.Button(
            chat_input, text='发送', command=self._practice_chat_send, width=5, takefocus=0)
        self.practice_chat_send_btn.grid(row=0, column=1)
        self.practice_chat_frame.grid_remove()
        self._update_chat_status()

    def _on_list_wheel(self, event):
        try:
            self.list_canvas.yview_scroll(int(-1 * (event.delta / 120)), 'units')
        except Exception:
            pass

    def _on_canvas_configure(self, event):
        if event.width <= 1 or event.height <= 1:
            return
        self.layout = BoardLayout(event.width, event.height)
        if self.session is not None:
            self._redraw()

    def _on_flip_toggle(self):
        self.flipped = bool(self.flip_var.get())
        self._redraw()

    def _set_practice_layout(self, active):
        right = self.right_panel
        if active:
            self.saying_lbl.grid_remove()
            self.var_frame.grid_remove()
            self.practice_note.grid_remove()
            self.comment_text.configure(height=4)
            self.record_text.configure(height=3)
            right.rowconfigure(5, weight=0)
            right.rowconfigure(12, weight=1)
            self.practice_chat_frame.grid()
        else:
            self.saying_lbl.grid()
            self.var_frame.grid()
            self.practice_note.grid()
            self.comment_text.configure(height=8)
            self.record_text.configure(height=7)
            right.rowconfigure(5, weight=1)
            right.rowconfigure(12, weight=0)
            self.practice_chat_frame.grid_remove()

    def _update_chat_status(self):
        if not hasattr(self, 'chat_status_lbl'):
            return
        if self.practice_chat_busy:
            text = '正在思考…'
        elif self.llm_client is not None:
            text = f'AI问答：已开启 · {ai_engine.engine_name()}'
        else:
            text = f'本地教练 · {ai_engine.engine_name()}'
        self.chat_status_lbl.config(text=text)

    def set_llm(self, llm_client):
        self.llm_client = llm_client
        self.coach.set_llm(llm_client)
        self._update_chat_status()

    def _append_chat(self, who, text):
        if not text:
            return
        prefix = {'you': '你：', 'coach': '教练：', 'sys': '', 'warn': '⚠ '}.get(who, '')
        self.practice_chat_text.configure(state='normal')
        self.practice_chat_text.insert('end', prefix + text + '\n\n', who)
        self.practice_chat_text.configure(state='disabled')
        self.practice_chat_text.see('end')

    def _cancel_practice_chat(self):
        self.practice_chat_version += 1
        if self.practice_chat_after is not None:
            try:
                self.after_cancel(self.practice_chat_after)
            except Exception:
                pass
            self.practice_chat_after = None
        while not self.practice_chat_queue.empty():
            try:
                self.practice_chat_queue.get_nowait()
            except queue.Empty:
                break
        self.practice_chat_busy = False
        if hasattr(self, 'practice_chat_entry'):
            self.practice_chat_entry.configure(state='normal')
            self.practice_chat_send_btn.configure(state='normal')
            for btn in getattr(self, 'practice_quick_btns', []):
                btn.configure(state='normal')
        self._update_chat_status()

    def _reset_practice_chat(self):
        self._cancel_practice_chat()
        self.practice_chat_text.configure(state='normal')
        self.practice_chat_text.delete('1.0', 'end')
        self.practice_chat_text.configure(state='disabled')
        self._append_chat('sys', '可以直接问“提示”“局势”“对方有什么威胁”，或输入着法/自由问题。')

    def _practice_quick(self, text):
        if self.practice is None or self.practice_chat_busy:
            return
        self.practice_chat_entry.delete(0, tk.END)
        self.practice_chat_entry.insert(0, text)
        self._practice_chat_send()

    def _practice_chat_send(self, event=None):
        if self.practice is None or self.practice_chat_busy:
            return 'break'
        text = self.practice_chat_entry.get().strip()
        if not text:
            return 'break'
        self.practice_chat_entry.delete(0, tk.END)
        self._append_chat('you', text)
        self.practice_chat_busy = True
        self.practice_chat_entry.configure(state='disabled')
        self.practice_chat_send_btn.configure(state='disabled')
        for btn in getattr(self, 'practice_quick_btns', []):
            btn.configure(state='disabled')
        self._update_chat_status()
        p = self.practice
        snapshot = p.game.clone()
        self.coach.human_sides = {p.human_side}
        token = self.practice_chat_version
        hist_len = len(p.game.history)

        def work():
            try:
                reply = self.coach.respond(text, snapshot)
            except Exception as exc:
                reply = Reply(f'哎呀，出了点小问题：{exc}')
            self.practice_chat_queue.put(('reply', token, p, hist_len, reply))

        threading.Thread(target=work, daemon=True).start()
        if self.practice_chat_after is None:
            self.practice_chat_after = self.after(60, self._poll_practice_chat)
        return 'break'

    def _poll_practice_chat(self):
        self.practice_chat_after = None
        if self.practice is None:
            return
        try:
            _kind, token, p, hist_len, reply = self.practice_chat_queue.get_nowait()
        except queue.Empty:
            self.practice_chat_after = self.after(60, self._poll_practice_chat)
            return
        if token != self.practice_chat_version or self.practice is not p:
            return
        self.practice_chat_busy = False
        self.practice_chat_entry.configure(state='normal')
        self.practice_chat_send_btn.configure(state='normal')
        for btn in getattr(self, 'practice_quick_btns', []):
            btn.configure(state='normal')
        stale = len(p.game.history) != hist_len
        if reply.text:
            text = reply.text + ('\n（以上回答基于你提问时的局面）' if stale else '')
            self._append_chat('coach', text)
        if not stale:
            self._apply_chat_action(reply)
            if reply.highlight and reply.highlight in p.game.legal_moves():
                self.practice_hint = (reply.highlight, reply.kind or 'hint')
        self._update_chat_status()
        self._refresh()

    def _apply_chat_action(self, reply):
        p = self.practice
        if p is None or reply.action is None:
            return
        name = reply.action[0]
        if name == 'play':
            mv = reply.action[1]
            if p.game.turn == p.human_side and mv in p.game.legal_moves():
                self._practice_make_move(mv)
        elif name == 'undo':
            self._practice_undo()
        elif name == 'new':
            self._practice_reset()
        elif name in ('offer_draw', 'resign'):
            self._append_chat('sys', '课堂练习里不处理求和/认输，可以直接重来或返回讲解。')

    def _ensure_lesson_visible(self, index):
        self.update_idletasks()
        btn = None
        for i, b in self.lesson_buttons:
            if i == index:
                btn = b
                break
        if btn is None:
            return
        total = max(1, self.list_frame.winfo_height())
        view_h = self.list_canvas.winfo_height()
        if view_h <= 1:
            return
        top = btn.winfo_y()
        bottom = top + btn.winfo_height()
        view_top = self.list_canvas.canvasy(0)
        if bottom > view_top + view_h:
            self.list_canvas.yview_moveto(min(1.0, bottom / total))
        elif top < view_top:
            self.list_canvas.yview_moveto(max(0.0, top / total))

    # ==================================================================
    # 课程加载与刷新
    # ==================================================================
    def _update_filter_buttons(self):
        counts = {'全部': len(self.lessons)}
        for kind in ('全局', '残局'):
            counts[kind] = sum(1 for lesson in self.lessons if lesson.get('type') == kind)
        for kind, button in self.filter_buttons.items():
            active = kind == self.type_filter
            button.configure(text=f'{kind} {counts[kind]}',
                             bg=C_ACCENT if active else C_SOFT,
                             fg='#FFFFFF' if active else '#225E50',
                             activebackground=C_ACCENT_HOVER if active else '#D4E8E0')

    def _rebuild_course_list(self):
        for widget in self.list_frame.winfo_children():
            widget.destroy()
        self.lesson_buttons = []
        self._update_filter_buttons()
        for cat in CATEGORY_ORDER:
            items = [(i, lesson) for i, lesson in enumerate(self.lessons)
                     if lesson['category'] == cat and
                     (self.type_filter == '全部' or lesson.get('type') == self.type_filter)]
            if not items:
                continue
            tk.Label(self.list_frame, text=f'{cat}（{len(items)}）', font=(self.ui_font, 9, 'bold'),
                     bg=C_PANEL, fg='#4C7668', anchor='w').pack(fill='x', pady=(6, 2))
            for i, lesson in items:
                text = f"[{lesson.get('type', '全局')}] {lesson['title']}"
                b = tk.Button(self.list_frame, text=text, font=(self.ui_font, 9), anchor='w',
                              justify='left', wraplength=142, relief='flat', bd=0, bg=C_PANEL,
                              activebackground=C_SOFT, fg=C_TEXT, cursor='hand2',
                              padx=5, pady=4, takefocus=0,
                              command=lambda idx=i: self.load_lesson(idx))
                b.pack(fill='x', pady=1)
                self.lesson_buttons.append((i, b))
        self.list_canvas.yview_moveto(0)

    def _set_filter(self, kind):
        if kind == self.type_filter:
            return
        self._exit_practice(refresh=False)
        self.type_filter = kind
        self._rebuild_course_list()
        matching = [i for i, lesson in enumerate(self.lessons)
                    if kind == '全部' or lesson.get('type') == kind]
        if self.session is None or self.current_index not in matching:
            if matching:
                self.load_lesson(matching[0])
        else:
            self._highlight_lesson()
            self._ensure_lesson_visible(self.current_index)

    def _highlight_lesson(self):
        for i, b in self.lesson_buttons:
            if i == self.current_index:
                b.configure(bg='#DCEEE7', fg='#1E5A4C', font=(self.ui_font, 9, 'bold'))
            else:
                b.configure(bg=C_PANEL, fg=C_TEXT, font=(self.ui_font, 9))

    def load_lesson(self, index):
        self._exit_practice(refresh=False)
        self.stop_play()
        self.current_index = index
        self.session = LessonSession(self.lessons[index])
        self._highlight_lesson()
        self._refresh()
        self._ensure_lesson_visible(index)

    @staticmethod
    def _set_text(widget, text):
        widget.configure(state='normal')
        widget.delete('1.0', 'end')
        widget.insert('1.0', text)
        widget.configure(state='disabled')

    def _refresh(self):
        if self.practice is not None:
            self._refresh_practice()
            return
        s = self.session
        if s is None:
            return
        self._set_practice_layout(False)
        if not self.btn_play.winfo_manager():
            self.btn_play.pack(side='left', padx=1)
            self.shortcut_lbl.pack(side='left', padx=4)
        for w in (self.both_chk, self.practice_pace_lbl, self.practice_pace_box):
            if w.winfo_manager():
                w.pack_forget()
        lesson = s.lesson
        self._redraw()
        self.eval_display.update(s.game.board, s.game.turn, s.game.result())
        prefix = '变式' if s.is_variation() else '主线'
        self.line_label.config(text=f'{s.line_label}  ·  第 {s.idx}/{s.total()} 步')
        self.title_lbl.config(text=lesson['title'])
        self.source_lbl.config(text=f"{lesson['source']}  ·  {lesson['category']}  ·  {lesson['type']}")
        quote, source = CHESS_SAYINGS[self.current_index % len(CHESS_SAYINGS)]
        self.saying_lbl.config(text=f'棋谚 · {quote} —— {source}')
        self.move_header.config(text=s.current_header())
        self._set_text(self.comment_text, s.current_comment())

        for w in self.var_frame.winfo_children():
            w.destroy()
        if s.is_variation():
            ttk.Button(self.var_frame, text='↩ 返回主线', takefocus=0,
                       command=self._exit_variation).pack(anchor='w', pady=(0, 3))
        vs = s.available_variations()
        if vs:
            tk.Label(self.var_frame, text='此步有变式（点按钮进入分支）：', font=(self.ui_font, 8),
                     bg=C_PANEL, fg=C_MUTED, anchor='w').pack(fill='x')
            for vi, v in enumerate(vs):
                b = tk.Button(self.var_frame, text=v['name'], font=(self.ui_font, 9), bg=C_SOFT,
                              fg='#225E50', activebackground='#D4E8E0', relief='groove', bd=1,
                              wraplength=360, justify='left', anchor='w', cursor='hand2', takefocus=0,
                              padx=6, pady=4, command=lambda i=vi: self._enter_variation(i))
                b.pack(fill='x', pady=1)
        elif not s.is_variation():
            tk.Label(self.var_frame, text='（当前无变式，继续走主线即可）', font=(self.ui_font, 8),
                     bg=C_PANEL, fg=C_MUTED, anchor='w').pack(fill='x')

        self._set_text(self.record_text, s.record_lines())
        self.record_text.see('end')

        self.canvas.configure(cursor='arrow')
        self.btn_start.config(text='⏮ 开局', state='normal' if (s.idx > 0 or s.frames) else 'disabled')
        self.btn_prev.config(text='◀ 上一步', state='normal' if s.can_prev() else 'disabled')
        self.btn_next.config(text='下一步 ▶', state='normal' if s.can_next() else 'disabled')
        self.btn_end.config(text='终局 ⏭', state='normal' if s.can_next() else 'disabled')
        self.btn_play.config(text='⏸ 暂停' if self.playing else '▶ 自动播放', state='normal')
        self.practice_note.config(text='在任意一步进入课堂练习，直接在当前界面走子、悔棋或返回讲解。')
        turn = s.game.turn
        self.btn_practice.config(text=f'在课堂内和电脑练（你执{side_name(turn)}）')

    # ==================================================================
    # 操作
    # ==================================================================
    def _manual(self, fn, *args):
        self.stop_play()
        fn(*args)
        self._refresh()
        try:
            self.focus_set()
        except Exception:
            pass

    def _prev(self):
        if self.practice is not None:
            self._practice_undo()
            return
        self.session.prev_node()

    def _next(self):
        if self.practice is not None:
            return
        self.session.next_node()

    def _goto_start(self):
        if self.practice is not None:
            self._practice_reset()
            return
        self.session.goto_start()

    def _goto_end(self):
        if self.practice is not None:
            return
        self.session.goto_end()

    def _enter_variation(self, vi):
        self.stop_play()
        self.session.enter_variation(vi)
        self._refresh()

    def _exit_variation(self):
        self.stop_play()
        self.session.exit_variation()
        self._refresh()

    def _toggle_play(self):
        if self.practice is not None:
            return
        if self.playing:
            self.stop_play()
            self._refresh()
            return
        if not self.session.can_next():
            self.session.goto_start()
        self.playing = True
        self._play_after = self.after(500, self._tick_play)
        self._refresh()

    def _tick_play(self):
        self._play_after = None
        if not self.playing:
            return
        if self.session.can_next():
            self.session.next_node()
            self._refresh()
            self._play_after = self.after(900, self._tick_play)
        else:
            self.playing = False
            self._refresh()

    def stop_play(self):
        self.playing = False
        if self._play_after is not None:
            try:
                self.after_cancel(self._play_after)
            except Exception:
                pass
            self._play_after = None

    def _practice_intro_message(self, p):
        if p.both_sides:
            return '两边都由你下：红黑双方都由你走，电脑不会自动应手。'
        if p.book_active():
            return '跟谱练习：你走对谱着时电脑按棋谱应手；走出谱外后电脑切换较强 AI。'
        if p.book_ended:
            return '本课棋谱已到结尾，电脑将用较强 AI 应手。'
        return '当前没有可用棋谱，电脑将用较强 AI 应手。'

    def _cancel_practice_after(self):
        if self.practice_after is not None:
            try:
                self.after_cancel(self.practice_after)
            except Exception:
                pass
            self.practice_after = None

    def _practice(self):
        if self.practice is not None:
            self._exit_practice(refresh=True)
            return
        if self.session is None:
            return
        self.stop_play()
        self.practice = LessonPractice(
            self.session.current_fen(),
            book_nodes=self.session.nodes,
            book_idx=self.session.idx,
            book_line_label=self.session.line_label,
            both_sides=bool(self.both_var.get()))
        self.practice_selected = None
        self.practice_thinking = False
        self.practice_hint = None
        self.practice_message = self._practice_intro_message(self.practice)
        self.practice_version += 1
        self.coach.human_sides = ({RED, BLACK} if self.practice.both_sides
                                  else {self.practice.human_side})
        self.coach.on_position_changed()
        self._cancel_practice_after()
        self._reset_practice_chat()
        while not self.practice_queue.empty():
            try:
                self.practice_queue.get_nowait()
            except queue.Empty:
                break
        self._refresh()

    def _exit_practice(self, refresh=True):
        if self.practice is None:
            return False
        self.practice = None
        self.practice_selected = None
        self.practice_thinking = False
        self.practice_hint = None
        self.practice_message = ''
        self.practice_version += 1
        self._cancel_practice_after()
        self._cancel_practice_chat()
        self.canvas.configure(cursor='arrow')
        if refresh:
            self._refresh()
        return True

    def _practice_pace_delay(self):
        return LESSON_PACE_DELAY_MS.get(self.practice_pace_var.get(),
                                         LESSON_PACE_DELAY_MS['慢'])

    def _on_practice_pace_change(self, event=None):
        if self.practice is None:
            return
        self.practice_message = (f'电脑节奏已设为“{self.practice_pace_var.get()}”，'
                                 '下一步生效。')
        self._refresh()

    def _on_practice_both_toggle(self):
        p = self.practice
        if p is None:
            return
        want = bool(self.both_var.get())
        if want == p.both_sides:
            return
        self._cancel_practice_after()
        self._cancel_practice_chat()
        while not self.practice_queue.empty():
            try:
                self.practice_queue.get_nowait()
            except queue.Empty:
                break
        self.practice_thinking = False
        self.practice_version += 1
        p.both_sides = want
        self.practice_selected = None
        self.practice_hint = None
        if want:
            self.coach.human_sides = {RED, BLACK}
            self.practice_message = '已切换为“两边都由我下”：红黑双方都由你走，电脑不会自动应手。'
        else:
            self.coach.human_sides = {p.human_side}
            if p.game.turn != p.human_side and p.game.result() is None:
                self.practice_message = '已切回电脑应手，电脑开始思考…'
            else:
                self.practice_message = '已切回电脑应手，轮到你走棋。'
        self._refresh()
        if not want and p.game.turn != p.human_side and p.game.result() is None:
            self._start_practice_ai()
            self._refresh()

    def _practice_reset(self):
        if self.practice is None:
            return
        self._cancel_practice_after()
        self._cancel_practice_chat()
        self.practice.reset()
        self.practice_selected = None
        self.practice_thinking = False
        self.practice_hint = None
        self.practice_message = self._practice_intro_message(self.practice)
        self.practice_version += 1
        self.coach.human_sides = ({RED, BLACK} if self.practice.both_sides
                                  else {self.practice.human_side})
        self.coach.on_position_changed()

    def _practice_undo(self):
        if self.practice is None:
            return
        self._cancel_practice_after()
        self._cancel_practice_chat()
        if self.practice.undo():
            self.practice_message = '已悔棋，轮到你重新选择。'
        else:
            self.practice_message = '当前还没有可悔的着法。'
        self.practice_selected = None
        self.practice_thinking = False
        self.practice_hint = None
        self.practice_version += 1
        self.coach.on_position_changed()

    def _on_board_click(self, event):
        self.focus_set()
        p = self.practice
        if p is None or self.practice_thinking or p.game.result() is not None:
            return
        if not p.controls(p.game.turn):
            return
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        sq = self.layout.square_at(x, y, flipped=self.flipped, tolerance=0.55)
        if sq is None:
            return
        r, c = sq
        piece = p.game.board[r * 9 + c]
        human_piece = piece != '.' and (piece.isupper() == (p.game.turn == RED))
        if self.practice_selected is None:
            if human_piece:
                self.practice_selected = (r, c)
                self.practice_message = '已选中棋子，请点击目标位置。'
            else:
                self.practice_message = '请先选择你执的一方棋子。'
            self._refresh()
            return
        fr, fc = self.practice_selected
        if (r, c) == (fr, fc):
            self.practice_selected = None
            self.practice_message = '已取消选择。'
            self._refresh()
            return
        if human_piece:
            self.practice_selected = (r, c)
            self.practice_message = '已选中棋子，请点击目标位置。'
            self._refresh()
            return
        mv = (fr, fc, r, c)
        if mv not in p.game.legal_moves():
            self.practice_message = '这步不能走，请重新选择目标。'
            if self.sound is not None:
                self.sound.play('invalid')
            self._refresh()
            return
        self._practice_make_move(mv)
        self._refresh()

    def _practice_make_move(self, mv):
        p = self.practice
        if p is None:
            return
        captured, entry, result = p.play(mv)
        human_move = p.controls(entry['turn'])
        self.practice_selected = None
        self.practice_hint = None
        self.coach.on_position_changed()
        if self.sound is not None:
            if result is not None:
                if result.get('winner') == p.human_side:
                    self.sound.play('win')
                elif result.get('winner') == other(p.human_side):
                    self.sound.play('lose')
                else:
                    self.sound.play('draw')
            elif entry.get('check'):
                self.sound.play('check')
            elif captured != '.':
                self.sound.play('capture')
            else:
                self.sound.play('move')
        if result is not None:
            self.practice_thinking = False
            self.practice_message = f'练习结束：{result["text"]}。可以悔棋、重来或返回讲解。'
        elif p.both_sides:
            if p.last_book_event in ('book', 'variation'):
                self.practice_message = f'你正按棋谱走，轮到{side_name(p.game.turn)}。'
            elif p.last_book_event in ('deviated', 'off_book'):
                self.practice_message = f'已走出棋谱，轮到{side_name(p.game.turn)}。'
            else:
                self.practice_message = f'棋谱已到结尾，轮到{side_name(p.game.turn)}。'
        elif p.game.turn != p.human_side:
            if p.last_book_event in ('deviated', 'off_book'):
                self.practice_message = '你已走出棋谱，电脑切换较强 AI 应手…'
            elif p.book_active():
                self.practice_message = '电脑按棋谱应手…'
            else:
                self.practice_message = '棋谱已到结尾，电脑切换较强 AI 应手…'
            self._start_practice_ai()
        elif human_move:
            self.practice_message = '轮到你走棋。'
        else:
            if p.last_book_event in ('book', 'variation'):
                self.practice_message = '电脑按棋谱应手，轮到你走棋。'
            else:
                self.practice_message = '电脑（较强 AI）已应手，轮到你走棋。'

    def _start_practice_ai(self):
        p = self.practice
        if p is None or p.both_sides:
            return
        token = self.practice_version
        self._cancel_practice_after()
        self.practice_ai_started = time.monotonic()
        delay_ms = self._practice_pace_delay()
        if p.book_active():
            book_mv = p.next_book_move()
            if book_mv is not None:
                self.practice_thinking = True
                self.practice_message = '电脑按棋谱应手…'
                self.practice_after = self.after(
                    delay_ms, lambda: self._finish_practice_ai('book', token, book_mv))
                return
            self.practice_message = '棋谱应手不可用，电脑切换较强 AI 应手…'
        side = p.game.turn
        board = p.game.board[:]
        self.practice_thinking = True
        max_depth, time_limit = PRACTICE_OFFBOOK_SEARCH

        def work():
            try:
                res = ai_engine.search(board, side, max_depth=max_depth, time_limit=time_limit)
                self.practice_queue.put(('ai', token, res.get('move')))
            except (RuntimeError, ValueError) as exc:
                self.practice_queue.put(('error', token, str(exc)))

        threading.Thread(target=work, daemon=True).start()
        self.practice_after = self.after(60, self._poll_practice_ai)

    def _poll_practice_ai(self):
        self.practice_after = None
        if self.practice is None:
            return
        try:
            kind, token, payload = self.practice_queue.get_nowait()
        except queue.Empty:
            self.practice_after = self.after(60, self._poll_practice_ai)
            return
        if token != self.practice_version:
            if self.practice_thinking:
                self.practice_after = self.after(60, self._poll_practice_ai)
            return
        elapsed_ms = (time.monotonic() - (self.practice_ai_started or time.monotonic())) * 1000.0
        remaining = int(self._practice_pace_delay() - elapsed_ms)
        if remaining > 20:
            self.practice_after = self.after(
                remaining, lambda: self._finish_practice_ai(kind, token, payload))
        else:
            self._finish_practice_ai(kind, token, payload)

    def _finish_practice_ai(self, kind, token, payload):
        self.practice_after = None
        if self.practice is None or token != self.practice_version:
            return
        self.practice_thinking = False
        if kind == 'error':
            self.practice_message = f'电脑思考失败：{payload}。可以悔棋或重来。'
        elif payload and payload in self.practice.game.legal_moves():
            self._practice_make_move(payload)
        else:
            self.practice_message = '电脑没有找到合适着法。'
        self._refresh()

    def _refresh_practice(self):
        p = self.practice
        s = self.session
        if p is None or s is None:
            return
        self._set_practice_layout(True)
        if self.btn_play.winfo_manager():
            self.btn_play.pack_forget()
        if self.shortcut_lbl.winfo_manager():
            self.shortcut_lbl.pack_forget()
        if not self.practice_pace_lbl.winfo_manager():
            self.practice_pace_lbl.pack(side='left', padx=(0, 2))
        if not self.practice_pace_box.winfo_manager():
            self.practice_pace_box.pack(side='left', padx=(0, 6))
        if not self.both_chk.winfo_manager():
            self.both_chk.pack(side='left', padx=2)
        if bool(self.both_var.get()) != p.both_sides:
            self.both_var.set(p.both_sides)
        self._redraw()
        lesson = s.lesson
        game = p.game
        self.eval_display.update(game.board, game.turn, game.result())
        hist = game.history
        self.title_lbl.config(text=lesson['title'])
        self.source_lbl.config(text=f"{lesson['source']}  ·  {lesson['category']}  ·  {lesson['type']}")
        quote, source = CHESS_SAYINGS[self.current_index % len(CHESS_SAYINGS)]
        self.saying_lbl.config(text=f'棋谚 · {quote} —— {source}')
        if p.both_sides:
            mode = '两边都由我下'
            policy = '当前：红黑双方都由你走，电脑不自动应手。'
        elif p.book_active():
            mode = '跟谱中'
            policy = '电脑策略：跟谱应手；你走出谱外后切换较强 AI。'
        elif p.off_book:
            mode = '已脱谱'
            policy = '电脑策略：已切换较强 AI 应手。'
        else:
            mode = '棋谱已到结尾'
            policy = '电脑策略：已切换较强 AI 应手。'
        if p.both_sides:
            label = f'课堂练习  ·  {lesson["type"]}  ·  {mode}  ·  第 {len(hist)} 步'
        else:
            label = (f'课堂练习  ·  {lesson["type"]}  ·  {mode}  ·  第 {len(hist)} 步  ·  '
                     f'你执{side_name(p.human_side)}')
        self.line_label.config(text=label)
        result = game.result()
        if result is not None:
            header = f'练习结束 · {result["text"]}'
        elif self.practice_thinking:
            if p.book_active() and p.last_book_event in ('book', 'variation'):
                header = '电脑按棋谱应手…'
            else:
                header = '电脑（较强 AI）思考中…'
        elif p.both_sides:
            header = f'轮到{side_name(game.turn)}（你走）'
        else:
            header = f'轮到{side_name(game.turn)}（{"你" if game.turn == p.human_side else "电脑"}）走棋'
        self.move_header.config(text=header)
        if p.both_sides:
            intro = '从当前讲解局面开始，红黑双方都由你走，电脑不自动应手。'
        else:
            intro = (f'从当前讲解局面开始，你执{side_name(p.human_side)}，'
                     f'电脑执{side_name(other(p.human_side))}。')
        lines = ['【课堂练习】', intro, policy,
                 '点棋盘选子，再点目标位置落子；原课程进度会保留。']
        if hist:
            last = hist[-1]
            cap = f'（吃{DISPLAY[last["captured"]]}）' if last['captured'] != '.' else ''
            chk = '，将军' if last.get('check') else ''
            lines.append(f'\n上一着：{side_name(last["turn"])} {last["notation"]}{cap}{chk}')
        if self.practice_message:
            lines.append('\n' + self.practice_message)
        self._set_text(self.comment_text, '\n'.join(lines))
        for w in self.var_frame.winfo_children():
            w.destroy()
        self._set_text(self.record_text, p.record_lines() or '（尚未走子）')
        self.record_text.see('end')
        self.canvas.configure(cursor='hand2')
        self.btn_start.config(text='↺ 重来', state='normal')
        self.btn_prev.config(text='◀ 悔棋', state='normal' if hist else 'disabled')
        self.btn_next.config(text='下一步 ▶', state='disabled')
        self.btn_end.config(text='终局 ⏭', state='disabled')
        self.btn_play.config(text='▶ 自动播放', state='disabled')
        self.btn_practice.config(text='↩ 返回讲解')
        self.practice_note.config(text='练习中：可勾选“两边都由我下”自己走红黑双方；否则走对谱着时电脑按棋谱应手，走出谱外后切换较强 AI。')

    def _home(self):
        self._exit_practice(refresh=False)
        self.stop_play()
        if self.on_home is not None:
            self.on_home()

    def on_show(self):
        """主窗口切到本视图时调用：重绘并取得键盘焦点。"""
        self._refresh()
        try:
            self.focus_set()
        except Exception:
            pass

    def on_hide(self):
        """主窗口离开本视图时调用：停止自动播放并退出练习。"""
        self._exit_practice(refresh=False)
        self.eval_display.close()
        self.stop_play()
        try:
            self.list_canvas.unbind_all('<MouseWheel>')
        except Exception:
            pass

    # ==================================================================
    # 棋盘绘制（与主界面同一套画法）
    # ==================================================================
    def _pt(self, r, c):
        return self.layout.point(r, c, self.flipped)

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
        marks = [(2, 1), (2, 7), (7, 1), (7, 7), (3, 0), (3, 2), (3, 4), (3, 6), (3, 8),
                 (6, 0), (6, 2), (6, 4), (6, 6), (6, 8)]
        d, ln = cell * 0.10, cell * 0.12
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

    def _draw_piece(self, cv, x, y, p):
        cv.create_image(x, y, image=self.piece_images.get(p, self.layout.piece_diameter))

    def _redraw(self):
        cv = self.canvas
        cv.delete('all')
        self._draw_board(cv)
        s = self.session
        if s is None:
            return
        L = self.layout
        R = L.piece_radius
        scale = L.scale
        game = self.practice.game if self.practice is not None else s.game
        hist = game.history
        last = hist[-1]['move'] if hist else None
        if last is not None:
            fr, fc, tr, tc = last
            pad = R + 4 * scale
            dash = (max(2, int(round(4 * scale))), max(2, int(round(3 * scale))))
            for (r, c) in ((fr, fc), (tr, tc)):
                x, y = self._pt(r, c)
                cv.create_rectangle(x - pad, y - pad, x + pad, y + pad,
                                    outline='#A9824F', width=max(2, int(round(2 * scale))), dash=dash)
        for idx, p in enumerate(game.board):
            if p == '.':
                continue
            r, c = divmod(idx, 9)
            x, y = self._pt(r, c)
            self._draw_piece(cv, x, y, p)
        if self.practice is not None:
            if self.practice_selected is not None:
                r, c = self.practice_selected
                x, y = self._pt(r, c)
                pad = R + 4 * scale
                cv.create_oval(x - pad, y - pad, x + pad, y + pad,
                               outline='#2F8F78', width=max(2, int(round(3 * scale))))
                fr, fc = self.practice_selected
                for mv in game.legal_moves():
                    if mv[0] != fr or mv[1] != fc:
                        continue
                    tx, ty = self._pt(mv[2], mv[3])
                    capture = game.board[mv[2] * 9 + mv[3]] != '.'
                    radius = max(4.0, L.cell * (0.135 if capture else 0.10))
                    cv.create_oval(tx - radius, ty - radius, tx + radius, ty + radius,
                                   fill='#C84B3D' if capture else '#2E8B6E',
                                   outline='#FFFFFF', width=max(1, int(round(scale))))
            hint = self.practice_hint
            if hint is not None:
                mv, kind = hint
                if mv in game.legal_moves():
                    fr, fc, tr, tc = mv
                    x1, y1 = self._pt(fr, fc)
                    x2, y2 = self._pt(tr, tc)
                    dx, dy = x2 - x1, y2 - y1
                    dist = math.hypot(dx, dy) or 1.0
                    ux, uy = dx / dist, dy / dist
                    sx, sy = x1 + ux * (R - 3 * scale), y1 + uy * (R - 3 * scale)
                    ex, ey = x2 - ux * (R + 2 * scale), y2 - uy * (R + 2 * scale)
                    col = '#D9772F' if kind == 'proposal' else '#23856F'
                    dash = ((max(2, int(round(6 * scale))), max(2, int(round(4 * scale))))
                            if kind == 'proposal' else ())
                    arrowshape = (max(8, int(round(14 * scale))), max(10, int(round(18 * scale))),
                                  max(4, int(round(8 * scale))))
                    cv.create_line(sx, sy, ex, ey, fill=col, width=max(2, int(round(3 * scale))),
                                   arrow=tk.LAST, arrowshape=arrowshape, dash=dash, capstyle=tk.ROUND)
                    pad = R + 4 * scale
                    cv.create_oval(x2 - pad, y2 - pad, x2 + pad, y2 + pad,
                                   outline=col, width=max(2, int(round(2 * scale))), dash=dash)
            return
        if last is not None and s.idx > 0:
            fr, fc, tr, tc = last
            x1, y1 = self._pt(fr, fc)
            x2, y2 = self._pt(tr, tc)
            dx, dy = x2 - x1, y2 - y1
            dist = math.hypot(dx, dy) or 1.0
            ux, uy = dx / dist, dy / dist
            sx, sy = x1 + ux * (R - 3 * scale), y1 + uy * (R - 3 * scale)
            ex, ey = x2 - ux * (R + 2 * scale), y2 - uy * (R + 2 * scale)
            arrowshape = (max(8, int(round(14 * scale))), max(10, int(round(18 * scale))),
                          max(4, int(round(8 * scale))))
            cv.create_line(sx, sy, ex, ey, fill='#23856F', width=max(2, int(round(3 * scale))),
                           arrow=tk.LAST, arrowshape=arrowshape, capstyle=tk.ROUND)
            pad = R + 4 * scale
            cv.create_oval(x2 - pad, y2 - pad, x2 + pad, y2 + pad,
                           outline='#23856F', width=max(2, int(round(2 * scale))))
