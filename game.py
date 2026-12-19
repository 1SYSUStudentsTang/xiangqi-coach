# -*- coding: utf-8 -*-
"""对局状态：棋盘、轮到谁、历史记录、悔棋、胜负和棋判定。

判罚规则按《象棋竞赛规则（2020版）》做“简化标准版”：
  - 将死 / 困毙：负；
  - 同一局面第 3 次出现：若循环中一方每一步都在将军、另一方没有将军 → 单方长将，判长将方负；
    其余（双方都将军、一将一闲、双方闲着重复等允许着法）判和；
  - 自然限着：连续 60 回合（双方各走 60 着，共 120 着）都没有吃子 → 和；
  - 双方都没有车、马、炮、兵/卒（只剩将帅、士、相/象）→ 和（双方均无取胜可能）；
  - 认输、双方同意作和。
长捉、长杀、一将一捉、一将一杀等复杂棋例不自动判决，出现三次重复时按和棋处理。
"""

from rules import (RED, BLACK, START_FEN, parse_fen, to_fen, gen_legal_moves,
                   in_check, move_to_notation, do_move, board_diagram,
                   other, side_name, piece_color)

NATURAL_LIMIT_ROUNDS = 60
NATURAL_LIMIT_PLIES = NATURAL_LIMIT_ROUNDS * 2
# 能过河进攻的子：车 R、马 N、炮 C、兵/卒 P/p
ATTACKING_CHARS = frozenset('RNCPpncr')


class Game:
    def __init__(self, fen=START_FEN):
        self.board, self.turn = parse_fen(fen)
        self.history = []           # 每步: {move, piece, captured, notation, board, turn, key, check, quiet_before}
        self.last_move = None
        self.initial_key = self._key()
        self.pos_count = {self.initial_key: 1}
        self.quiet_plies = 0        # 距上一次吃子的着数（双方合计，每回合 = 2 着）
        self.agreed_draw = False    # 双方同意作和
        self.resigned_by = None     # 认输方 RED / BLACK

    def _key(self):
        return ''.join(self.board) + self.turn

    def position_key(self):
        return self._key()

    # ---------- 查询 ----------
    def legal_moves(self, side=None):
        return gen_legal_moves(self.board, side or self.turn)

    def in_check(self, side=None):
        return in_check(self.board, side or self.turn)

    def is_over(self):
        return bool(self.result())

    def result(self):
        """未结束返回 None；否则返回 {'winner': 'r'/'b'/None, 'reason': str, 'text': str}。"""
        if self.agreed_draw:
            return {'winner': None, 'reason': '双方同意作和', 'text': '和棋（双方同意作和）'}
        if self.resigned_by is not None:
            winner = other(self.resigned_by)
            return {'winner': winner, 'reason': '认输',
                    'text': f'{side_name(winner)}胜（{side_name(self.resigned_by)}认输）'}

        # 无子可走：将死或困毙（均判负）
        if not self.legal_moves(self.turn):
            winner = other(self.turn)
            reason = '将死' if self.in_check(self.turn) else '困毙'
            return {'winner': winner, 'reason': reason,
                    'text': f'{side_name(winner)}胜（{reason}）'}

        # 同一局面第 3 次出现：单方长将判负，其余不变作和
        cur = self._key()
        if self.pos_count.get(cur, 0) >= 3:
            _count, long_side, _cyc = self._long_check_info()
            if long_side is not None:
                winner = other(long_side)
                return {'winner': winner, 'reason': '长将判负',
                        'text': f'{side_name(winner)}胜（{side_name(long_side)}长将判负）'}
            return {'winner': None, 'reason': '三次重复局面', 'text': '和棋（三次重复局面）'}

        # 自然限着：连续 60 回合（120 着）双方均未吃子
        if self.quiet_plies >= NATURAL_LIMIT_PLIES:
            return {'winner': None, 'reason': '自然限着',
                    'text': f'和棋（自然限着：连续{NATURAL_LIMIT_ROUNDS}回合未吃子）'}

        # 双方均无取胜可能的简单局势：只剩将帅、士、相/象
        if self._no_attacking_pieces():
            return {'winner': None, 'reason': '双方无取胜可能', 'text': '和棋（双方均无取胜可能）'}

        return None

    def _no_attacking_pieces(self):
        return not any(p in ATTACKING_CHARS for p in self.board)

    def _repetition_info(self):
        """返回 (当前局面出现次数, 第一次出现的 position 下标 j, 从 j 到当前的着法列表)。"""
        cur = self._key()
        keys = [self.initial_key] + [e['key'] for e in self.history]
        idxs = [i for i, k in enumerate(keys) if k == cur]
        if len(idxs) < 2:
            return len(idxs), None, []
        j = idxs[0]
        # keys[j] → keys[len(history)] 之间经过的着法即 history[j:]
        return len(idxs), j, self.history[j:]

    def _long_check_info(self):
        """判断循环段中是否为“单方长将”。

        返回 (出现次数, long_side, 循环着数)；long_side 为 None / RED / BLACK。
        单方长将：一方循环内每一步都将军，另一方一步都没将军。
        """
        count, j, entries = self._repetition_info()
        if j is None or not entries:
            return count, None, 0
        side_a = entries[0]['turn']
        side_b = other(side_a)
        a_any = b_any = False
        a_all = b_all = True
        for e in entries:
            if e['turn'] == side_a:
                a_any = True
                if not e.get('check'):
                    a_all = False
            elif e['turn'] == side_b:
                b_any = True
                if not e.get('check'):
                    b_all = False
        a_long = a_any and a_all
        b_long = b_any and b_all
        if a_long and not b_long:
            return count, side_a, len(entries)
        if b_long and not a_long:
            return count, side_b, len(entries)
        return count, None, len(entries)

    def repetition_status(self):
        """重复局面状态：count 为当前局面已出现次数；warning_side 表示第 2 次出现时，
        若继续同样循环就会形成单方长将的一方（None 表示没有这种风险）。"""
        cur = self._key()
        count = self.pos_count.get(cur, 0)
        if count < 2:
            return {'count': count, 'long_side': None, 'cycle_len': 0, 'warning_side': None}
        _c, long_side, cyc = self._long_check_info()
        return {'count': count, 'long_side': long_side, 'cycle_len': cyc,
                'warning_side': long_side if count == 2 else None}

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
        quiet_before = self.quiet_plies
        before_board = self.board[:]
        before_turn = self.turn
        do_move(self.board, mv)
        self.turn = other(self.turn)
        gives_check = in_check(self.board, self.turn)
        key = self._key()
        self.pos_count[key] = self.pos_count.get(key, 0) + 1
        if captured != '.':
            self.quiet_plies = 0
        else:
            self.quiet_plies += 1
        entry = {
            'move': mv, 'piece': piece, 'captured': captured,
            'notation': notation, 'board': before_board, 'turn': before_turn,
            'key': key, 'check': gives_check, 'quiet_before': quiet_before,
        }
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
        self.quiet_plies = e.get('quiet_before', 0)
        return e

    # ---------- 认输 / 同意作和 / 试算 ----------
    def agree_draw(self):
        if self.result() is None:
            self.agreed_draw = True

    def resign(self, side):
        if self.result() is None:
            self.resigned_by = side

    def preview(self, mv):
        """试走一步并返回走完后的新对局对象（不改变当前对象）。"""
        g = self.clone()
        g.make_move(mv)
        return g

    def clone(self):
        """复制一份对局状态（用于后台线程分析 / 试算，不影响真实对局）。"""
        g = Game.__new__(Game)
        g.board = self.board[:]
        g.turn = self.turn
        g.history = list(self.history)
        g.last_move = self.last_move
        g.pos_count = dict(self.pos_count)
        g.initial_key = self.initial_key
        g.quiet_plies = self.quiet_plies
        g.agreed_draw = self.agreed_draw
        g.resigned_by = self.resigned_by
        return g
