# -*- coding: utf-8 -*-
"""可选的 AI 问答：接入任意 OpenAI 兼容的 /chat/completions 接口（仅用标准库）。

不配置 API Key 时完全不联网，软件使用本地教练。
"""

import json
import urllib.error
import urllib.request

from rules import side_name, board_diagram

DEFAULT_CONFIG = {
    'base_url': 'https://api.deepseek.com/v1',
    'model': 'deepseek-chat',
    'api_key': '',
}

SYSTEM_PROMPT = """你是一位耐心、专业的中国象棋教练，正在陪一位初中级水平的棋友下棋。棋友会一边下棋一边向你提问，比如“我想走炮二平五行不行”“现在该走什么”“对方这个阵型怎么破”。

请遵守：
1. 用简体中文回答，口语化、简短，先给结论再给理由，控制在 200 字以内。
2. 提到着法时使用标准中国象棋记谱（如“炮二平五”“马8进7”），并说明理由（吃子、将军、出子、占位、防守等）。
3. 局面以我提供的文字棋盘为准：红方在下（帅），黑方在上（将）；从上到下是第 0~9 行，从左到右是 a~i 列，同时附有 FEN。
4. 如果棋友想走的着法不好，直接但友好地指出，并给出更好的选择。
5. 不要编造不存在的棋子或走法；建议优先参考给出的“本地引擎推荐”。"""


def load_config(path):
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        for k in cfg:
            if k in data and isinstance(data[k], str):
                cfg[k] = data[k].strip()
    except Exception:
        pass
    if not cfg['base_url']:
        cfg['base_url'] = DEFAULT_CONFIG['base_url']
    if not cfg['model']:
        cfg['model'] = DEFAULT_CONFIG['model']
    return cfg


def save_config(path, cfg):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def config_enabled(cfg):
    return bool(cfg.get('api_key') and cfg.get('base_url') and cfg.get('model'))


def build_context(game, hint=None):
    """生成当前局面的文字说明（给 AI 或复制到剪贴板用）。"""
    side = game.turn
    recent = game.history[-12:]
    moves_txt = ' '.join(e['notation'] for e in recent) if recent else '（开局）'
    lines = [
        f'当前轮到：{side_name(side)}走棋（红方在下，黑方在上）',
        '棋盘（9 列 × 10 行，红方在下）：',
        board_diagram(game.board),
        f'FEN：{game.fen()}',
        f'最近着法：{moves_txt}',
    ]
    if hint:
        lines.append(f'本地引擎推荐：{hint}')
    return '\n'.join(lines)


def build_share_text(game):
    return ('我在下中国象棋，帮我看看这个局面。\n' + build_context(game) +
            '\n我的问题：现在该怎么走？对方有什么威胁？')


class LLMClient:
    def __init__(self, cfg):
        self.cfg = cfg

    def ask(self, system, user, timeout=60):
        base = self.cfg['base_url'].rstrip('/')
        url = base + '/chat/completions'
        payload = {
            'model': self.cfg['model'],
            'messages': [
                {'role': 'system', 'content': system},
                {'role': 'user', 'content': user},
            ],
            'temperature': 0.5,
            'stream': False,
        }
        data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        req = urllib.request.Request(url, data=data, headers={
            'Content-Type': 'application/json; charset=utf-8',
            'Authorization': 'Bearer ' + self.cfg['api_key'],
        })
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode('utf-8', 'replace'))
        except urllib.error.HTTPError as e:
            try:
                detail = e.read().decode('utf-8', 'replace')[:200]
            except Exception:
                detail = ''
            raise RuntimeError(f'接口返回错误（HTTP {e.code}）：{detail}')
        except Exception as e:
            raise RuntimeError(f'连不上接口（{e}）')
        try:
            return (body['choices'][0]['message']['content'] or '').strip()
        except Exception:
            raise RuntimeError('接口返回格式无法识别：' + str(body)[:150])

    def ask_with_context(self, question, game, hint=None, human_side=None):
        user = build_context(game, hint=hint)
        if human_side:
            user += f'\n（棋友执{"红" if human_side == "r" else "黑"}）'
        user += f'\n\n棋友的问题：{question}'
        return self.ask(SYSTEM_PROMPT, user)
