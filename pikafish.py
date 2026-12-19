# -*- coding: utf-8 -*-
"""Pikafish UCI 本地引擎封装，供教练、对弈与课堂练习共用。"""

import atexit
import os
import queue
import subprocess
import sys
import threading
import time

from engine import MATE
from rules import extract_iccs

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _resource_root():
    return getattr(sys, '_MEIPASS', BASE_DIR)


def engine_paths():
    root = os.path.join(_resource_root(), 'assets', 'engine', 'pikafish')
    return os.path.join(root, 'pikafish.exe'), os.path.join(root, 'pikafish.nnue')


def available():
    exe, nnue = engine_paths()
    return os.path.isfile(exe) and os.path.isfile(nnue)


def move_to_iccs(mv):
    fr, fc, tr, tc = mv
    return f'{chr(97 + fc)}{9 - fr}{chr(97 + tc)}{9 - tr}'


class PikafishEngine:
    def __init__(self, exe, nnue, threads=2, hash_mb=128):
        self.exe = exe
        self.nnue = nnue
        self.threads = threads
        self.hash_mb = hash_mb
        self.lock = threading.Lock()
        self.proc = None
        self.lines = queue.Queue()
        self.options = set()
        self.ready = False
        self._start()

    def _start(self):
        self._stop()
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0) if os.name == 'nt' else 0
        self.proc = subprocess.Popen(
            [self.exe], cwd=os.path.dirname(self.exe),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding='utf-8', errors='replace', bufsize=1, creationflags=flags)
        self.lines = queue.Queue()
        self.options = set()
        threading.Thread(target=self._reader, daemon=True).start()
        self._send('uci')
        deadline = time.monotonic() + 15
        while True:
            line = self._read_until(lambda _line: True, timeout=max(0.1, deadline - time.monotonic()))
            if line.startswith('option name '):
                parts = line.split()
                if len(parts) >= 3:
                    self.options.add(parts[2])
            if line.strip() == 'uciok':
                break
        for name, value in (('Threads', self.threads), ('Hash', self.hash_mb),
                            ('EvalFile', self.nnue)):
            if name in self.options:
                self._send(f'setoption name {name} value {value}')
        self._send('isready')
        self._read_until(lambda line: line.strip() == 'readyok', timeout=25)
        self.ready = True

    def _reader(self):
        proc = self.proc
        try:
            for line in proc.stdout:
                self.lines.put(line.rstrip('\r\n'))
        except Exception:
            pass

    def _send(self, line):
        if self.proc is None or self.proc.poll() is not None:
            raise RuntimeError('Pikafish 进程未运行')
        self.proc.stdin.write(line + '\n')
        self.proc.stdin.flush()

    def _read_until(self, predicate, timeout):
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('Pikafish 响应超时')
            try:
                line = self.lines.get(timeout=min(remaining, 0.5))
            except queue.Empty:
                if self.proc is None or self.proc.poll() is not None:
                    raise RuntimeError('Pikafish 进程已退出')
                continue
            if predicate(line):
                return line

    def _stop(self):
        proc = self.proc
        self.proc = None
        self.ready = False
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.stdin.write('quit\n')
                proc.stdin.flush()
                proc.wait(timeout=2)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        for stream in (proc.stdin, proc.stdout):
            try:
                if stream is not None:
                    stream.close()
            except Exception:
                pass

    def close(self):
        self._stop()

    def _parse_info(self, line):
        tokens = line.split()
        if 'score' not in tokens or 'pv' not in tokens:
            return None
        try:
            si = tokens.index('score')
            kind, val = tokens[si + 1], int(tokens[si + 2])
            pv_start = tokens.index('pv') + 1
            if pv_start >= len(tokens):
                return None
            move = extract_iccs(tokens[pv_start])
            if move is None:
                return None
            depth = int(tokens[tokens.index('depth') + 1]) if 'depth' in tokens else 0
            multipv = int(tokens[tokens.index('multipv') + 1]) if 'multipv' in tokens else 1
            nodes = int(tokens[tokens.index('nodes') + 1]) if 'nodes' in tokens else 0
        except (ValueError, IndexError):
            return None
        if kind == 'mate':
            score = MATE - 2 * abs(val) if val > 0 else -(MATE - 2 * abs(val))
        elif kind == 'cp':
            score = val
        else:
            return None
        return {'multipv': multipv, 'depth': depth, 'score': score,
                'move': move, 'nodes': nodes}

    def search(self, fen, max_depth=4, time_limit=1.0, multipv=5):
        with self.lock:
            try:
                if not self.ready or self.proc is None or self.proc.poll() is not None:
                    self._start()
                self._send(f'setoption name MultiPV value {max(1, int(multipv))}')
                self._send('isready')
                self._read_until(lambda line: line.strip() == 'readyok', timeout=5)
                self._send('position fen ' + fen)
                depth = max(1, int(max_depth))
                ms = max(50, int(float(time_limit) * 1000))
                self._send(f'go depth {depth} movetime {ms}')
                deadline = time.monotonic() + max(2.0, float(time_limit) + 8.0)
                infos = {}
                bestmove = None
                while True:
                    line = self._read_until(lambda _line: True,
                                            timeout=max(0.1, deadline - time.monotonic()))
                    if line.startswith('info '):
                        info = self._parse_info(line)
                        if info is not None:
                            prev = infos.get(info['multipv'])
                            if prev is None or info['depth'] >= prev['depth']:
                                infos[info['multipv']] = info
                    elif line.startswith('bestmove'):
                        parts = line.split()
                        if len(parts) > 1 and parts[1] != '(none)':
                            bestmove = extract_iccs(parts[1])
                        break
                if bestmove is None:
                    return {'move': None, 'score': 0, 'depth': 0, 'nodes': 0, 'scores': []}
                ordered = [infos[k] for k in sorted(infos)]
                best_info = next((item for item in ordered if item['move'] == bestmove), None)
                if best_info is None:
                    score = ordered[0]['score'] if ordered else 0
                    best_info = {'move': bestmove, 'score': score,
                                 'depth': max([item['depth'] for item in ordered] or [0]),
                                 'nodes': 0}
                scores = [(item['move'], item['score']) for item in ordered]
                if not any(mv == bestmove for mv, _sc in scores):
                    scores.insert(0, (bestmove, best_info['score']))
                return {'move': bestmove, 'score': best_info['score'],
                        'depth': best_info['depth'], 'nodes': best_info['nodes'],
                        'scores': scores}
            except Exception:
                self._stop()
                raise


_engine = None
_engine_lock = threading.Lock()


def get_engine():
    global _engine
    if not available():
        return None
    with _engine_lock:
        if _engine is None:
            exe, nnue = engine_paths()
            _engine = PikafishEngine(exe, nnue)
        return _engine


def shutdown():
    global _engine
    with _engine_lock:
        if _engine is not None:
            try:
                _engine.close()
            except Exception:
                pass
            _engine = None


atexit.register(shutdown)
