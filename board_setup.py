# -*- coding: utf-8 -*-
"""摆棋对话框：选择棋子后点击棋盘布置局面，返回 FEN。"""

import tkinter as tk
from tkinter import ttk, messagebox

from board_layout import BoardLayout
from rules import START_FEN, RED, BLACK, parse_fen, to_fen

C_BG_DARK = '#F2F6F1'
C_PANEL = '#FFFFFF'
C_BOARD = '#F1D6A0'
C_BOARD_BORDER = '#9B7B55'
C_LINE = '#8B6C49'
C_TEXT = '#263B34'
C_MUTED = '#6E8178'
C_BORDER = '#C8DDD5'
C_SOFT = '#E8F3EE'
C_ACCENT = '#2F7D6A'

RED_PIECES = [('K', '帥'), ('A', '仕'), ('B', '相'), ('N', '馬'), ('R', '車'), ('C', '炮'), ('P', '兵')]
BLACK_PIECES = [('k', '將'), ('a', '士'), ('b', '象'), ('n', '馬'), ('r', '車'), ('c', '砲'), ('p', '卒')]


class BoardSetupDialog(tk.Toplevel):
    def __init__(self, parent, piece_images, ui_font, piece_font, fen, title='摆棋'):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=C_BG_DARK)
        self.resizable(False, False)
        self.transient(parent)
        self.piece_images = piece_images
        self.ui_font = ui_font
        self.piece_font = piece_font
        self.board, self.turn = parse_fen(fen)
        self.tool = None
        self.result_fen = None
        self._palette_buttons = {}

        frame = tk.Frame(self, bg=C_BG_DARK)
        frame.pack(fill='both', expand=True, padx=12, pady=12)

        board_wrap = tk.Frame(frame, bg=C_PANEL, highlightbackground=C_BORDER, highlightthickness=1)
        board_wrap.pack(side='left', fill='both')
        self.layout = BoardLayout(496, 536)
        self.canvas = tk.Canvas(board_wrap, width=496, height=536, bg=C_BOARD,
                                highlightthickness=0, cursor='hand2')
        self.canvas.pack(padx=8, pady=8)
        self.canvas.bind('<Button-1>', self._on_click)
        self.canvas.bind('<Button-3>', self._on_right_click)

        panel = tk.Frame(frame, bg=C_PANEL, highlightbackground=C_BORDER, highlightthickness=1,
                         width=356)
        panel.pack(side='left', fill='both', padx=(12, 0))
        panel.pack_propagate(False)

        tk.Label(panel, text='摆棋', font=(ui_font, 13, 'bold'), bg=C_PANEL,
                 fg=C_TEXT, anchor='w', padx=12, pady=8).pack(fill='x')
        tk.Label(panel, text='先在下面选择棋子，再点左侧棋盘放置。\n右键点击棋盘上的棋子可以删除。',
                 font=(ui_font, 8), bg=C_PANEL, fg=C_MUTED, justify='left',
                 anchor='w', wraplength=320, padx=12).pack(fill='x')

        palette = tk.Frame(panel, bg=C_PANEL)
        palette.pack(fill='x', padx=10, pady=(10, 0))
        for row_idx, pieces in enumerate((RED_PIECES, BLACK_PIECES)):
            row = tk.Frame(palette, bg=C_PANEL)
            row.pack(fill='x', pady=2)
            for piece, _label in pieces:
                b = tk.Button(row, image=piece_images.get(piece, 40), relief='flat', bd=1,
                              bg=C_PANEL, activebackground=C_SOFT, cursor='hand2',
                              takefocus=0, command=lambda p=piece: self._select_tool(p))
                b.pack(side='left', padx=1)
                self._palette_buttons[piece] = b

        tools = tk.Frame(panel, bg=C_PANEL)
        tools.pack(fill='x', padx=12, pady=(8, 0))
        self.erase_btn = tk.Button(tools, text='删除棋子', font=(ui_font, 9), relief='flat',
                                   bg=C_SOFT, fg='#225E50', activebackground='#D4E8E0',
                                   cursor='hand2', takefocus=0, command=lambda: self._select_tool('erase'))
        self.erase_btn.pack(side='left', padx=(0, 4))
        ttk.Button(tools, text='清空棋盘', width=8, command=self._clear).pack(side='left', padx=2)
        ttk.Button(tools, text='初始局面', width=8, command=self._initial).pack(side='left', padx=2)

        turn_frame = tk.Frame(panel, bg=C_PANEL)
        turn_frame.pack(fill='x', padx=12, pady=(12, 0))
        tk.Label(turn_frame, text='轮到谁走：', font=(ui_font, 9), bg=C_PANEL, fg=C_TEXT).pack(side='left')
        self.turn_var = tk.StringVar(value='r' if self.turn == RED else 'b')
        for text, value in (('红方先走', 'r'), ('黑方先走', 'b')):
            tk.Radiobutton(turn_frame, text=text, value=value, variable=self.turn_var,
                           font=(ui_font, 9), bg=C_PANEL, fg=C_TEXT, activebackground=C_PANEL,
                           selectcolor='#F2FAF6', highlightthickness=0, bd=0,
                           takefocus=0).pack(side='left', padx=(6, 0))

        self.msg_lbl = tk.Label(panel, text='请选择一个棋子开始摆棋。', font=(ui_font, 8),
                                bg=C_PANEL, fg=C_MUTED, anchor='w', justify='left',
                                wraplength=320, padx=12, pady=8)
        self.msg_lbl.pack(fill='x', pady=(8, 0))

        btns = tk.Frame(panel, bg=C_PANEL)
        btns.pack(side='bottom', fill='x', padx=12, pady=12)
        ttk.Button(btns, text='完成摆棋', width=10, command=self._finish).pack(side='left', expand=True, fill='x', padx=(0, 4))
        ttk.Button(btns, text='取消', width=8, command=self._cancel).pack(side='left', expand=True, fill='x')

        self._redraw()
        self.protocol('WM_DELETE_WINDOW', self._cancel)
        self.update_idletasks()
        try:
            x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
            y = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 3
            self.geometry(f'+{max(0, x)}+{max(0, y)}')
        except Exception:
            pass
        self.grab_set()
        self.focus_set()

    def _set_msg(self, text, warn=False):
        self.msg_lbl.configure(text=text, fg='#B23A32' if warn else C_MUTED)

    def _select_tool(self, tool):
        self.tool = None if self.tool == tool else tool
        for piece, button in self._palette_buttons.items():
            if piece == self.tool:
                button.configure(bg='#DCEEE7', relief='solid', bd=2)
            else:
                button.configure(bg=C_PANEL, relief='flat', bd=1)
        if self.tool == 'erase':
            self.erase_btn.configure(bg='#DCEEE7', relief='solid')
        else:
            self.erase_btn.configure(bg=C_SOFT, relief='flat')
        if self.tool is None:
            self._set_msg('请选择一个棋子开始摆棋。')
        elif self.tool == 'erase':
            self._set_msg('点击棋盘上的棋子可删除。')
        else:
            self._set_msg('点击棋盘空位放置棋子；点击已有棋子会替换。')

    def _clear(self):
        self.board = ['.'] * 90
        self._set_msg('棋盘已清空，请重新放置帅和将。')
        self._redraw()

    def _initial(self):
        self.board, self.turn = parse_fen(START_FEN)
        self.turn_var.set('r' if self.turn == RED else 'b')
        self._set_msg('已恢复标准初始局面。')
        self._redraw()

    def _square_at(self, event):
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        return self.layout.square_at(x, y, flipped=False, tolerance=0.55)

    def _on_click(self, event):
        sq = self._square_at(event)
        if sq is None:
            return
        if self.tool is None:
            self._set_msg('请先在右侧选择一个棋子。', warn=True)
            return
        r, c = sq
        idx = r * 9 + c
        if self.tool == 'erase':
            self.board[idx] = '.'
        else:
            if self.tool in ('K', 'k') and self.tool in self.board:
                self.board[self.board.index(self.tool)] = '.'
            self.board[idx] = self.tool
        self._redraw()

    def _on_right_click(self, event):
        sq = self._square_at(event)
        if sq is None:
            return
        r, c = sq
        self.board[r * 9 + c] = '.'
        self._redraw()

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

    def _redraw(self):
        cv = self.canvas
        cv.delete('all')
        self._draw_board(cv)
        L = self.layout
        for idx, p in enumerate(self.board):
            if p == '.':
                continue
            r, c = divmod(idx, 9)
            x, y = L.display_point(r, c)
            cv.create_image(x, y, image=self.piece_images.get(p, L.piece_diameter))

    def _finish(self):
        if self.board.count('K') != 1 or self.board.count('k') != 1:
            self._set_msg('棋盘上需要且只能有一个红帅和一个黑将。', warn=True)
            return
        turn = RED if self.turn_var.get() == 'r' else BLACK
        self.result_fen = to_fen(self.board, turn)
        self.destroy()

    def _cancel(self):
        self.result_fen = None
        self.destroy()


def open_board_setup(parent, piece_images, ui_font, piece_font, fen, title='摆棋'):
    dlg = BoardSetupDialog(parent, piece_images, ui_font, piece_font, fen, title=title)
    parent.wait_window(dlg)
    return dlg.result_fen
