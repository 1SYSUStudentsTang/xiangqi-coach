# -*- coding: utf-8 -*-
"""程序合成的小音效（纯标准库；Windows 下用 winsound 异步播放，其它平台静默）。

首次用到时在系统临时目录生成几段很短的 WAV（不污染项目目录），之后直接复用。
"""

import math
import os
import struct
import tempfile
import wave

try:
    import winsound
except Exception:  # 非 Windows
    winsound = None

AVAILABLE = winsound is not None

SR = 22050
SOUND_VERSION = 'v1'

# 每段音效由若干“音符/噪声”依次拼接而成：
#   freq0/freq1 起止频率(Hz)，ms 时长，amp 音量(0~1)，decay 指数衰减时间常数(ms)，kind: sine/noise
_SPECS = {
    'move': [
        dict(freq0=1150, freq1=780, ms=46, amp=0.50, decay=14, kind='sine'),
        dict(freq0=0, freq1=0, ms=14, amp=0.10, decay=5, kind='noise'),
    ],
    'capture': [
        dict(freq0=0, freq1=0, ms=52, amp=0.50, decay=13, kind='noise'),
        dict(freq0=560, freq1=200, ms=100, amp=0.60, decay=36, kind='sine'),
        dict(freq0=1500, freq1=1000, ms=36, amp=0.20, decay=10, kind='sine'),
    ],
    'check': [
        dict(freq0=880, freq1=880, ms=75, amp=0.42, decay=70, kind='sine'),
        dict(freq0=1175, freq1=1175, ms=80, amp=0.45, decay=70, kind='sine'),
        dict(freq0=1397, freq1=1397, ms=140, amp=0.48, decay=90, kind='sine'),
    ],
    'invalid': [
        dict(freq0=190, freq1=110, ms=90, amp=0.45, decay=38, kind='sine'),
        dict(freq0=0, freq1=0, ms=12, amp=0.08, decay=5, kind='noise'),
    ],
    'win': [
        dict(freq0=523.25, ms=135, amp=0.42, decay=120, kind='sine'),
        dict(freq0=659.25, ms=135, amp=0.42, decay=120, kind='sine'),
        dict(freq0=783.99, ms=145, amp=0.45, decay=130, kind='sine'),
        dict(freq0=1046.50, ms=330, amp=0.50, decay=230, kind='sine'),
    ],
    'lose': [
        dict(freq0=392.00, ms=150, amp=0.38, decay=130, kind='sine'),
        dict(freq0=329.63, ms=150, amp=0.38, decay=130, kind='sine'),
        dict(freq0=261.63, ms=340, amp=0.40, decay=230, kind='sine'),
    ],
    'draw': [
        dict(freq0=440.00, ms=120, amp=0.34, decay=90, kind='sine'),
        dict(freq0=440.00, ms=260, amp=0.34, decay=200, kind='sine'),
    ],
}


def _synth(parts, seed=1):
    """把音符片段合成为 16bit 单声道 PCM 字节。"""
    samples = []
    tail = max(1, int(0.005 * SR))
    for p in parts:
        n = max(1, int(SR * p.get('ms', 60) / 1000.0))
        f0 = float(p.get('freq0', 0.0))
        f1 = float(p.get('freq1', f0))
        amp = float(p.get('amp', 0.5))
        decay = max(1.0, float(p.get('decay', 30.0)))
        kind = p.get('kind', 'sine')
        phase = 0.0
        for i in range(n):
            frac = i / n
            t = i / SR
            f = f0 + (f1 - f0) * frac
            if kind == 'noise':
                seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
                v = (seed / 0x3FFFFFFF) - 1.0
            else:
                phase += 2.0 * math.pi * f / SR
                v = math.sin(phase)
            env = min(1.0, t / 0.0015) * math.exp(-t * 1000.0 / decay)
            if i > n - tail:  # 末尾 5ms 淡出，避免爆音
                env *= max(0.0, (n - i) / tail)
            samples.append(v * env * amp)
    data = bytearray()
    for s in samples:
        if s > 1.0:
            s = 1.0
        elif s < -1.0:
            s = -1.0
        data += struct.pack('<h', int(s * 32000))
    return bytes(data)


def _write_wav(path, pcm):
    tmp = path + '.tmp'
    with wave.open(tmp, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm)
    os.replace(tmp, path)


class SoundPlayer:
    """音效播放器；enabled=False 或没有 winsound 时所有 play 静默。"""

    def __init__(self, enabled=True):
        self.enabled = bool(enabled) and AVAILABLE
        self.files = {}
        if not AVAILABLE:
            return
        try:
            folder = os.path.join(tempfile.gettempdir(), 'xiangqi_coach_sounds')
            os.makedirs(folder, exist_ok=True)
            for i, (name, parts) in enumerate(_SPECS.items()):
                path = os.path.join(folder, f'{name}_{SOUND_VERSION}.wav')
                if not os.path.exists(path) or os.path.getsize(path) < 100:
                    _write_wav(path, _synth(parts, seed=1000 + i * 37))
                self.files[name] = path
        except Exception:
            self.enabled = False
            self.files = {}

    def play(self, name):
        if not self.enabled or winsound is None:
            return
        path = self.files.get(name)
        if not path:
            return
        try:
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except Exception:
            pass

    def stop(self):
        if winsound is None:
            return
        try:
            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:
            pass
