# -*- coding: utf-8 -*-
"""可选的 AI 问答：接入任意 OpenAI 兼容的 /chat/completions 接口（仅用标准库）。

不配置 API Key 时完全不联网，软件使用本地教练。
"""

import json
import socket
import time
import urllib.error
import urllib.request
import uuid
from urllib.parse import urlparse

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
        self.session_id = str(uuid.uuid4())

    def _headers(self):
        headers = {
            'Content-Type': 'application/json; charset=utf-8',
            'Authorization': 'Bearer ' + self.cfg['api_key'],
            'User-Agent': 'xiangqi-coach/1.0',
            'Accept': 'application/json',
        }
        try:
            host = (urlparse(self.cfg['base_url']).hostname or '').lower()
        except ValueError:
            host = ''
        if host == 'opencode.ai' or host.endswith('.opencode.ai'):
            headers['x-opencode-session'] = self.session_id
            headers['x-opencode-client'] = 'xiangqi-coach'
        return headers

    def ask(self, system, user, timeout=120):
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
        body = None
        for attempt in range(2):
            req = urllib.request.Request(url, data=data, headers=self._headers())
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    raw = resp.read().decode('utf-8', 'replace')
            except urllib.error.HTTPError as e:
                try:
                    detail = e.read().decode('utf-8', 'replace')[:200]
                except Exception:
                    detail = ''
                raise RuntimeError(f'接口返回错误（HTTP {e.code}）：{detail}')
            except (TimeoutError, socket.timeout, urllib.error.URLError, OSError) as e:
                is_timeout = (isinstance(e, (TimeoutError, socket.timeout))
                              or 'timed out' in str(e).lower())
                if attempt == 0:
                    time.sleep(0.8)
                    continue
                if is_timeout:
                    raise RuntimeError(
                        f'请求超时（{timeout} 秒内未返回完整回答），可能是网络不稳定或模型思考时间较长；'
                        '请稍后重试，本地教练仍可直接回答“提示”“局势”“对方有什么威胁”。')
                raise RuntimeError(f'连不上接口（{e}）')
            try:
                body = json.loads(raw)
            except Exception:
                raise RuntimeError('接口返回格式无法识别：' + raw[:150])
            break
        if body is None:
            raise RuntimeError('接口没有返回内容')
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
