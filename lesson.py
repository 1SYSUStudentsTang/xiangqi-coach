# -*- coding: utf-8 -*-
"""棋谱学堂：课程重放会话（LessonSession）与学习视图（LessonView）。

- LessonSession 为纯逻辑，可在无界面环境下做测试；
- LessonView 是嵌入主窗口的 Tkinter 视图：左侧课程目录、中间棋盘、右侧讲解/变式/控制；
- 支持上一步/下一步/自动播放、进入变式与返回主线、从当前局面回对弈界面和电脑练、返回首页。
"""

import math
import tkinter as tk
from tkinter import ttk, font as tkfont

from game import Game
from rules import (RED, BLACK, DISPLAY, find_moves_by_notation,
                   move_to_notation, side_name)
from lesson_data import LESSONS, CATEGORY_ORDER

# 与主界面一致的棋盘视觉参数
C_BG_DARK = '#241E18'
C_FRAME = '#33291F'
C_BOARD = '#EACB93'
C_BOARD_BORDER = '#7A5630'
C_LINE = '#6E4B28'
C_PIECE_FACE = '#FAF1DC'
C_RED = '#B02A1E'
C_BLACK = '#20242B'
C_PANEL = '#FBF6EC'
C_TEXT = '#2B2620'
MARGIN_X = 40
MARGIN_Y = 34
CELL = 52
R_PIECE = 22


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


class LessonView(tk.Frame):
    """棋谱学堂视图（嵌入主窗口）。

    on_play(fen, title)：点击“用当前局面和电脑练”时回调主程序；
    on_home()：点击“返回首页”时回调主程序。
    """

    def __init__(self, parent, on_play=None, on_home=None, lessons=None, start_index=0):
        super().__init__(parent, bg=C_BG_DARK)
        self.on_play = on_play
        self.on_home = on_home
        self.lessons = lessons or LESSONS
        self.ui_font = _pick_font(self, ['微软雅黑', 'Microsoft YaHei', '黑体', 'SimHei'])
        self.piece_font = _pick_font(self, ['楷体', 'KaiTi', '华文楷体', '微软雅黑'])
        self.session = None
        self._play_after = None
        self.playing = False
        self.lesson_buttons = []
        self.current_index = 0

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
        frame.columnconfigure(1, weight=0)
        frame.columnconfigure(2, weight=1)
        frame.rowconfigure(0, weight=1)

        # ---------------- 左：课程目录 ----------------
        left = tk.Frame(frame, bg=C_PANEL, highlightbackground='#5A4632', highlightthickness=1, width=198)
        left.grid(row=0, column=0, sticky='ns', padx=(0, 10))
        left.pack_propagate(False)
        tk.Label(left, text='课程目录', font=(self.ui_font, 12, 'bold'), bg='#3E3125',
                 fg='#F7E7C6', anchor='w', padx=12, pady=8).pack(fill='x')
        if self.on_home is not None:
            ttk.Button(left, text='⌂ 返回首页', command=self._home, takefocus=0).pack(
                fill='x', padx=8, pady=(8, 0))
        tk.Label(left, text='← → 上一步 / 下一步\n空格 自动播放 / 暂停\nHome / End 回起点 / 到结尾',
                 font=(self.ui_font, 8), bg=C_PANEL, fg='#94846E', justify='left').pack(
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

        for cat in CATEGORY_ORDER:
            items = [(i, l) for i, l in enumerate(self.lessons) if l['category'] == cat]
            if not items:
                continue
            tk.Label(self.list_frame, text=f'{cat}（{len(items)}）', font=(self.ui_font, 9, 'bold'),
                     bg=C_PANEL, fg='#8A6A3B', anchor='w').pack(fill='x', pady=(6, 2))
            for i, l in items:
                b = tk.Button(self.list_frame, text=l['title'], font=(self.ui_font, 9), anchor='w',
                              justify='left', wraplength=144, relief='flat', bd=0, bg=C_PANEL,
                              activebackground='#EFE4CF', fg='#2B2620', cursor='hand2',
                              padx=5, pady=4, takefocus=0,
                              command=lambda idx=i: self.load_lesson(idx))
                b.pack(fill='x', pady=1)
                self.lesson_buttons.append((i, b))

        # ---------------- 中：棋盘 ----------------
        mid = tk.Frame(frame, bg=C_FRAME, highlightbackground='#5A4632', highlightthickness=1)
        mid.grid(row=0, column=1, sticky='ns')
        cw = MARGIN_X * 2 + 8 * CELL
        ch = MARGIN_Y * 2 + 9 * CELL
        self.canvas = tk.Canvas(mid, width=cw, height=ch, bg=C_BOARD, highlightthickness=0, cursor='arrow')
        self.canvas.pack(padx=10, pady=(10, 4))
        self.canvas.bind('<Button-1>', lambda e: self.focus_set())
        self.line_label = tk.Label(mid, text='', font=(self.ui_font, 9), bg=C_FRAME,
                                   fg='#E8D5AE', anchor='w', padx=12, pady=6)
        self.line_label.pack(fill='x')

        # ---------------- 右：讲解 / 变式 / 控制 ----------------
        right = tk.Frame(frame, bg=C_PANEL, highlightbackground='#5A4632', highlightthickness=1)
        right.grid(row=0, column=2, sticky='nsew', padx=(10, 0))
        right.columnconfigure(0, weight=1)
        right.rowconfigure(3, weight=1)

        self.title_lbl = tk.Label(right, text='', font=(self.ui_font, 12, 'bold'), bg=C_PANEL,
                                  fg=C_TEXT, anchor='w', justify='left', wraplength=360, padx=12, pady=0)
        self.title_lbl.grid(row=0, column=0, sticky='ew', pady=(10, 0))
        self.source_lbl = tk.Label(right, text='', font=(self.ui_font, 8), bg=C_PANEL,
                                   fg='#8A7B66', anchor='w', justify='left', wraplength=360, padx=12, pady=0)
        self.source_lbl.grid(row=1, column=0, sticky='ew', pady=(2, 4))
        self.move_header = tk.Label(right, text='', font=(self.ui_font, 10, 'bold'), bg='#F0E9D8',
                                    fg='#1B3A6B', anchor='w', justify='left', wraplength=360, padx=10, pady=5)
        self.move_header.grid(row=2, column=0, sticky='ew', padx=12, pady=(0, 4))

        self.comment_text = tk.Text(right, wrap='word', font=(self.ui_font, 10), bg='#FFFDF8', fg=C_TEXT,
                                    relief='flat', padx=10, pady=8, spacing1=2, spacing3=4, height=8, width=34,
                                    highlightthickness=1, highlightbackground='#D8CBB4',
                                    state='disabled', cursor='arrow')
        self.comment_text.grid(row=3, column=0, sticky='nsew', padx=12, pady=(0, 4))

        self.var_frame = tk.Frame(right, bg=C_PANEL)
        self.var_frame.grid(row=4, column=0, sticky='ew', padx=12, pady=(2, 4))

        ctrl = tk.Frame(right, bg=C_PANEL)
        ctrl.grid(row=5, column=0, sticky='ew', padx=12, pady=(2, 4))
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
        tk.Label(crow2, text='（空格键）', font=(self.ui_font, 8), bg=C_PANEL, fg='#94846E').pack(side='left', padx=4)

        tk.Label(right, text='着法记录', font=(self.ui_font, 8), bg=C_PANEL, fg='#8A7B66', anchor='w').grid(
            row=6, column=0, sticky='w', padx=12)
        self.record_text = tk.Text(right, wrap='none', font=(self.ui_font, 9), bg='#FFFDF8', fg='#3B3328',
                                   relief='flat', padx=10, pady=6, height=7, width=34, highlightthickness=1,
                                   highlightbackground='#D8CBB4', state='disabled', cursor='arrow')
        self.record_text.grid(row=7, column=0, sticky='ew', padx=12, pady=(2, 6))

        self.btn_practice = ttk.Button(right, text='用当前局面和电脑练', command=self._practice, takefocus=0)
        self.btn_practice.grid(row=8, column=0, sticky='ew', padx=12, pady=(0, 4))
        tk.Label(right, text='在任意一步（主线或变式）点此按钮，把当前局面带回主界面和电脑下。',
                 font=(self.ui_font, 8), bg=C_PANEL, fg='#94846E', anchor='w', justify='left',
                 wraplength=370).grid(row=9, column=0, sticky='w', padx=12, pady=(0, 8))

    def _on_list_wheel(self, event):
        try:
            self.list_canvas.yview_scroll(int(-1 * (event.delta / 120)), 'units')
        except Exception:
            pass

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
    def load_lesson(self, index):
        self.stop_play()
        self.current_index = index
        self.session = LessonSession(self.lessons[index])
        for i, b in self.lesson_buttons:
            if i == index:
                b.configure(bg='#E8D9B8', fg='#5A2D0C', font=(self.ui_font, 9, 'bold'))
            else:
                b.configure(bg=C_PANEL, fg='#2B2620', font=(self.ui_font, 9))
        self._refresh()
        self._ensure_lesson_visible(index)

    @staticmethod
    def _set_text(widget, text):
        widget.configure(state='normal')
        widget.delete('1.0', 'end')
        widget.insert('1.0', text)
        widget.configure(state='disabled')

    def _refresh(self):
        s = self.session
        if s is None:
            return
        lesson = s.lesson
        self._redraw()
        prefix = '变式' if s.is_variation() else '主线'
        self.line_label.config(text=f'{s.line_label}  ·  第 {s.idx}/{s.total()} 步')
        self.title_lbl.config(text=lesson['title'])
        self.source_lbl.config(text=f"{lesson['source']}  ·  {lesson['category']}")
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
                     bg=C_PANEL, fg='#8A7B66', anchor='w').pack(fill='x')
            for vi, v in enumerate(vs):
                b = tk.Button(self.var_frame, text=v['name'], font=(self.ui_font, 9), bg='#E8F0FE',
                              fg='#1A3D7C', activebackground='#D6E4FF', relief='groove', bd=1,
                              wraplength=360, justify='left', anchor='w', cursor='hand2', takefocus=0,
                              padx=6, pady=4, command=lambda i=vi: self._enter_variation(i))
                b.pack(fill='x', pady=1)
        elif not s.is_variation():
            tk.Label(self.var_frame, text='（当前无变式，继续走主线即可）', font=(self.ui_font, 8),
                     bg=C_PANEL, fg='#94846E', anchor='w').pack(fill='x')

        self._set_text(self.record_text, s.record_lines())
        self.record_text.see('end')

        self.btn_start.config(state='normal' if (s.idx > 0 or s.frames) else 'disabled')
        self.btn_prev.config(state='normal' if s.can_prev() else 'disabled')
        self.btn_next.config(state='normal' if s.can_next() else 'disabled')
        self.btn_end.config(state='normal' if s.can_next() else 'disabled')
        self.btn_play.config(text='⏸ 暂停' if self.playing else '▶ 自动播放')
        turn = s.game.turn
        self.btn_practice.config(text=f'用当前局面和电脑练（你执{side_name(turn)}）')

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
        self.session.prev_node()

    def _next(self):
        self.session.next_node()

    def _goto_start(self):
        self.session.goto_start()

    def _goto_end(self):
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

    def _practice(self):
        if self.on_play is not None and self.session is not None:
            self.stop_play()
            self.on_play(self.session.current_fen(), self.session.lesson['title'])

    def _home(self):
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
        """主窗口离开本视图时调用：停止自动播放。"""
        self.stop_play()
        try:
            self.list_canvas.unbind_all('<MouseWheel>')
        except Exception:
            pass

    # ==================================================================
    # 棋盘绘制（与主界面同一套画法）
    # ==================================================================
    def _pt(self, r, c):
        return MARGIN_X + c * CELL, MARGIN_Y + r * CELL

    def _draw_board(self, cv):
        x0, y0 = MARGIN_X, MARGIN_Y
        x1, y1 = x0 + 8 * CELL, y0 + 9 * CELL
        cv.create_rectangle(x0 - 22, y0 - 22, x1 + 22, y1 + 22, outline=C_BOARD_BORDER, width=3)
        cv.create_rectangle(x0 - 15, y0 - 15, x1 + 15, y1 + 15, outline=C_BOARD_BORDER, width=1)
        for r in range(10):
            cv.create_line(x0, y0 + r * CELL, x1, y0 + r * CELL, fill=C_LINE,
                           width=2 if r in (0, 9) else 1)
        for c in range(9):
            if c in (0, 8):
                cv.create_line(x0 + c * CELL, y0, x0 + c * CELL, y1, fill=C_LINE, width=2)
            else:
                cv.create_line(x0 + c * CELL, y0, x0 + c * CELL, y0 + 4 * CELL, fill=C_LINE, width=1)
                cv.create_line(x0 + c * CELL, y0 + 5 * CELL, x0 + c * CELL, y1, fill=C_LINE, width=1)
        for (ra, ca, rb, cb) in ((0, 3, 2, 5), (0, 5, 2, 3), (7, 3, 9, 5), (7, 5, 9, 3)):
            cv.create_line(x0 + ca * CELL, y0 + ra * CELL, x0 + cb * CELL, y0 + rb * CELL,
                           fill=C_LINE, width=1)
        cv.create_text(x0 + 2 * CELL, y0 + 4.5 * CELL, text='楚  河', fill='#8C5A2B',
                       font=(self.piece_font, 21, 'bold'))
        cv.create_text(x0 + 6 * CELL, y0 + 4.5 * CELL, text='汉  界', fill='#8C5A2B',
                       font=(self.piece_font, 21, 'bold'))
        marks = [(2, 1), (2, 7), (7, 1), (7, 7), (3, 0), (3, 2), (3, 4), (3, 6), (3, 8),
                 (6, 0), (6, 2), (6, 4), (6, 6), (6, 8)]
        d, ln = 5, 6
        for (r, c) in marks:
            x, y = x0 + c * CELL, y0 + r * CELL
            for sx in (-1, 1):
                for sy in (-1, 1):
                    if (c == 0 and sx < 0) or (c == 8 and sx > 0):
                        continue
                    cv.create_line(x + sx * d, y + sy * d, x + sx * (d + ln), y + sy * d, fill=C_LINE, width=1)
                    cv.create_line(x + sx * d, y + sy * d, x + sx * d, y + sy * (d + ln), fill=C_LINE, width=1)

    def _draw_piece(self, cv, x, y, p):
        color = C_RED if p.isupper() else C_BLACK
        cv.create_oval(x - R_PIECE + 2, y - R_PIECE + 3, x + R_PIECE + 2, y + R_PIECE + 3,
                       fill='#B8935A', outline='')
        cv.create_oval(x - R_PIECE, y - R_PIECE, x + R_PIECE, y + R_PIECE,
                       fill=C_PIECE_FACE, outline='#7A5A36', width=2)
        cv.create_oval(x - R_PIECE + 4, y - R_PIECE + 4, x + R_PIECE - 4, y + R_PIECE - 4,
                       outline=color, width=1)
        cv.create_text(x, y, text=DISPLAY[p], fill=color, font=(self.piece_font, 19, 'bold'))

    def _redraw(self):
        cv = self.canvas
        cv.delete('all')
        self._draw_board(cv)
        s = self.session
        if s is None:
            return
        game = s.game
        hist = game.history
        last = hist[-1]['move'] if hist else None
        if last is not None:
            fr, fc, tr, tc = last
            for (r, c) in ((fr, fc), (tr, tc)):
                x, y = self._pt(r, c)
                cv.create_rectangle(x - R_PIECE - 4, y - R_PIECE - 4, x + R_PIECE + 4, y + R_PIECE + 4,
                                    outline='#A1662F', width=2, dash=(4, 3))
        for idx, p in enumerate(game.board):
            if p == '.':
                continue
            r, c = divmod(idx, 9)
            x, y = self._pt(r, c)
            self._draw_piece(cv, x, y, p)
        if last is not None and s.idx > 0:
            fr, fc, tr, tc = last
            x1, y1 = self._pt(fr, fc)
            x2, y2 = self._pt(tr, tc)
            dx, dy = x2 - x1, y2 - y1
            dist = math.hypot(dx, dy) or 1.0
            ux, uy = dx / dist, dy / dist
            sx, sy = x1 + ux * (R_PIECE - 3), y1 + uy * (R_PIECE - 3)
            ex, ey = x2 - ux * (R_PIECE + 2), y2 - uy * (R_PIECE + 2)
            cv.create_line(sx, sy, ex, ey, fill='#1E88E5', width=3, arrow=tk.LAST,
                           arrowshape=(14, 18, 8), capstyle=tk.ROUND)
            cv.create_oval(x2 - R_PIECE - 4, y2 - R_PIECE - 4, x2 + R_PIECE + 4, y2 + R_PIECE + 4,
                           outline='#1E88E5', width=2)
