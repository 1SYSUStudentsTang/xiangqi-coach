# -*- coding: utf-8 -*-
"""项目内置的 CC0 音效（Windows 下用 winsound 异步播放，其它平台静默）。

WAV 位于 assets/sounds/，运行时不联网、不依赖第三方包。
"""

import os
import sys

try:
    import winsound
except Exception:  # 非 Windows
    winsound = None

AVAILABLE = winsound is not None

SOUND_FILES = {
    'move': 'move.wav',
    'capture': 'capture.wav',
    'check': 'check.wav',
    'invalid': 'invalid.wav',
    'win': 'win.wav',
    'lose': 'lose.wav',
    'draw': 'draw.wav',
}


class SoundPlayer:
    """音效播放器；enabled=False 或没有 winsound 时所有 play 静默。"""

    def __init__(self, enabled=True):
        self.enabled = bool(enabled) and AVAILABLE
        self.files = {}
        if not AVAILABLE:
            return
        resource_root = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
        folder = os.path.join(resource_root, 'assets', 'sounds')
        for name, filename in SOUND_FILES.items():
            path = os.path.join(folder, filename)
            if os.path.isfile(path):
                self.files[name] = path

    def play(self, name):
        if not self.enabled or winsound is None:
            return
        path = self.files.get(name)
        if not path:
            return
        try:
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except (RuntimeError, OSError):
            pass

    def stop(self):
        if winsound is None:
            return
        try:
            winsound.PlaySound(None, winsound.SND_PURGE)
        except (RuntimeError, OSError):
            pass
