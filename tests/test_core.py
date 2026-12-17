# -*- coding: utf-8 -*-
"""核心逻辑自测：python -m unittest discover -s tests -v （在“象棋助手”目录下运行）"""

import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import rules
import engine
import llm as llm_mod
from rules import (RED, BLACK, other, move_to_notation, find_moves_by_notation,
                   extract_move_token, extract_iccs, to_fen, parse_fen)
from game import Game
from coach import Coach


def make_board(pieces, turn=RED):
    """pieces: {(r, c): 'K'/'k'/...} → (board, turn)"""
    board = ['.'] * 90
    for (r, c), p in pieces.items():
        board[r * 9 + c] = p
    return board, turn


def game_from(pieces, turn=RED):
    board, t = make_board(pieces, turn)
    return Game(to_fen(board, t))


def targets(moves, fr, fc):
    return sorted((tr, tc) for (r, c, tr, tc) in moves if r == fr and c == fc)


class TestRules(unittest.TestCase):
    def test_initial_position(self):
        g = Game()
        self.assertEqual(len(g.legal_moves()), 44)          # 象棋开局红方 44 种合法着法
        self.assertEqual(g.board.count('.') + sum(p.isupper() for p in g.board if p != '.') + sum(p.islower() for p in g.board if p != '.'), 90)
        self.assertEqual(sum(p.isupper() for p in g.board if p != '.'), 16)
        self.assertEqual(sum(p.islower() for p in g.board if p != '.'), 16)
        self.assertFalse(g.in_check(RED))
        self.assertFalse(g.in_check(BLACK))
        # FEN 往返
        g.make_move((7, 7, 7, 4))
        b, t = parse_fen(g.fen())
        self.assertEqual(b, g.board)
        self.assertEqual(t, BLACK)

    def test_notation_red_initial(self):
        g = Game()
        b = g.board
        self.assertEqual(move_to_notation(b, (7, 7, 7, 4), RED), '炮二平五')
        self.assertEqual(move_to_notation(b, (7, 1, 7, 4), RED), '炮八平五')
        self.assertEqual(move_to_notation(b, (9, 7, 7, 6), RED), '马二进三')
        self.assertEqual(move_to_notation(b, (9, 1, 7, 2), RED), '马八进七')
        self.assertEqual(move_to_notation(b, (9, 0, 8, 0), RED), '车九进一')
        self.assertEqual(move_to_notation(b, (6, 2, 5, 2), RED), '兵七进一')
        self.assertEqual(move_to_notation(b, (6, 6, 5, 6), RED), '兵三进一')
        self.assertEqual(move_to_notation(b, (9, 6, 7, 4), RED), '相三进五')
        self.assertEqual(move_to_notation(b, (9, 5, 8, 4), RED), '仕四进五')
        self.assertEqual(move_to_notation(b, (9, 4, 8, 4), RED), '帅五进一')

    def test_notation_black_initial(self):
        g = Game()
        b = g.board
        self.assertEqual(move_to_notation(b, (0, 7, 2, 6), BLACK), '马8进7')
        self.assertEqual(move_to_notation(b, (0, 1, 2, 2), BLACK), '马2进3')
        self.assertEqual(move_to_notation(b, (2, 1, 2, 4), BLACK), '炮2平5')
        self.assertEqual(move_to_notation(b, (3, 6, 4, 6), BLACK), '卒7进1')
        self.assertEqual(move_to_notation(b, (0, 0, 1, 0), BLACK), '车1进1')

    def test_notation_front_back(self):
        # 同一列两辆红车：前车 / 后车
        g = game_from({(9, 5): 'K', (0, 3): 'k', (3, 4): 'R', (7, 4): 'R'})
        front = (3, 4, 2, 4)
        back = (7, 4, 6, 4)
        self.assertEqual(move_to_notation(g.board, front, RED), '前车进一')
        self.assertEqual(move_to_notation(g.board, back, RED), '后车进一')
        self.assertEqual(find_moves_by_notation(g.board, RED, '前车进一'), [front])
        self.assertEqual(find_moves_by_notation(g.board, RED, '后车进一'), [back])
        # 同列同种子必须用前/后，不能用“车四进一”这种含糊说法
        self.assertEqual(find_moves_by_notation(g.board, RED, '车四进一'), [])

    def test_parse_natural_and_iccs(self):
        self.assertEqual(extract_move_token('我想走炮二平五，行不行？'), '炮二平五')
        self.assertEqual(extract_move_token('走 马8进7 吧'), '马8进7')
        self.assertEqual(extract_move_token('炮2平5怎么样'), '炮2平5')
        self.assertEqual(extract_move_token('炮２平５'), '炮２平５')
        self.assertEqual(extract_move_token('前炮进三'), '前炮进三')
        self.assertIsNone(extract_move_token('今天天气不错'))
        g = Game()
        self.assertEqual(find_moves_by_notation(g.board, RED, '炮二平五'), [(7, 7, 7, 4)])
        self.assertEqual(find_moves_by_notation(g.board, RED, '炮2平5'), [(7, 7, 7, 4)])
        self.assertEqual(find_moves_by_notation(g.board, BLACK, '马8进7'), [(0, 7, 2, 6)])
        self.assertEqual(find_moves_by_notation(g.board, BLACK, '马八进七'), [(0, 7, 2, 6)])
        self.assertEqual(find_moves_by_notation(g.board, RED, '马二进五'), [])
        self.assertEqual(extract_iccs('h2e2'), (7, 7, 7, 4))
        self.assertIn((7, 7, 7, 4), g.legal_moves())
        self.assertEqual(rules.notation_style('炮二平五'), RED)
        self.assertEqual(rules.notation_style('马8进7'), BLACK)

    def test_horse_leg(self):
        g = game_from({(9, 4): 'K', (0, 3): 'k', (9, 1): 'N', (8, 1): 'P'}, RED)
        tg = targets(g.legal_moves(), 9, 1)
        self.assertIn((8, 3), tg)          # 往上左跳：马腿在 (8,1) 被挡，但 (9,1)→(8,3) 的马腿是 (9,2)
        self.assertNotIn((7, 0), tg)       # 马腿 (8,1) 被挡住
        self.assertNotIn((7, 2), tg)

    def test_elephant(self):
        # 红相在 (5,2)：可以退到 (7,0)/(7,4)，不能过河到 (3,0)/(3,4)
        g = game_from({(9, 4): 'K', (0, 3): 'k', (5, 2): 'B'}, RED)
        tg = targets(g.legal_moves(), 5, 2)
        self.assertEqual(tg, [(7, 0), (7, 4)])
        # 塞象眼
        g = game_from({(9, 4): 'K', (0, 3): 'k', (5, 2): 'B', (6, 1): 'P'}, RED)
        tg = targets(g.legal_moves(), 5, 2)
        self.assertEqual(tg, [(7, 4)])

    def test_cannon_needs_screen(self):
        # 红炮 (7,1)，黑车 (2,1)：中间无炮架不能吃；有炮架（(5,1) 任意子）才能吃
        g = game_from({(9, 4): 'K', (0, 3): 'k', (7, 1): 'C', (2, 1): 'r'}, RED)
        self.assertNotIn((2, 1), targets(g.legal_moves(), 7, 1))
        g = game_from({(9, 4): 'K', (0, 3): 'k', (7, 1): 'C', (2, 1): 'r', (5, 1): 'P'}, RED)
        self.assertIn((2, 1), targets(g.legal_moves(), 7, 1))

    def test_pawn(self):
        # 红兵未过河：只能向前
        g = game_from({(9, 4): 'K', (0, 3): 'k', (6, 0): 'P'}, RED)
        self.assertEqual(targets(g.legal_moves(), 6, 0), [(5, 0)])
        # 红兵过河：可向前、左右
        g = game_from({(9, 4): 'K', (0, 3): 'k', (4, 4): 'P'}, RED)
        self.assertEqual(targets(g.legal_moves(), 4, 4), [(3, 4), (4, 3), (4, 5)])
        # 黑卒过河后也可左右
        g = game_from({(9, 4): 'K', (0, 3): 'k', (5, 4): 'p'}, BLACK)
        self.assertEqual(targets(g.legal_moves(), 5, 4), [(5, 3), (5, 5), (6, 4)])

    def test_king_palace_and_facing(self):
        # 帅只能在九宫内
        g = game_from({(9, 4): 'K', (0, 3): 'k'}, RED)
        self.assertEqual(targets(g.legal_moves(), 9, 4), [(8, 4), (9, 5)])
        # 将帅照面：红车在 (8,4) 挡着，移开就不合法
        g = game_from({(9, 4): 'K', (0, 4): 'k', (8, 4): 'R'}, RED)
        tg = targets(g.legal_moves(), 8, 4)
        self.assertIn((7, 4), tg)
        self.assertNotIn((8, 0), tg)

    def test_check_detection(self):
        # 黑车正将红帅
        g = game_from({(9, 4): 'K', (0, 0): 'k', (5, 4): 'r'}, RED)
        self.assertTrue(g.in_check(RED))
        # 红马将军（马腿不被挡）
        g = game_from({(9, 4): 'K', (0, 3): 'k', (2, 4): 'N'}, BLACK)
        self.assertTrue(g.in_check(BLACK))
        # 红炮隔子将军
        g = game_from({(9, 4): 'K', (0, 3): 'k', (4, 3): 'C', (2, 3): 'P'}, BLACK)
        self.assertTrue(g.in_check(BLACK))
        g = game_from({(9, 4): 'K', (0, 3): 'k', (4, 3): 'C'}, BLACK)
        self.assertFalse(g.in_check(BLACK))


class TestGame(unittest.TestCase):
    def test_make_undo(self):
        g = Game()
        fen0 = g.fen()
        e = g.make_move((7, 7, 7, 4))
        self.assertEqual(e['notation'], '炮二平五')
        self.assertEqual(g.turn, BLACK)
        self.assertNotEqual(g.fen(), fen0)
        g.make_move((0, 7, 2, 6))
        self.assertEqual(g.turn, RED)
        g.undo()
        self.assertEqual(g.turn, BLACK)
        self.assertEqual(g.last_move, (7, 7, 7, 4))
        g.undo()
        self.assertEqual(g.fen(), fen0)
        self.assertEqual(g.last_move, None)
        self.assertIsNone(g.undo())
        with self.assertRaises(ValueError):
            g.make_move((0, 7, 2, 6))  # 轮到红方，不能替黑方走

    def test_checkmate_result(self):
        g = Game('4k3R/R8/9/9/9/9/9/9/9/3K5 b')
        r = g.result()
        self.assertEqual(r['winner'], RED)
        self.assertEqual(r['reason'], '将死')

    def test_clone_independent(self):
        g = Game()
        g.make_move((7, 7, 7, 4))
        c = g.clone()
        c.make_move((0, 7, 2, 6))
        self.assertEqual(len(g.history), 1)
        self.assertEqual(len(c.history), 2)
        self.assertEqual(g.turn, BLACK)
        self.assertEqual(c.turn, RED)

    def test_threefold_repetition(self):
        g = Game('5k3/9/9/9/9/9/9/9/9/3K5 w')
        cycle = [(9, 3, 8, 3), (0, 5, 1, 5), (8, 3, 9, 3), (1, 5, 0, 5)]
        for mv in cycle:
            g.make_move(mv)
        self.assertIsNone(g.result())
        for mv in cycle:
            g.make_move(mv)
        r = g.result()
        self.assertIsNotNone(r)
        self.assertIsNone(r['winner'])
        self.assertIn('和棋', r['text'])
        g.undo()
        self.assertIsNone(g.result())


class TestEngine(unittest.TestCase):
    def test_free_capture(self):
        g = Game('5k3/9/4r4/9/9/4R4/9/9/9/3K5 w')
        res = engine.Engine().search(g.board, RED, max_depth=2, time_limit=2.0)
        self.assertEqual(res['move'], (5, 4, 2, 4))  # 白吃黑车
        self.assertGreater(res['score'], 800)
        self.assertGreaterEqual(res['depth'], 1)
        self.assertEqual(len(res['scores']), len(g.legal_moves()))

    def test_mate_in_one(self):
        # 红方有一步杀：炮六平五 / 炮五进一 都能致胜
        g = Game('4k4/3P1P3/4C4/9/9/9/3C5/9/9/4K4 w')
        res = engine.Engine().search(g.board, RED, max_depth=3, time_limit=3.0)
        self.assertGreater(res['score'], engine.MATE_THRESHOLD)
        self.assertIn(res['move'], [(6, 3, 6, 4), (2, 4, 1, 4)])
        g.make_move(res['move'])
        self.assertEqual(g.result()['winner'], RED)

    def test_engine_avoids_losing_cannon(self):
        # 开局红方不应走 炮八进七（被黑车吃回，亏）
        g = Game()
        res = engine.Engine().search(g.board, RED, max_depth=2, time_limit=2.0)
        self.assertNotEqual(res['move'], (7, 1, 0, 1))
        self.assertGreaterEqual(res['score'], -10)

    def test_no_moves_returns_none(self):
        g = Game('4k3R/R8/9/9/9/9/9/9/9/3K5 b')
        res = engine.Engine().search(g.board, BLACK, max_depth=2, time_limit=1.0)
        self.assertIsNone(res['move'])


class TestCoach(unittest.TestCase):
    def _apply(self, coach, game, reply):
        if reply.action and reply.action[0] == 'play':
            game.make_move(reply.action[1])
            coach.on_position_changed()

    def test_evaluate_confirm_and_hint(self):
        g = Game()
        c = Coach()
        r = c.respond('炮二平五行不行', g)
        self.assertIn('【评估】炮二平五', r.text)
        self.assertEqual(c.proposal, (7, 7, 7, 4))
        self.assertEqual(r.highlight, (7, 7, 7, 4))
        self.assertEqual(r.kind, 'proposal')

        r = c.respond('走', g)
        self.assertEqual(r.action, ('play', (7, 7, 7, 4)))
        self._apply(c, g, r)
        self.assertEqual(g.turn, BLACK)

        # 轮到电脑（黑方）时，红方棋友问提示 → 提示等待
        r = c.respond('该我走什么', g)
        self.assertIn('电脑', r.text)
        self.assertIsNone(r.action)

    def test_alias_and_if_opponent(self):
        g = Game()
        c = Coach()
        c.human_sides = {RED, BLACK}
        r = c.respond('我想走中炮', g)
        self.assertIn('炮二平五', r.text)
        self.assertEqual(c.proposal, (7, 7, 7, 4))

        r = c.respond('如果对方走马8进7', g)
        self.assertIn('【预演】', r.text)
        self.assertIn('马8进7', r.text)
        self.assertIsNotNone(c.proposal)
        self.assertIn(c.proposal, g.legal_moves())

        # 红方走一步后轮到黑方，黑方棋友用红方记谱“兵七进一” → 按红方威胁预演
        r = c.respond('走', g)
        self._apply(c, g, r)
        self.assertEqual(g.turn, BLACK)
        r = c.respond('兵七进一', g)
        self.assertIn('【预演】', r.text)

    def test_hint_alternative_and_eval(self):
        g = Game()
        c = Coach()
        c.human_sides = {RED, BLACK}
        r = c.respond('该我走什么', g)
        self.assertIn('【建议】', r.text)
        first = c.proposal
        self.assertIsNotNone(first)
        self.assertIn(first, g.legal_moves())
        self.assertEqual(r.highlight, first)

        r = c.respond('换一个', g)
        self.assertIn('【另一个选择】', r.text)
        self.assertNotEqual(c.proposal, first)
        self.assertIn(c.proposal, g.legal_moves())

        r = c.respond('局势怎么样', g)
        self.assertIn('【局面评估】', r.text)
        self.assertIn('子力：', r.text)

        r = c.respond('对方有什么威胁', g)
        self.assertIn('【对方威胁】', r.text)

    def test_illegal_and_piece_rules(self):
        g = Game()
        c = Coach()
        r = c.respond('我想走马二进五', g)
        self.assertIn('走不了', r.text)
        r = c.respond('马怎么走', g)
        self.assertIn('日', r.text)
        r = c.respond('炮怎么吃', g)
        self.assertIn('炮架', r.text)
        r = c.respond('帮助', g)
        self.assertIn('悔棋', r.text)
        r = c.respond('随便说点什么吧', g)
        self.assertIn('没太听懂', r.text)

    def test_commands_undo_new_and_adopt(self):
        g = Game()
        c = Coach()
        c.human_sides = {RED, BLACK}
        r = c.respond('悔棋', g)
        self.assertEqual(r.action, ('undo',))
        r = c.respond('重来', g)
        self.assertEqual(r.action, ('new',))

        r = c.respond('听你的', g)
        self.assertEqual(r.action[0], 'play')
        self.assertIn(r.action[1], g.legal_moves())
        self.assertIsNotNone(r.highlight)

        # 拒绝不合法的具体着法；accept 合法着法并用“走”确认
        g2 = Game()
        c2 = Coach()
        r = c2.respond('兵七进一', g2)
        self.assertIn('【评估】兵七进一', r.text)
        r = c2.respond('就这步吧', g2)
        self.assertEqual(r.action, ('play', (6, 2, 5, 2)))


class TestLLM(unittest.TestCase):
    def test_config_and_share_text(self):
        g = Game()
        cfg = llm_mod.load_config(os.path.join(HERE, '_no_such_config.json'))
        self.assertEqual(cfg['base_url'], llm_mod.DEFAULT_CONFIG['base_url'])
        self.assertFalse(llm_mod.config_enabled(cfg))
        text = llm_mod.build_share_text(g)
        self.assertIn('FEN：', text)
        self.assertIn('红方', text)

    def test_client_against_local_server(self):
        captured = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get('Content-Length', '0'))
                body = json.loads(self.rfile.read(length).decode('utf-8'))
                captured['body'] = body
                captured['auth'] = self.headers.get('Authorization')
                resp = json.dumps({'choices': [{'message': {'content': '建议走炮二平五。'}}]}).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(resp)))
                self.end_headers()
                self.wfile.write(resp)

            def log_message(self, *args):
                pass

        srv = HTTPServer(('127.0.0.1', 0), Handler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            client = llm_mod.LLMClient({'base_url': f'http://127.0.0.1:{port}/v1',
                                        'model': 'test-model', 'api_key': 'sk-test'})
            g = Game()
            answer = client.ask_with_context('我该怎么走', g, hint='炮二平五')
            self.assertEqual(answer, '建议走炮二平五。')
            self.assertEqual(captured['auth'], 'Bearer sk-test')
            self.assertEqual(captured['body']['model'], 'test-model')
            self.assertTrue(captured['body']['messages'][0]['content'].startswith('你是一位'))
            user_msg = captured['body']['messages'][1]['content']
            self.assertIn('FEN：', user_msg)
            self.assertIn('我该怎么走', user_msg)
            self.assertIn('炮二平五', user_msg)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
