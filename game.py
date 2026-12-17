# -*- coding: utf-8 -*-
"""对局状态：棋盘、轮到谁、历史记录、悔棋、胜负判定。"""

from rules import (RED, BLACK, START_FEN, parse_fen, to_fen, gen_legal_moves,
                   in_check, move_to_notation, do_move, board_diagram,
                   other, side_name, piece_color)


class Game:
    def __init__(self, fen=START_FEN):
        self.board, self.turn = parse_fen(fen)
        self.history = []       # 每步: {move, piece, captured, notation, board, turn, key}
        self.last_move = None
        self.pos_count = {self._key(): 1}

    def _key(self):
        return ''.join(self.board) + self.turn

    # ---------- 查询 ----------
    def legal_moves(self, side=None):
        return gen_legal_moves(self.board, side or self.turn)

    def in_check(self, side=None):
        return in_check(self.board, side or self.turn)

    def is_over(self):
        return bool(self.result())

    def result(self):
        """未结束返回 None；否则返回 {'winner', 'reason', 'text'}。

        winner 为 'r' / 'b'，和棋时为 None。
        中国象棋规则：无子可走（将死或困毙）即负；同一局面出现三次判和。
        """
        if not self.legal_moves(self.turn):
            winner = other(self.turn)
            reason = '将死' if self.in_check(self.turn) else '困毙'
            return {'winner': winner, 'reason': reason,
                    'text': f'{side_name(winner)}胜（{reason}）'}
        if self.pos_count.get(self._key(), 0) >= 3:
            return {'winner': None, 'reason': '三次重复局面',
                    'text': '和棋（同一局面出现三次）'}
        return None

    def fen(self):
        return to_fen(self.board, self.turn)

    def diagram(self):
        return board_diagram(self.board)

    # ---------- 走棋 / 悔棋 ----------
    def make_move(self, mv):
        fr, fc, tr, tc = mv
        frm, to = fr * 9 + fc, tr * 9 + tc
        piece = self.board[frm]
        if piece == '.':
            raise ValueError('起始位置没有棋子')
        mover = piece_color(piece)
        if mover != self.turn:
            raise ValueError('现在不是这方走棋')
        if mv not in gen_legal_moves(self.board, self.turn):
            raise ValueError('不合规则的走法')
        notation = move_to_notation(self.board, mv, self.turn)
        captured = self.board[to]
        entry = {
            'move': mv, 'piece': piece, 'captured': captured,
            'notation': notation, 'board': self.board[:], 'turn': self.turn,
        }
        do_move(self.board, mv)
        self.turn = other(self.turn)
        key = self._key()
        entry['key'] = key
        self.pos_count[key] = self.pos_count.get(key, 0) + 1
        self.history.append(entry)
        self.last_move = mv
        return entry

    def undo(self):
        """撤销最后一步；没有历史返回 None。"""
        if not self.history:
            return None
        cur_key = self._key()
        cnt = self.pos_count.get(cur_key, 0) - 1
        if cnt <= 0:
            self.pos_count.pop(cur_key, None)
        else:
            self.pos_count[cur_key] = cnt
        e = self.history.pop()
        self.board = e['board'][:]
        self.turn = e['turn']
        self.last_move = self.history[-1]['move'] if self.history else None
        return e

    def clone(self):
        """复制一份对局状态（用于后台线程分析，不影响真实对局）。"""
        g = Game.__new__(Game)
        g.board = self.board[:]
        g.turn = self.turn
        g.history = list(self.history)
        g.last_move = self.last_move
        g.pos_count = dict(self.pos_count)
        return g
