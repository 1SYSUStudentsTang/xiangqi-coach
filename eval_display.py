# -*- coding: utf-8 -*-
"""局面优劣势显示组件：静态评估立即显示，Pikafish 后台更新。"""

import queue
import threading
import tkinter as tk

import engine
import ai_engine
from rules import RED, BLACK


class EvalBar(tk.Frame):
    def __init__(self, parent, ui_font, bg='#FFFFFF', width=140, height=14):
        super().__init__(parent, bg=bg)
        self.width = width
        self.height = height
        self.canvas = tk.Canvas(self, width=width, height=height, bg='#EDF4F1',
                                highlightthickness=0, bd=0)
        self.canvas.pack(side='left')
        self.label = tk.Label(self, text='优劣势：均势', font=(ui_font, 8),
                              bg=bg, fg='#40695D', anchor='w', padx=6)
        self.label.pack(side='left')
        self.score = 0.0
        self._draw()

    def set_eval(self, score):
        self.score = float(score)
        if abs(self.score) >= engine.MATE_THRESHOLD:
            text = '优劣势：红方胜势' if self.score > 0 else '优劣势：黑方胜势'
            color = '#B23A32' if self.score > 0 else '#2D3A36'
        else:
            val = self.score / 100.0
            if abs(val) < 0.15:
                text, color = '优劣势：均势', '#40695D'
            elif val > 0:
                text, color = f'优劣势：红方 +{val:.1f}', '#B23A32'
            else:
                text, color = f'优劣势：黑方 {val:.1f}', '#2D3A36'
        self.label.configure(text=text, fg=color)
        self._draw()

    def _draw(self):
        cv = self.canvas
        cv.delete('all')
        w, h = self.width, self.height
        mid = w / 2.0
        cv.create_rectangle(0, 0, w, h, fill='#EDF4F1', outline='#CFE0D9')
        cv.create_line(mid, 0, mid, h, fill='#9BB5AA')
        frac = min(1.0, abs(self.score) / 800.0) * (mid - 2.0)
        if self.score > 0:
            cv.create_rectangle(mid - frac, 2, mid, h - 2, fill='#D9534F', outline='')
        elif self.score < 0:
            cv.create_rectangle(mid, 2, mid + frac, h - 2, fill='#3C4A46', outline='')


class EvalDisplay:
    def __init__(self, widget, root):
        self.widget = widget
        self.root = root
        self.version = 0
        self.pending = 0
        self.queue = queue.Queue()
        self.after_id = None
        self.last_key = None

    def update(self, board, side, result=None):
        result_key = ''
        if result is not None:
            result_key = f'{result.get("winner")}:{result.get("reason")}'
        key = ''.join(board) + side + result_key
        if key == self.last_key:
            return
        self.last_key = key
        self.version += 1
        ver = self.version
        if result is not None:
            winner = result.get('winner')
            score = engine.MATE if winner == RED else (-engine.MATE if winner == BLACK else 0)
            self.widget.set_eval(score)
            return
        snapshot = board[:]
        self.widget.set_eval(engine.evaluate(snapshot))
        self.pending += 1

        def work():
            res = ai_engine.evaluate_for_red(snapshot, side)
            self.queue.put((ver, res))

        threading.Thread(target=work, daemon=True).start()
        if self.after_id is None:
            self.after_id = self.root.after(50, self._poll)

    def _poll(self):
        self.after_id = None
        while True:
            try:
                ver, res = self.queue.get_nowait()
            except queue.Empty:
                break
            self.pending = max(0, self.pending - 1)
            if ver == self.version:
                self.widget.set_eval(res['score'])
        if self.pending > 0:
            self.after_id = self.root.after(50, self._poll)

    def close(self):
        self.version += 1
        self.pending = 0
        self.last_key = None
        if self.after_id is not None:
            try:
                self.root.after_cancel(self.after_id)
            except Exception:
                pass
            self.after_id = None
