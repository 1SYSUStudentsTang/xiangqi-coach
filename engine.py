# -*- coding: utf-8 -*-
"""简易象棋引擎：局面评估 + Alpha-Beta 搜索 + 置换表 + 静止搜索 + 迭代加深（带时间限制）。

评估分值单位：兵/卒约 100 分，车约 900 分。
搜索函数返回的 score 均是从“走棋方（side）”角度看的分数，正数表示走棋方占优。
"""

import time

from rules import (RED, BLACK, other, gen_legal_moves, do_move, undo_move,
                   in_check, apply_move, move_to_notation)

MATE = 100000
INF = 10 ** 9
MATE_THRESHOLD = MATE - 1000

PIECE_VALUE = {'K': 6000, 'R': 900, 'C': 450, 'N': 400, 'B': 200, 'A': 200, 'P': 100}

# 置换表条目类型
TT_EXACT = 0
TT_LOWER = 1   # 分数是下界（fail-high）
TT_UPPER = 2   # 分数是上界（fail-low）


class _Timeout(Exception):
    pass


def _pos_bonus(t, r, c):
    """位置分（以红方坐标计算，r 越小越靠近黑方底线）。"""
    if t == 'P':
        b = 0
        if r <= 4:  # 过河兵
            b += 20 + (4 - r) * 10
            if r == 0:
                b += 10
            if c == 4:
                b += 8
        return b
    if t == 'N':
        return (4 - abs(c - 4)) * 4 + (9 - r) * 2
    if t == 'C':
        return (4 - abs(c - 4)) * 2
    if t == 'R':
        return (9 - r) * 2 + (10 if r <= 4 else 0)
    return 0


def _build_tables():
    """按棋子字符 + 格子预计算分值表（红方为加、黑方为减，空格为 0）。"""
    table = {'.': [0] * 90}
    for t in PIECE_VALUE:
        table[t] = [PIECE_VALUE[t] + _pos_bonus(t, r, c) for r in range(10) for c in range(9)]
        table[t.lower()] = [-(PIECE_VALUE[t] + _pos_bonus(t, 9 - r, c))
                            for r in range(10) for c in range(9)]
    return table


_EVAL_TABLE = _build_tables()


def evaluate(board):
    """静态评估，返回红方视角的分数。"""
    total = 0
    tbl = _EVAL_TABLE
    for idx, p in enumerate(board):
        total += tbl[p][idx]
    return total


def _move_order_score(board, mv):
    """MVV-LVA：优先搜索吃大子的着法。"""
    fr, fc, tr, tc = mv
    victim = board[tr * 9 + tc]
    if victim == '.':
        return 0
    return PIECE_VALUE[victim.upper()] * 10 - PIECE_VALUE[board[fr * 9 + fc].upper()]


class Engine:
    def __init__(self):
        self.nodes = 0
        self.deadline = 0.0
        self.tt = {}            # 置换表: key -> (depth, score, flag, best_move)
        self.killers = [[None, None] for _ in range(64)]

    def _check_time(self):
        if time.monotonic() > self.deadline:
            raise _Timeout()

    def _quiesce(self, board, side, alpha, beta, ply):
        """静止搜索：只看吃子（被将军时看所有应将着法），避免“算到一半就停”的错觉。"""
        self.nodes += 1
        if (self.nodes & 511) == 0:
            self._check_time()
        if ply >= 28:
            sc = evaluate(board)
            return sc if side == RED else -sc
        in_chk = in_check(board, side)
        if in_chk:
            best = -INF
        else:
            stand = evaluate(board)
            stand = stand if side == RED else -stand
            if stand >= beta:
                return beta
            if stand > alpha:
                alpha = stand
            best = stand
        moves = gen_legal_moves(board, side)
        if not moves:
            return -MATE + ply  # 无棋可走即负
        if in_chk:
            cand = moves
        else:
            cand = [mv for mv in moves if board[mv[2] * 9 + mv[3]] != '.']
            if not cand:
                return best
            cand.sort(key=lambda mv: _move_order_score(board, mv), reverse=True)
        opp = other(side)
        for mv in cand:
            cap = do_move(board, mv)
            try:
                sc = -self._quiesce(board, opp, -beta, -alpha, ply + 1)
            finally:
                undo_move(board, mv, cap)
            if sc > best:
                best = sc
                if sc > alpha:
                    alpha = sc
                    if alpha >= beta:
                        break
        return best

    def _negamax(self, board, side, depth, alpha, beta, ply):
        self.nodes += 1
        if (self.nodes & 511) == 0:
            self._check_time()

        key = ''.join(board) + side
        tt_entry = self.tt.get(key)
        tt_move = None
        if tt_entry is not None:
            e_depth, e_score, e_flag, tt_move = tt_entry
            if e_depth >= depth:
                if e_flag == TT_EXACT:
                    return e_score
                if e_flag == TT_LOWER:
                    if e_score > alpha:
                        alpha = e_score
                else:
                    if e_score < beta:
                        beta = e_score
                if alpha >= beta:
                    return e_score

        if depth <= 0:
            return self._quiesce(board, side, alpha, beta, ply)

        moves = gen_legal_moves(board, side)
        if not moves:
            return -MATE + ply  # 无棋可走即负

        # 着法排序：置换表着法 > 吃子 > 杀手着法
        k1, k2 = self.killers[ply]

        def order_key(mv):
            if mv == tt_move:
                return 10 ** 7
            s = _move_order_score(board, mv)
            if s:
                return s
            if mv == k1:
                return 9000
            if mv == k2:
                return 8000
            return 0

        moves.sort(key=order_key, reverse=True)
        orig_alpha = alpha
        best = -INF
        best_move = moves[0]
        opp = other(side)
        for mv in moves:
            cap = do_move(board, mv)
            try:
                sc = -self._negamax(board, opp, depth - 1, -beta, -alpha, ply + 1)
            finally:
                undo_move(board, mv, cap)
            if sc > best:
                best = sc
                best_move = mv
                if sc > alpha:
                    alpha = sc
                    if alpha >= beta:
                        if cap == '.':  # 安静着法造成截断 → 记入杀手着法
                            if self.killers[ply][0] != mv:
                                self.killers[ply] = [mv, self.killers[ply][0]]
                        break

        if best <= orig_alpha:
            flag = TT_UPPER
        elif best >= beta:
            flag = TT_LOWER
        else:
            flag = TT_EXACT
        if len(self.tt) < 400000:
            self.tt[key] = (depth, best, flag, best_move)
        return best

    def _root_search(self, board, side, depth, ordered_moves):
        opp = other(side)
        best_move = None
        best_score = -INF
        alpha = -INF
        scores = []
        for mv in ordered_moves:
            cap = do_move(board, mv)
            try:
                sc = -self._negamax(board, opp, depth - 1, -INF, -alpha, 1)
            finally:
                undo_move(board, mv, cap)
            scores.append((mv, sc))
            if sc > best_score:
                best_score = sc
                best_move = mv
            if sc > alpha:
                alpha = sc
        scores.sort(key=lambda x: -x[1])
        return best_move, best_score, scores

    def search(self, board, side, max_depth=4, time_limit=1.0):
        """迭代加深搜索。

        返回 dict:
          move      最佳走法 (fr, fc, tr, tc)，无棋可走时为 None
          score     走棋方视角分数
          depth     实际完成的搜索层数
          nodes     搜索节点数
          scores    所有根着法的列表 [(move, score_or_bound), ...]，按分数降序；
                    除最佳着法外，其余分数是“不超过该值”的上界，用于候选排序。
        """
        board = board[:]
        self.nodes = 0
        self.tt = {}
        self.killers = [[None, None] for _ in range(64)]
        self.deadline = time.monotonic() + max(0.05, time_limit)
        legal = gen_legal_moves(board, side)
        if not legal:
            return {'move': None, 'score': 0, 'depth': 0, 'nodes': 0, 'scores': []}

        done = None
        depth_done = 0
        ordered = sorted(legal, key=lambda mv: _move_order_score(board, mv), reverse=True)
        for depth in range(1, max_depth + 1):
            try:
                done = self._root_search(board, side, depth, ordered)
            except _Timeout:
                break
            depth_done = depth
            bm, bs, scores = done
            # 下一轮先搜本轮最佳着法，其次是分数靠前的候选
            seen = set()
            ordered = []
            for mv, _sc in scores:
                if mv not in seen:
                    seen.add(mv)
                    ordered.append(mv)
            if abs(bs) > MATE_THRESHOLD:
                break  # 已算到必胜/必败杀棋，无需再深
            if time.monotonic() > self.deadline - 0.02 and depth >= 2:
                break

        if done is None:
            # 极端情况：连 1 层都没算完，退化为静态评估每个着法
            scores = []
            for mv in legal:
                b = apply_move(board, mv)
                sc = evaluate(b)
                scores.append((mv, sc if side == RED else -sc))
            scores.sort(key=lambda x: -x[1])
            done = (scores[0][0], scores[0][1], scores)
            depth_done = 0

        bm, bs, scores = done
        return {'move': bm, 'score': bs, 'depth': depth_done, 'nodes': self.nodes,
                'scores': scores}


def quick_hint(board, side, depth=3, time_limit=0.6):
    """便捷函数：返回 (最佳着法, 分数, 结果 dict)。"""
    res = Engine().search(board, side, max_depth=depth, time_limit=time_limit)
    return res['move'], res['score'], res


def pv_line(board, side, first_move=None, plies=4, depth=2, time_limit=0.25):
    """粗略演示后续：引擎自己对自己下 plies 步，返回 [(side, move, notation), ...]。"""
    board = board[:]
    cur = side
    out = []
    mv = first_move
    for _ in range(plies):
        if mv is None:
            res = Engine().search(board, cur, max_depth=depth, time_limit=time_limit)
            mv = res['move']
        if mv is None:
            break
        nota = move_to_notation(board, mv, cur)
        out.append((cur, mv, nota))
        do_move(board, mv)
        cur = other(cur)
        mv = None
        if in_check(board, cur) and not gen_legal_moves(board, cur):
            break
    return out
