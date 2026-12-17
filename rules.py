# -*- coding: utf-8 -*-
"""中国象棋规则核心：棋盘表示、走法生成、将军判断、中文记谱、FEN。

棋盘坐标：10 行 × 9 列，行 0~9 从上到下（黑方在上，红方在下），列 0~8 从左到右。
棋盘用长度 90 的一维列表表示，index = r * 9 + c。
棋子用字母表示：大写为红方，小写为黑方。
K/k=帅将  A/a=仕士  B/b=相象  N/n=马  R/r=车  C/c=炮  P/p=兵卒
"""

import re

RED = 'r'
BLACK = 'b'

# 显示用的汉字（红方 / 黑方）
DISPLAY = {
    'K': '帅', 'A': '仕', 'B': '相', 'N': '马', 'R': '车', 'C': '炮', 'P': '兵',
    'k': '将', 'a': '士', 'b': '象', 'n': '马', 'r': '车', 'c': '炮', 'p': '卒',
}

START_FEN = 'rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w'


# ----------------------------------------------------------------------------
# 基础工具
# ----------------------------------------------------------------------------

def other(side):
    return BLACK if side == RED else RED


def side_name(side):
    return '红方' if side == RED else '黑方'


def piece_color(p):
    if p == '.':
        return None
    return RED if p.isupper() else BLACK


def is_own(p, side):
    if p == '.':
        return False
    return p.isupper() if side == RED else p.islower()


def in_palace(r, c, side):
    if c < 3 or c > 5:
        return False
    if side == RED:
        return 7 <= r <= 9
    return 0 <= r <= 2


# ----------------------------------------------------------------------------
# FEN / 棋盘文字
# ----------------------------------------------------------------------------

def parse_fen(fen):
    """把 FEN 解析为 (board_list, turn)。turn 为 RED / BLACK。"""
    parts = fen.strip().split()
    board = ['.'] * 90
    r = c = 0
    for ch in parts[0]:
        if ch == '/':
            r += 1
            c = 0
        elif ch.isdigit():
            c += int(ch)
        else:
            if 0 <= r < 10 and 0 <= c < 9:
                board[r * 9 + c] = ch
            c += 1
    turn = RED
    if len(parts) > 1 and parts[1].lower() in ('b', 'black'):
        turn = BLACK
    return board, turn


def to_fen(board, turn=RED):
    rows = []
    for r in range(10):
        s = ''
        empty = 0
        for c in range(9):
            p = board[r * 9 + c]
            if p == '.':
                empty += 1
            else:
                if empty:
                    s += str(empty)
                    empty = 0
                s += p
        if empty:
            s += str(empty)
        rows.append(s)
    return '/'.join(rows) + (' w' if turn == RED else ' b')


def board_diagram(board):
    """用汉字画出的文字棋盘（红方在下）。"""
    lines = []
    for r in range(10):
        cells = [DISPLAY.get(board[r * 9 + c], '·') for c in range(9)]
        lines.append('  '.join(cells))
    return '\n'.join(lines)


# ----------------------------------------------------------------------------
# 走法生成
# ----------------------------------------------------------------------------

def gen_pseudo_moves(board, side):
    """生成不考虑“自己是否被将军”的走法。"""
    moves = []
    red = (side == RED)
    for idx in range(90):
        p = board[idx]
        if p == '.':
            continue
        if p.isupper() != red:
            continue
        r, c = divmod(idx, 9)
        t = p.upper()

        if t == 'R' or t == 'C':
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                rr, cc = r + dr, c + dc
                jumped = False
                while 0 <= rr < 10 and 0 <= cc < 9:
                    q = board[rr * 9 + cc]
                    if t == 'R':
                        if q == '.':
                            moves.append((r, c, rr, cc))
                        else:
                            if not is_own(q, side):
                                moves.append((r, c, rr, cc))
                            break
                    else:  # 炮
                        if not jumped:
                            if q == '.':
                                moves.append((r, c, rr, cc))
                            else:
                                jumped = True
                        else:
                            if q != '.':
                                if not is_own(q, side):
                                    moves.append((r, c, rr, cc))
                                break
                    rr += dr
                    cc += dc

        elif t == 'N':
            for dr, dc, lr, lc in ((-2, -1, -1, 0), (-2, 1, -1, 0), (2, -1, 1, 0), (2, 1, 1, 0),
                                   (-1, -2, 0, -1), (1, -2, 0, -1), (-1, 2, 0, 1), (1, 2, 0, 1)):
                tr, tc = r + dr, c + dc
                if not (0 <= tr < 10 and 0 <= tc < 9):
                    continue
                if board[(r + lr) * 9 + (c + lc)] != '.':
                    continue  # 蹩马腿
                if not is_own(board[tr * 9 + tc], side):
                    moves.append((r, c, tr, tc))

        elif t == 'B':
            for dr, dc in ((-2, -2), (-2, 2), (2, -2), (2, 2)):
                tr, tc = r + dr, c + dc
                if not (0 <= tr < 10 and 0 <= tc < 9):
                    continue
                if board[(r + dr // 2) * 9 + (c + dc // 2)] != '.':
                    continue  # 塞象眼
                if red and tr < 5:
                    continue
                if (not red) and tr > 4:
                    continue  # 相/象不过河
                if not is_own(board[tr * 9 + tc], side):
                    moves.append((r, c, tr, tc))

        elif t == 'A':
            for dr, dc in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
                tr, tc = r + dr, c + dc
                if in_palace(tr, tc, side) and not is_own(board[tr * 9 + tc], side):
                    moves.append((r, c, tr, tc))

        elif t == 'K':
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                tr, tc = r + dr, c + dc
                if in_palace(tr, tc, side) and not is_own(board[tr * 9 + tc], side):
                    moves.append((r, c, tr, tc))

        elif t == 'P':
            dr = -1 if red else 1
            tr = r + dr
            if 0 <= tr < 10 and not is_own(board[tr * 9 + c], side):
                moves.append((r, c, tr, c))
            crossed = (r <= 4) if red else (r >= 5)
            if crossed:
                for dc in (-1, 1):
                    tc = c + dc
                    if 0 <= tc < 9 and not is_own(board[r * 9 + tc], side):
                        moves.append((r, c, r, tc))
    return moves


def in_check(board, side):
    """side 方的帅/将是否正被将军（含将帅照面）。"""
    try:
        king_idx = board.index('K' if side == RED else 'k')
    except ValueError:
        return True
    kr, kc = divmod(king_idx, 9)

    if side == RED:
        ep, erook, ecannon, ehorse, eking = 'p', 'r', 'c', 'n', 'k'
    else:
        ep, erook, ecannon, ehorse, eking = 'P', 'R', 'C', 'N', 'K'

    # 兵 / 卒
    if side == RED:  # 黑卒向下走
        if kr - 1 >= 0 and board[(kr - 1) * 9 + kc] == ep:
            return True
        if kr >= 5:
            if kc - 1 >= 0 and board[kr * 9 + kc - 1] == ep:
                return True
            if kc + 1 < 9 and board[kr * 9 + kc + 1] == ep:
                return True
    else:  # 红兵向上走
        if kr + 1 <= 9 and board[(kr + 1) * 9 + kc] == ep:
            return True
        if kr <= 4:
            if kc - 1 >= 0 and board[kr * 9 + kc - 1] == ep:
                return True
            if kc + 1 < 9 and board[kr * 9 + kc + 1] == ep:
                return True

    # 马
    for dr, dc in ((-2, -1), (-2, 1), (2, -1), (2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2)):
        hr, hc = kr + dr, kc + dc
        if 0 <= hr < 10 and 0 <= hc < 9 and board[hr * 9 + hc] == ehorse:
            mdr, mdc = -dr, -dc  # 马 → 将 的位移
            if abs(mdr) == 2:
                lr, lc = hr + mdr // 2, hc
            else:
                lr, lc = hr, hc + mdc // 2
            if board[lr * 9 + lc] == '.':
                return True

    # 车 / 炮（直线）
    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        rr, cc = kr + dr, kc + dc
        found_first = False
        while 0 <= rr < 10 and 0 <= cc < 9:
            q = board[rr * 9 + cc]
            if q != '.':
                if not found_first:
                    if q == erook:
                        return True
                    found_first = True
                else:
                    if q == ecannon:
                        return True
                    break
            rr += dr
            cc += dc

    # 将帅照面：同列、中间无子
    for dr in (-1, 1):
        rr = kr + dr
        while 0 <= rr <= 9:
            q = board[rr * 9 + kc]
            if q != '.':
                if q == eking:
                    return True
                break
            rr += dr
    return False


def gen_legal_moves(board, side):
    """生成 side 方的全部合法走法（走完自己的帅/将不被将军）。"""
    result = []
    for mv in gen_pseudo_moves(board, side):
        fr, fc, tr, tc = mv
        frm = fr * 9 + fc
        to = tr * 9 + tc
        captured = board[to]
        board[to] = board[frm]
        board[frm] = '.'
        ok = not in_check(board, side)
        board[frm] = board[to]
        board[to] = captured
        if ok:
            result.append(mv)
    return result


# ----------------------------------------------------------------------------
# 落子 / 撤销（原地修改棋盘，供引擎搜索使用）
# ----------------------------------------------------------------------------

def do_move(board, mv):
    """在 board 上执行走法，返回被吃的棋子字符（'.' 表示无）。"""
    fr, fc, tr, tc = mv
    frm = fr * 9 + fc
    to = tr * 9 + tc
    captured = board[to]
    board[to] = board[frm]
    board[frm] = '.'
    return captured


def undo_move(board, mv, captured):
    fr, fc, tr, tc = mv
    frm = fr * 9 + fc
    to = tr * 9 + tc
    board[frm] = board[to]
    board[to] = captured


def apply_move(board, mv):
    """返回执行走法后的新棋盘（不修改原棋盘）。"""
    b = board[:]
    do_move(b, mv)
    return b


# ----------------------------------------------------------------------------
# 中文记谱
# ----------------------------------------------------------------------------

_CN = '零一二三四五六七八九'


def _file_no(side, col):
    """列号 → 记谱路数（红方从右往左 1~9，黑方从左往右 1~9）。"""
    return (9 - col) if side == RED else (col + 1)


def _num(side, n):
    return _CN[n] if side == RED else str(n)


def move_to_notation(board, mv, side=None):
    """把走法转成中文记谱，如 “炮二平五”“马8进7”“前车进一”。"""
    fr, fc, tr, tc = mv
    p = board[fr * 9 + fc]
    if p == '.':
        return '??'
    if side is None:
        side = RED if p.isupper() else BLACK
    t = p.upper()
    name = DISPLAY[p]

    # 同列同种棋子：前/后（三个兵卒时：前/中/后）
    same = [r for r in range(10) if r != fr and board[r * 9 + fc] == p]
    if same:
        rows = sorted(same + [fr], reverse=(side == BLACK))  # 靠对方的一枚排最前
        k = rows.index(fr)
        n = len(rows)
        if n == 2:
            prefix = '前' if k == 0 else '后'
        elif n == 3:
            prefix = ('前', '中', '后')[k]
        else:
            prefix = '前' if k == 0 else ('后' if k == n - 1 else _num(side, k + 1))
        head = prefix + name
    else:
        head = name + _num(side, _file_no(side, fc))

    if tr == fr:
        return head + '平' + _num(side, _file_no(side, tc))
    forward = (tr < fr) if side == RED else (tr > fr)
    act = '进' if forward else '退'
    if t in ('R', 'C', 'K', 'P'):
        val = abs(tr - fr)
    else:
        val = _file_no(side, tc)
    return head + act + _num(side, val)


# ----------------------------------------------------------------------------
# 记谱解析 / 自然语言提取
# ----------------------------------------------------------------------------

_PIECE_CANON = {
    '帅': 'K', '帥': 'K', '将': 'K', '將': 'K',
    '仕': 'A', '士': 'A',
    '相': 'B', '象': 'B',
    '马': 'N', '馬': 'N', '傌': 'N',
    '车': 'R', '車': 'R', '俥': 'R',
    '炮': 'C', '砲': 'C', '包': 'C',
    '兵': 'P', '卒': 'P',
}
_PIECE_CHARS = ''.join(_PIECE_CANON.keys())
_NUM_CLASS = '一二三四五六七八九1-9１-９'
_ONE_NUM = '[' + _NUM_CLASS + ']'

MOVE_RE = re.compile(
    r'(?:[前后中][' + _PIECE_CHARS + r'][进退平]' + _ONE_NUM + r')'
    r'|(?:[' + _PIECE_CHARS + r']' + _ONE_NUM + r'[进退平]' + _ONE_NUM + r')'
)

ICCS_RE = re.compile(r'(?<![A-Za-z0-9])([a-iA-I])([0-9])([a-iA-I])([0-9])(?![A-Za-z0-9])')


def canon_notation(s):
    """把记谱字符串规整化：棋子统一为字母、数字统一为阿拉伯数字。"""
    out = []
    for ch in s:
        if ch in _PIECE_CANON:
            out.append(_PIECE_CANON[ch])
        elif ch in '前后中进退平':
            out.append(ch)
        elif ch in '0123456789':
            out.append(ch)
        elif ch in _CN:
            out.append(str(_CN.index(ch)))
        elif '０' <= ch <= '９':
            out.append(str(ord(ch) - ord('０')))
        else:
            out.append(ch)
    return ''.join(out)


def extract_move_token(text):
    """从自然语言里提取记谱着法（如 “我想走炮二平五” → “炮二平五”）。"""
    if not text:
        return None
    t = text.replace(' ', '').replace('\u3000', '')
    m = MOVE_RE.search(t)
    return m.group(0) if m else None


def notation_style(token):
    """判断记谱用的是哪种数字风格：中文数字（红方习惯）→ RED，阿拉伯数字（黑方习惯）→ BLACK，混合 → None。"""
    has_cn = any(ch in _CN[1:] for ch in token)
    has_ar = any(ch in '0123456789０１２３４５６７８９' for ch in token)
    if has_cn and not has_ar:
        return RED
    if has_ar and not has_cn:
        return BLACK
    return None


def extract_iccs(text):
    """提取坐标着法（ICCS，如 h2e2：a~i 从左到右，0~9 从红方底线往上）。"""
    if not text:
        return None
    m = ICCS_RE.search(text)
    if not m:
        return None
    fc = ord(m.group(1).lower()) - 97
    fr = 9 - int(m.group(2))
    tc = ord(m.group(3).lower()) - 97
    tr = 9 - int(m.group(4))
    if 0 <= fr < 10 and 0 <= fc < 9 and 0 <= tr < 10 and 0 <= tc < 9:
        return (fr, fc, tr, tc)
    return None


def find_moves_by_notation(board, side, token):
    """按记谱找 side 方当前所有合法着法中与之匹配的走法列表。"""
    tok = canon_notation(token)
    hits = []
    for mv in gen_legal_moves(board, side):
        if canon_notation(move_to_notation(board, mv, side)) == tok:
            hits.append(mv)
    return hits
