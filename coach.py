# -*- coding: utf-8 -*-
"""本地教练：理解棋友的自然语言指令，给着法评估、支招、讲解与答疑。

Coach.respond(text, game) 返回 Reply：
  text       给棋友的回复（可多行）
  action     None 或 ('play', move) / ('undo',) / ('new',)，由界面执行
  highlight  建议在棋盘上标出的着法
  kind       'hint'（引擎推荐）或 'proposal'（棋友提出的着法）
"""

import re

import engine
import ai_engine
from rules import (RED, BLACK, DISPLAY, other, side_name, move_to_notation,
                   canon_notation, extract_move_token, extract_iccs, notation_style,
                   find_moves_by_notation, gen_legal_moves, in_check,
                   apply_move)
from engine import MATE, MATE_THRESHOLD

HELP_TEXT = """我可以这样帮你：
• 直接说你想走的棋：如“炮二平五”“马8进7”“我想走中炮”，我告诉你这步好不好、有没有更好的走法；
• “该我走什么” / “提示”：推荐着法并讲理由；
• “走” / “就这步”：按刚才讨论的那步落子；“听你的”让我直接替你走；“换一个”换方案；
• “对方有什么威胁”：提醒你对方想干什么，“如果对方走马8进7”还能帮你预演；
• “局势怎么样”：评估当前局面；“我被将军了怎么办”：告诉你如何应将；
• “马怎么走”：讲棋子走法规则；“为什么”：解释我刚才推荐的理由；
• “悔棋”“重来”：回退一步 / 重新开局；
• “求和”“认输”：申请和棋或认输；说“长将规则”可看和棋 / 长将判罚说明。
也可以直接点棋盘走子；点“复制局面”可以把局面复制出来发给 AI 深入讨论。"""

FALLBACK_TEXT = """这句我没太听懂。可以试试这样跟我说：
• “炮二平五” —— 我帮你分析这步好不好
• “该我走什么” —— 给你支招
• “走” / “听你的” / “换一个” —— 落子或换方案
• “局势” / “对方有什么威胁” / “悔棋” / “重来”
也可以直接点棋盘走子，或者回复“帮助”看全部用法。"""

RULES_TEXT = """按《象棋竞赛规则（2020版）》的简化标准：
• 将死、困毙、认输：判负；
• 长将：同一局面第 3 次出现时，若循环中只有一方每一步都在将军、对方一步都没将军，长将方判负；
  若双方都一直将军，或只是一将一闲、双方闲着重复等，则判和棋（三次重复局面）；
• 自然限着：连续 60 回合（双方各走 60 着，共 120 着）都没有吃子，自动判和；
• 双方都没有车、马、炮、兵/卒（只剩将帅、士、相/象），判和（双方均无取胜可能）；
• 双方同意作和：和棋（说“求和”或点“求和”按钮）。
说明：长捉、长杀、一将一捉、一将一杀等复杂“棋例”暂不自动判决，出现三次重复时按和棋处理。"""

PIECE_RULES = [
    (('车', '車', '俥'), '车（車）：横、竖走直线，格数不限，不能越子；吃子和走法一样。'),
    (('马', '馬', '傌'), '马：走“日”字（先直一格再斜一格），共 8 个方向；紧挨着的那一格（马腿）有棋子时，这个方向走不了，叫“蹩马腿”。'),
    (('炮', '砲', '包'), '炮：不吃子时走法和车一样（直线、不越子）；吃子时必须隔着一个棋子（炮架）跳过去吃，中间只能有这一个棋子。'),
    (('相', '象'), '相/象：走“田”字（斜两格）；“田”字中心有棋子（塞象眼）就走不了；相/象不能过河。'),
    (('仕', '士'), '仕/士：只能在九宫格里沿斜线走一格。'),
    (('帅', '帥', '将', '將'), '帅/将：只能在九宫格里横、竖走一格；另外将和帅不能在同一直线上直接照面（中间没有棋子时，走成照面的那步不合法）。'),
    (('兵', '卒'), '兵/卒：只能向前走一格；过了河以后还能向左或向右走一格，永远不能后退。'),
]

# 开局常用叫法 → 标准记谱候选（按可走性依次尝试）
OPENING_ALIASES = {
    '中炮': ['炮二平五', '炮八平五'],
    '当头炮': ['炮二平五', '炮八平五'],
    '仙人指路': ['兵七进一', '兵三进一'],
    '飞相局': ['相三进五', '相七进五'],
    '起马局': ['马二进三', '马八进七'],
    '过宫炮': ['炮二平六', '炮八平四'],
    '士角炮': ['炮二平四', '炮八平六'],
}

CONFIRM_SET = {
    '走', '下', '走棋', '落子', '就这步', '就这个', '就它', '就它了', '就这么走', '就这么下',
    '确认', '确定', '好', '好的', '可以', '行', '嗯', '嗯嗯', 'ok', 'okay', '走这步', '下这步',
    '就这么定了', '就按这个走', '按这个走', '按这个来', '走起', '好呀', '好的呀', '好吧',
}

ADOPT_SET = {
    '听你的', '听你的吧', '按你说的', '按你推荐', '按你建议', '按你的来', '你帮我走', '你帮我下',
    '帮我走', '帮我下', '你替我走', '你替我下', '你来走', '你来下', '你走', '你下', '你决定',
    '你看着办', '就听你的', '按你说的走', '帮我走一步', '你帮我', '你下吧', '你走吧',
    '你帮我选', '你帮我选一下吧', '选一个', '你选', '你帮我走一步', '那就听你的',
}


def _cn_piece(p):
    return DISPLAY.get(p, '·')


class Reply:
    def __init__(self, text, action=None, highlight=None, kind=None):
        self.text = text
        self.action = action
        self.highlight = highlight
        self.kind = kind


class Coach:
    def __init__(self, llm=None):
        self.llm = llm
        self.human_sides = {RED}
        self.status_cb = None
        self.on_position_changed()

    # ------------------------------------------------------------------
    # 状态管理
    # ------------------------------------------------------------------
    def set_llm(self, llm):
        self.llm = llm

    def on_position_changed(self):
        self.proposal = None
        self.proposal_kind = None
        self.root_res = None      # (board_copy, side, res)
        self.alt_exclude = set()
        self.last_explain = None

    def _emit_status(self, msg):
        cb = self.status_cb
        if cb is not None:
            try:
                cb(msg)
            except Exception:
                pass

    def _current_root(self, game):
        if self.root_res and self.root_res[0] == game.board and self.root_res[1] == game.turn:
            return self.root_res[2]
        return None

    def _run_root(self, game, time_limit=1.2, max_depth=6):
        res = ai_engine.search(game.board, game.turn, max_depth=max_depth, time_limit=time_limit)
        self.root_res = (game.board[:], game.turn, res)
        self.alt_exclude = set()
        return res

    def _set_proposal(self, mv, kind):
        self.proposal = mv
        self.proposal_kind = kind
        if mv is not None:
            self.alt_exclude.add(mv)

    # ------------------------------------------------------------------
    # 主入口
    # ------------------------------------------------------------------
    def respond(self, text, game):
        raw = (text or '').strip()
        if not raw:
            return Reply('')
        tc = re.sub(r'[\s\u3000]+', '', raw)
        tl = tc.lower()
        cmd = tl.strip('。.!！?？~～,，、')

        def strip_lead(s):
            return re.sub(r'^(那|好|嗯|行|然后|所以)+', '', s)

        # 1) 帮助
        if cmd in ('帮助', 'help', '?', '？', '怎么用', '使用说明', '说明', '指令', '菜单') or \
                any(k in cmd for k in ('怎么用这个', '你能做什么', '你会什么', '怎么玩这个', '有哪些指令', '有什么功能', '有哪些功能')):
            return Reply(HELP_TEXT)

        # 2) 重新开始
        if re.search(r'(重新开始|重新开局|重新来|重来|新局|新的一局|再来一局|重新下|清盘|摆好棋盘)', cmd):
            return Reply('好，我们重新摆好棋盘，红方先行。', action=('new',))

        # 3) 悔棋
        if re.search(r'(悔棋|撤销|退一步|回退|回一步|悔一步|刚才走错|走错了|下错了|反悔|回退一步|重新走)', cmd):
            return Reply('', action=('undo',))

        # 棋局结束后的统一提示（上面两条仍然有效）
        if game.result():
            return Reply(f'这盘棋已经结束：{game.result()["text"]}。想继续的话回复“新局”或点“新局”按钮重新开始，也可以回复“悔棋”退回上一步复盘。')

        # 求和 / 认输
        if re.fullmatch(r'(求和|提和|提议和棋|求和吧|请求和棋|和棋吧|和了吧|求个和)', cmd):
            return Reply('', action=('offer_draw',))
        if re.fullmatch(r'(认输|我认输|投降|我投降|投子认负|认负)', cmd):
            return Reply('', action=('resign',))

        # 4) 寒暄
        if cmd in ('你好', '在吗', 'hi', 'hello', '嗨', '哈喽', '教练', '教练你好', '在不在', '早上好', '晚上好'):
            return Reply('在的！点棋盘走子，或者直接打字告诉我你想走哪一步，比如“炮二平五”，我帮你分析；不知道走什么就问我“该我走什么”。')
        if any(k in cmd for k in ('你会下象棋吗', '你会下棋吗', '你水平怎么样', '你是谁', '你是ai吗', '你是机器人吗', '你厉害吗')):
            return Reply('我是你的中国象棋陪练。水平不算大师，但能算几步、看清楚吃子得失，也能讲开局道理。你走棋之前先问我“我想走炮二平五行不行”，我会告诉你这步好不好、更好的走法是什么。')

        # 5) 轮到谁
        if re.search(r'(轮到谁|该谁走|谁走棋|现在轮到|轮到我了吗|到谁了|该谁了)', cmd):
            side = game.turn
            if len(self.human_sides) == 1 and side in self.human_sides:
                msg = f'现在轮到{side_name(side)}走，也就是你走。'
            else:
                msg = f'现在轮到{side_name(side)}走。'
            if game.in_check(side):
                msg += f'{side_name(side)}正在被将军，必须先应将。'
            return Reply(msg)

        # 6) 开局叫法（中炮、仙人指路……）
        alias_reply = self._try_alias(game, cmd)
        if alias_reply is not None:
            return alias_reply


        # 规则说明：长将、自然限着、和棋规则等
        if re.search(r'(长将|自然限着|六十回合|60回合|和棋.{0,2}规则|规则是什么|比赛规则|行棋规则|正式规则|和棋规则)', cmd):
            return Reply(RULES_TEXT)

        # 7) 棋子走法规则
        if re.search(r'(马|馬|车|車|炮|砲|相|象|仕|士|帅|帥|将|將|兵|卒).{0,3}(怎么走|怎么吃|怎么走法|走法|规则|能吃|怎么移动|怎么动|威力)', cmd):
            return Reply(self._piece_rule(cmd))

        # 8) 被将军怎么办
        if re.search(r'(被将军|将军了|应将|怎么应将|解将|被将|被将死|将死了怎么办)', cmd):
            return self._handle_check_help(game)

        # 9) 换一个 / 不要这步
        if re.search(r'(换一个|换个|换一步|换招|换种走法|还有别的|还有呢|还有没有|别的选择|其他选择|再想一个|再给我一个|不要这个|不要这步|不要走这步|不走这步|别走这步|这步不行|这个不好|再推荐一个|再推荐)', cmd):
            return self._next_alternative(game)

        # 10) 确认落子：“走”“就这步”
        lead_stripped = strip_lead(cmd)
        if strip_lead(lead_stripped.rstrip('吧啊呀哦嘛啦了')) in CONFIRM_SET or cmd in CONFIRM_SET:
            return self._handle_confirm(game)

        # 11) 听你的 / 你帮我走
        if strip_lead(lead_stripped.rstrip('吧啊呀哦嘛啦')) in ADOPT_SET or lead_stripped in ADOPT_SET:
            return self._handle_adopt(game)

        # 12) 支招 / 提示
        if re.search(
                r'(该.{0,6}(怎么走|怎么下|走哪|走什么|下哪|下什么|如何走|怎么办|走啥|下啥|怎么走好|怎么下好)'
                r'|该我|轮到我走|轮到我下|怎么走好|怎么下好|怎么走比较|怎么下比较|怎么走更|怎么下更|怎么走最|怎么下最'
                r'|走哪步|走哪一?步|走哪好|下哪步|下哪好|走什么好|下什么好|走啥好|下啥好|走啥|下啥'
                r'|推荐一?步|推荐一?下|推荐个|给个?建议|给.{0,2}建议|建议一?下|有什么建议|有啥建议'
                r'|提示|支招|下一步|咋走|咋下|有啥好棋|有什么好棋|有什么好步|有什么招|hint'
                r'|帮我想想|给我出个主意|教教我|我怎么走|我怎么下|走什么|下什么)', cmd):
            return self._handle_hint(game)

        # 13) 对方威胁
        if re.search(r'(威胁|对方.{0,4}(想|要|会|下一步|有什么|怎么走)|对手.{0,4}(想|要|会|下一步)|小心|危险|安全吗|他会怎么走|电脑会怎么走|电脑.{0,2}想|黑方.{0,3}(想|要|会)|红方.{0,3}(想|要|会)|要防什么|防什么)', cmd):
            return self._handle_threat(game)

        # 14) 局面评估
        if re.search(r'(局势|局面.{0,2}(分析|怎么样|如何)|分析.{0,2}局面|谁占优|谁优势|谁赢面|评价|分析一下|打分|评分|现在怎么样|现在如何|我占优|我方.{0,2}(优|好|领先)|形势|优势吗|谁好下|谁好走|好不好下|我领先|领先吗|我优势吗|怎么样现在)', cmd):
            return self._handle_eval(game)

        # 15) 问“为什么”（不含具体着法时 → 解释上一次推荐）
        #     （含具体着法的情况交给下面的着法分析处理）

        # 16) 着法 / 坐标
        mv_reply = self._try_move_command(game, tc, cmd)
        if mv_reply is not None:
            return mv_reply

        if re.search(r'^(为什么|为啥|理由是?|解释|解释一下|怎么说|啥意思|没懂|不懂|没听懂|什么意思)', cmd):
            return self._handle_why(game)

        # 17) 自由问题 → AI（如果配置了）或默认提示
        return self._handle_free_question(game, raw)

    # ------------------------------------------------------------------
    # 各类意图处理
    # ------------------------------------------------------------------
    def _handle_confirm(self, game):
        side = game.turn
        if side not in self.human_sides:
            return Reply(f'现在是{side_name(side)}（电脑）走棋，等它下完再问我吧。')
        mv = self.proposal
        if mv is None:
            return Reply('你想走哪一步？可以先告诉我着法（比如“炮二平五”），或者问我“该我走什么”。')
        if not _is_legal(game, mv):
            self.proposal = None
            return Reply('刚才说的那步现在不能走了，局面有变化，重新问我一次吧。')
        nota = move_to_notation(game.board, mv, side)
        return Reply(f'好，就下 {nota}。', action=('play', mv), highlight=mv, kind=self.proposal_kind)

    def _self_loss(self, game, mv):
        """试走 mv 后是否会让走棋方立即判负（如长将判负），或再循环一次就形成己方长将。"""
        side = game.turn
        try:
            g2 = game.preview(mv)
        except Exception:
            return False
        r = g2.result()
        if r is not None:
            return r.get('winner') == other(side)
        rs = g2.repetition_status()
        return rs['count'] >= 2 and rs['long_side'] == side

    def _choose_hint(self, game, res):
        """从根搜索 scores 里挑第一个不会让己方因长将等立即判负的着法。"""
        best = res.get('move')
        best_score = res.get('score')
        if best is None:
            return None, None
        scores = res.get('scores') or []
        pick = None
        for mv, _sc in scores:
            if self._self_loss(game, mv):
                continue
            pick = mv
            break
        if pick is None or pick == best:
            return best, best_score
        sc, _res2 = self._eval_candidate(game, pick, res.get('depth') or 2)
        return pick, sc

    def _handle_hint(self, game):
        side = game.turn
        if side not in self.human_sides:
            return Reply(f'现在是{side_name(side)}（电脑）走棋，等它下完再问我吧。')
        res = self._run_root(game, time_limit=1.3, max_depth=6)
        best = res['move']
        if best is None:
            return Reply('这盘棋已经结束啦，点“新局”再来一盘吧。')
        score = res['score']
        best, score = self._choose_hint(game, res)
        nota = move_to_notation(game.board, best, side)
        why = self._explain(game.board, side, best, score)
        alts = []
        for mv, _sc in res['scores'][1:4]:
            if self._self_loss(game, mv):
                continue
            try:
                n = move_to_notation(game.board, mv, side)
            except Exception:
                continue
            if n not in alts:
                alts.append(n)
        self._set_proposal(best, 'hint')
        self.last_explain = f'我推荐 {nota}（{self._score_text(score, side)}）：{why}。'
        lines = [f'【建议】{nota} —— {why}。']
        lines.append(f'评估：{self._score_text(score, side)}（我算了 {res["depth"]} 层）。')
        if alts:
            lines.append('其它可考虑：' + '、'.join(alts[:2]) + '。')
        lines.append('回复“走”我就帮你下这步；想看别的主意就回复“换一个”。')
        return Reply('\n'.join(lines), highlight=best, kind='hint')

    def _handle_adopt(self, game):
        side = game.turn
        if side not in self.human_sides:
            return Reply(f'现在是{side_name(side)}（电脑）走棋，等它下完再问我吧。')
        res = self._current_root(game)
        if res is None:
            res = self._run_root(game, time_limit=1.2, max_depth=6)
        best = res['move']
        if best is None:
            return Reply('这盘棋已经结束啦，点“新局”再来一盘吧。')
        best, score = self._choose_hint(game, res)
        nota = move_to_notation(game.board, best, side)
        why = self._explain(game.board, side, best, score, short=True)
        self._set_proposal(best, 'hint')
        self.last_explain = f'我推荐 {nota}（{self._score_text(score, side)}）：{why}。'
        lines = [f'好，听我的：{nota}（{self._score_text(score, side)}）。', f'{why}。']
        scores = res['scores']
        if len(scores) > 1:
            alts = []
            for mv, _sc in scores[1:3]:
                if mv == best or self._self_loss(game, mv):
                    continue
                try:
                    n = move_to_notation(game.board, mv, side)
                except Exception:
                    continue
                if n not in alts:
                    alts.append(n)
            if alts:
                lines.append('其它考虑：' + '、'.join(alts) + '。')
        return Reply('\n'.join(lines), action=('play', best), highlight=best, kind='hint')

    def _next_alternative(self, game):
        side = game.turn
        if side not in self.human_sides:
            return Reply(f'现在是{side_name(side)}（电脑）走棋，等它下完再问我吧。')
        res = self._current_root(game)
        if res is None:
            return Reply('我还没给你出主意呢。先问我“该我走什么”，我再给你几个选择。')
        mv = None
        for cand, _sc in res['scores']:
            if cand not in self.alt_exclude and not self._self_loss(game, cand):
                mv = cand
                break
        if mv is None:
            return Reply('我能想到的主要走法都说完了。你可以直接点棋盘走，或者问我“局势”“对方有什么威胁”。')
        self._set_proposal(mv, 'hint')
        cand_score, _res2 = self._eval_candidate(game, mv, res['depth'])
        nota = move_to_notation(game.board, mv, side)
        why = self._explain(game.board, side, mv, cand_score, short=True)
        self.last_explain = f'备选着法 {nota}（{self._score_text(cand_score, side)}）：{why}。'
        lines = [f'【另一个选择】{nota} —— {self._score_text(cand_score, side)}。', f'{why}。',
                 '回复“走”就下这步；还想换就说“换一个”。']
        return Reply('\n'.join(lines), highlight=mv, kind='hint')

    # ------------------------------------------------------------------
    # 着法分析
    # ------------------------------------------------------------------
    def _try_alias(self, game, cmd):
        for name, nots in OPENING_ALIASES.items():
            if name in cmd:
                for n in nots:
                    hits = find_moves_by_notation(game.board, game.turn, n)
                    if hits:
                        rep = self._handle_move(game, hits[0])
                        prefix = f'“{name}”我按 {move_to_notation(game.board, hits[0], game.turn)} 来理解。\n'
                        rep.text = prefix + rep.text
                        return rep
                return Reply(f'“{name}”常见的走法（{"、".join(nots)}）现在走不了，可能棋子已经动过或位置不对。')
        return None

    def _try_move_command(self, game, tc, cmd):
        """处理文本里的标准记谱 / ICCS 坐标着法。返回 Reply 或 None（没找到着法）。"""
        prefer_opp = any(k in cmd for k in ('如果', '假如', '要是', '假设', '若', '对方', '对手', '电脑'))
        side = game.turn
        opp = other(side)

        tok = extract_move_token(tc)
        if tok is not None:
            if prefer_opp:
                opp_hits = find_moves_by_notation(game.board, opp, tok)
                if opp_hits:
                    return self._handle_if_opponent(game, opp_hits[0])
            hits = find_moves_by_notation(game.board, side, tok)
            if hits and side == BLACK and notation_style(tok) == RED:
                # 黑方回合却用了红方习惯的记谱（如“兵七进一”）→ 多半是在问对方这步
                opp_hits = find_moves_by_notation(game.board, opp, tok)
                if opp_hits:
                    return self._handle_if_opponent(game, opp_hits[0])
            if hits:
                return self._handle_move(game, hits[0])
            opp_hits = find_moves_by_notation(game.board, opp, tok)
            if opp_hits:
                return self._handle_if_opponent(game, opp_hits[0])
            return self._illegal_move_reply(game, tok)
        mv = extract_iccs(tc)
        if mv is not None:
            legal = gen_legal_moves(game.board, side)
            if mv in legal:
                return self._handle_move(game, mv)
            opp_legal = gen_legal_moves(game.board, opp)
            if mv in opp_legal:
                return self._handle_if_opponent(game, mv)
            return Reply('这个坐标着法现在走不了（不符合规则或位置不对）。也可以用中文记谱，比如“炮二平五”。')
        return None

    def _illegal_move_reply(self, game, tok):
        side = game.turn
        if side not in self.human_sides:
            return Reply(f'现在是{side_name(side)}（电脑）走棋，等它下完再告诉我你想怎么走吧。')
        legal = gen_legal_moves(game.board, side)
        sample = '、'.join(move_to_notation(game.board, m, side) for m in legal[:6])
        msg = (f'按现在的局面，{side_name(side)}走不了 “{tok}”。可能是：这枚棋子不在这条线上、'
               f'不符合它的走法，或者这样走会让自己的帅/将被将军。')
        if legal:
            msg += f'\n{side_name(side)}现在能走的例如：{sample} 等。'
        return Reply(msg)

    def _eval_candidate(self, game, mv, root_depth):
        """评估某一具体着法（走棋方视角分数, 对手应手搜索结果）。"""
        side = game.turn
        opp = other(side)
        after = apply_move(game.board, mv)
        if not gen_legal_moves(after, opp):
            return MATE, None
        d = max(1, min(int(root_depth or 2), 6) - 1)
        res2 = ai_engine.search(after, opp, max_depth=d, time_limit=0.75)
        return -res2['score'], res2

    def _handle_move(self, game, mv):
        side = game.turn
        if side not in self.human_sides:
            return Reply(f'现在是{side_name(side)}（电脑）走棋，等它下完再告诉我你想怎么走吧。')
        res = self._run_root(game, time_limit=1.0, max_depth=6)
        best = res['move']
        best_score = res['score']
        depth = res['depth']
        if best is None:
            return Reply('这盘棋已经结束啦。')
        nota = move_to_notation(game.board, mv, side)
        best_nota = move_to_notation(game.board, best, side)

        if mv == best:
            cand_score = best_score
            res2 = None
            opp = other(side)
            after = apply_move(game.board, mv)
            if gen_legal_moves(after, opp):
                res2 = ai_engine.search(after, opp, max_depth=max(1, min(depth, 4) - 1),
                                              time_limit=0.6)
        else:
            cand_score, res2 = self._eval_candidate(game, mv, depth)
            after = apply_move(game.board, mv)

        # 结论
        if best_score >= MATE_THRESHOLD and cand_score >= MATE_THRESHOLD:
            verdict = '✅ 这是杀棋！对方无法解救'
        elif cand_score >= MATE_THRESHOLD:
            verdict = '✅ 绝杀！好棋'
        elif best_score >= MATE_THRESHOLD:
            verdict = f'❌ 可惜！你错过了杀棋，走 {best_nota} 可以直接将死对方'
        else:
            loss = best_score - cand_score
            if mv == best or loss <= 15:
                verdict = '✅ 好棋，和引擎首选一致' if mv == best else '✅ 好棋，和引擎首选差不多好'
            elif loss < 60:
                verdict = '👍 可行的一步，只是比首选稍逊'
            elif loss < 150:
                verdict = '🤔 不算太好，有更好的走法'
            elif loss < 350:
                verdict = '⚠️ 失误，这样走会明显吃亏'
            else:
                verdict = '❌ 大漏着，这样走很危险'

        lines = [f'【评估】{nota}：{verdict}']
        score_line = f'评分：走这步后 {self._score_text(cand_score, side)}'
        if mv != best and best_score < MATE_THRESHOLD and cand_score < MATE_THRESHOLD:
            loss = best_score - cand_score
            if loss > 15:
                score_line += f'；引擎首选 {best_nota}（{self._score_text(best_score, side)}，比它高约 {loss / 100:.1f}）'
            else:
                score_line += f'；引擎首选 {best_nota}（{self._score_text(best_score, side)}）'
        elif mv != best:
            score_line += f'；引擎首选 {best_nota}（{self._score_text(best_score, side)}）'
        lines.append(score_line + '。')

        why = self._explain(game.board, side, mv, cand_score)
        lines.append('这步的作用：' + why + '。')
        if res2 is not None and res2['move'] is not None:
            opp = other(side)
            opp_nota = move_to_notation(after, res2['move'], opp)
            why2 = self._explain(after, opp, res2['move'], -cand_score, short=True)
            lines.append(f'走完后，对方最可能走 {opp_nota}（{why2}）。')

        self._set_proposal(mv, 'proposal')
        self.last_explain = (f'你问的 {nota}：{verdict}，{why}。' +
                             (f'引擎更推荐 {best_nota}（{self._score_text(best_score, side)}）。' if mv != best else ''))
        if mv != best:
            lines.append(f'要下这步就回复“走”或直接点棋盘；想听引擎首选就回复“听你的”，想要别的建议就回复“换一个”。')
        else:
            lines.append('要下这步就回复“走”或直接点棋盘。')
        return Reply('\n'.join(lines), highlight=mv, kind='proposal')

    def _handle_if_opponent(self, game, opp_mv):
        """预演：如果对方走某步，我该怎么应对。"""
        side = game.turn
        opp = other(side)
        nota = move_to_notation(game.board, opp_mv, opp)
        after = apply_move(game.board, opp_mv)
        act = self._explain(game.board, opp, opp_mv, 0, short=True)
        if not gen_legal_moves(after, side):
            how = '被将死' if in_check(after, side) else '困毙（无棋可走）'
            return Reply(f'【预演】如果对方走 {nota}（{act}），你会{how}！一定要提前防备这步。')
        res = ai_engine.search(after, side, max_depth=4, time_limit=0.9)
        our_mv = res['move']
        our_nota = move_to_notation(after, our_mv, side)
        why = self._explain(after, side, our_mv, res['score'], short=True)
        self._set_proposal(our_mv, 'hint')
        self.last_explain = f'如果对方走 {nota}，你最好走 {our_nota}（{self._score_text(res["score"], side)}）：{why}。'
        lines = [f'【预演】如果对方走 {nota}（{act}），你最好的应对是 {our_nota}：{why}。',
                 f'应对后：{self._score_text(res["score"], side)}。回复“走”就下 {our_nota}。']
        return Reply('\n'.join(lines), highlight=our_mv, kind='hint')

    # ------------------------------------------------------------------
    # 威胁 / 评估 / 应将 / 规则 / 为什么
    # ------------------------------------------------------------------
    def _handle_threat(self, game):
        side = game.turn
        opp = other(side)
        if game.in_check(side):
            return Reply(f'提醒：{side_name(side)}现在正被将军！眼前最要紧的是先应将（可以问我“我被将军了怎么办”）。')
        res = ai_engine.search(game.board, opp, max_depth=3, time_limit=0.8)
        mv = res['move']
        if mv is None:
            return Reply('对方已经没有棋可以走了。')
        nota = move_to_notation(game.board, mv, opp)
        after = apply_move(game.board, mv)
        bits = []
        cap = game.board[mv[2] * 9 + mv[3]]
        if cap != '.':
            bits.append(f'吃掉你的{_cn_piece(cap)}')
        if not gen_legal_moves(after, side):
            bits.append('直接将死你' if in_check(after, side) else '让你无棋可走')
        elif in_check(after, side):
            bits.append('将军，你必须应将')
        if not bits:
            bits.append('抢占要道、压制你的子力')
        lines = [f'【对方威胁】如果轮到{side_name(opp)}走，它最想走 {nota}：{"，".join(bits)}。']
        if not gen_legal_moves(after, side):
            lines.append('这步很危险！你需要提前防守：可以先把帅/将的出路让开、拦住对方的棋子，或者抢先将军。')
            return Reply('\n'.join(lines))
        res2 = ai_engine.search(after, side, max_depth=3, time_limit=0.6)
        reply_mv = res2['move']
        reply_nota = move_to_notation(after, reply_mv, side)
        why = self._explain(after, side, reply_mv, res2['score'], short=True)
        self._set_proposal(reply_mv, 'hint')
        self.last_explain = f'对方想走 {nota}，你最好先走 {reply_nota}：{why}。'
        lines.append(f'应对参考：{reply_nota}（{self._score_text(res2["score"], side)}）——{why}。')
        lines.append('回复“走”就下这个应对。')
        return Reply('\n'.join(lines), highlight=reply_mv, kind='hint')

    def _handle_eval(self, game):
        side = game.turn
        res = ai_engine.search(game.board, side, max_depth=4, time_limit=0.8)
        sc = res['score']
        red_score = sc if side == RED else -sc
        lines = [f'【局面评估】{self._eval_phrase(red_score)}（红方视角评分 {red_score / 100:+.1f}，1.0 约等于一个兵的价值）。']
        lines.append('子力：' + self._material_text(game.board))
        if game.in_check(side):
            lines.append(f'注意：{side_name(side)}正在被将军，必须先应将。')
        mv = res['move']
        if mv is not None:
            nota = move_to_notation(game.board, mv, side)
            why = self._explain(game.board, side, mv, sc, short=True)
            lines.append(f'{side_name(side)}目前最好的一步参考：{nota}（{why}）。想看详细建议可以问我“该我走什么”。')
        return Reply('\n'.join(lines))

    def _handle_check_help(self, game):
        side = game.turn
        if not game.in_check(side):
            return Reply(f'现在{side_name(side)}没有被将军，不用担心。')
        legal = gen_legal_moves(game.board, side)
        if not legal:
            return Reply(f'{side_name(side)}被将军且无棋可走，这盘棋已经结束了。')
        res = ai_engine.search(game.board, side, max_depth=3, time_limit=0.6)
        best = res['move']
        names = [move_to_notation(game.board, m, side) for m in legal]
        lines = [f'{side_name(side)}正在被将军，这一步必须先把帅/将保住（消将）。']
        if best is not None:
            best_nota = move_to_notation(game.board, best, side)
            why = self._explain(game.board, side, best, res['score'], short=True)
            lines.append(f'推荐应法：{best_nota} —— {why}。')
            self._set_proposal(best, 'hint')
            self.last_explain = f'应将推荐 {best_nota}：{why}。'
        lines.append('可以应将的着法有：' + '、'.join(names[:10]) + (' 等。' if len(names) > 10 else '。'))
        if best is not None:
            lines.append('回复“走”就下推荐的应法。')
        return Reply('\n'.join(lines), highlight=best, kind='hint')

    def _handle_why(self, game):
        if self.last_explain:
            return Reply('理由：' + self.last_explain + '\n想换个着法就回复“换一个”，想走就回复“走”。')
        return Reply('你想问哪一步为什么呀？可以直接说一步棋（比如“炮二平五”），我会把这步的好坏和理由讲给你听。')

    def _piece_rule(self, cmd):
        out = []
        for chars, text in PIECE_RULES:
            if any(ch in cmd for ch in chars):
                out.append('· ' + text)
        if not out:
            return '你想问哪个棋子的走法？可以问“马怎么走”“炮怎么吃”这样的问题。'
        return '\n'.join(out)

    def _handle_free_question(self, game, raw):
        if self.llm is None:
            return Reply(FALLBACK_TEXT)
        side = game.turn
        hint = None
        try:
            res = ai_engine.search(game.board, side, max_depth=3, time_limit=0.6)
            if res['move'] is not None:
                hint = f'{move_to_notation(game.board, res["move"], side)}（本地快算推荐，仅供参考）'
        except Exception:
            hint = None
        # 提示“正在问 AI”放在本地快算之后：状态栏显示它时，说明已进入纯网络等待
        self._emit_status('正在问 AI，请稍候…')
        try:
            text = self.llm.ask_with_context(raw, game, hint=hint)
        except Exception as e:
            return Reply(f'问 AI 的时候出了点问题：{e}\n可以先检查“AI设置”里的接口地址、模型和密钥；本地教练也可以直接回答“提示”“局势”“对方有什么威胁”等问题。')
        finally:
            self._emit_status(None)
        if not text:
            return Reply('AI 没有返回内容，请稍后再试一次。')
        return Reply(text)

    # ------------------------------------------------------------------
    # 文本生成工具
    # ------------------------------------------------------------------
    def _eval_phrase(self, red_score):
        if red_score >= 450:
            return '红方明显占优'
        if red_score >= 150:
            return '红方占优'
        if red_score >= 45:
            return '红方稍好'
        if red_score > -45:
            return '双方大致均势'
        if red_score > -150:
            return '黑方稍好'
        if red_score > -450:
            return '黑方占优'
        return '黑方明显占优'

    def _score_text(self, score, mover_side):
        """score 为走棋方视角分数，转成“谁优/多少步杀”的说明。"""
        if score >= MATE_THRESHOLD:
            n = max(1, (MATE - score + 1) // 2)
            return f'{side_name(mover_side)}必胜，约 {n} 步内将死对方'
        if score <= -MATE_THRESHOLD:
            n = max(1, (MATE + score + 1) // 2)
            return f'{side_name(other(mover_side))}约 {n} 步内可将死{side_name(mover_side)}'
        red_score = score if mover_side == RED else -score
        return f'{self._eval_phrase(red_score)}（{red_score / 100:+.1f}）'

    def _explain(self, board, side, mv, score, short=False):
        """解释一步棋的作用，返回不带句号的短语。"""
        fr, fc, tr, tc = mv
        p = board[fr * 9 + fc]
        if p == '.':
            return '调整子力'
        t = p.upper()
        cap = board[tr * 9 + tc]
        name = DISPLAY[p]
        parts = []
        if cap != '.':
            parts.append(f'吃掉对方的{DISPLAY[cap]}')
        after = apply_move(board, mv)
        opp = other(side)
        gives_check = in_check(after, opp)
        if not gen_legal_moves(after, opp):
            parts.append('直接将死对方' if gives_check else '让对方无棋可走（困毙）')
        elif gives_check:
            parts.append('将军，对方必须先应将')
        if t == 'C':
            if tr == fr and tc == 4 and fr >= 7:
                parts.append('架中炮，瞄准对方中路，同时给马、车让路')
            elif tr == fr and tc == 4:
                parts.append('炮镇中路，牵制对方')
            elif fr == tr and abs(tc - fc) <= 2 and fc in (1, 7) and tr >= 7:
                parts.append('平炮占好位置，牵制对方')
            elif cap == '.':
                parts.append('炮占好位置，牵制对方')
        elif t == 'N':
            parts.append('马跳出来，加快出子')
        elif t == 'R':
            parts.append('车出动到要道，直线施压')
        elif t == 'P':
            if (side == RED and tr <= 4) or (side == BLACK and tr >= 5):
                parts.append(f'{name}过河，扩大活动空间')
            else:
                parts.append(f'挺{name}，活通马路')
        elif t in ('A', 'B'):
            parts.append('巩固防守')
        elif t == 'K':
            parts.append('调整帅/将的位置')
        if not parts:
            parts.append('调整子力位置')
        if short:
            return '，'.join(parts[:2])
        return '，'.join(parts)

    def _material_text(self, board):
        order = [('R', '车'), ('N', '马'), ('C', '炮'), ('P', '兵'), ('A', '仕'), ('B', '相')]
        parts = []
        for side in (RED, BLACK):
            cnt = {t: 0 for t, _ in order}
            for p in board:
                if p == '.':
                    continue
                if (p.isupper() and side == RED) or (p.islower() and side == BLACK):
                    if p.upper() in cnt:
                        cnt[p.upper()] += 1
            names = {'A': '仕' if side == RED else '士',
                     'B': '相' if side == RED else '象',
                     'P': '兵' if side == RED else '卒'}
            seg = []
            for t, nm in order:
                n = cnt[t]
                if n:
                    seg.append(f'{names.get(t, nm)}{n}')
            parts.append(f'{side_name(side)} ' + ' '.join(seg))
        return '；'.join(parts)


def _is_legal(game, mv):
    try:
        return mv in gen_legal_moves(game.board, game.turn)
    except Exception:
        return False
