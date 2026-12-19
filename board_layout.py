# -*- coding: utf-8 -*-
"""棋盘自适应布局与翻转坐标换算（对弈和棋谱学堂共用）。"""

# 与基准棋盘（对弈 556x598，格距 58）一致的比例
MARGIN_X_RATIO = 46.0 / 58.0
MARGIN_Y_RATIO = 38.0 / 58.0
PIECE_CELL_RATIO = 0.94
PIECE_RADIUS_RATIO = 0.45

# 预渲染的透明棋子 PNG 尺寸；运行时取最接近目标尺寸的一档。
PIECE_SIZES = tuple(range(32, 185, 8))


class BoardLayout:
    """按画布实际宽高计算棋盘坐标，并支持 180 度翻转。"""

    def __init__(self, width, height):
        width = max(1.0, float(width))
        height = max(1.0, float(height))
        self.width = width
        self.height = height
        self.cell = max(1.0, min(width / (8.0 + 2.0 * MARGIN_X_RATIO),
                                 height / (9.0 + 2.0 * MARGIN_Y_RATIO)))
        self.scale = self.cell / 58.0
        self.x0 = (width - 8.0 * self.cell) / 2.0
        self.y0 = (height - 9.0 * self.cell) / 2.0
        target = self.cell * PIECE_CELL_RATIO
        self.piece_diameter = min(PIECE_SIZES, key=lambda size: abs(size - target))
        self.piece_radius = self.piece_diameter * PIECE_RADIUS_RATIO

    def display_point(self, row, col):
        return self.x0 + col * self.cell, self.y0 + row * self.cell

    def point(self, row, col, flipped=False):
        """棋盘坐标 (row, col) → 画布像素；flipped 时黑方在下方。"""
        if flipped:
            row, col = 9 - row, 8 - col
        return self.display_point(row, col)

    def square_at(self, x, y, flipped=False, tolerance=0.55):
        """画布像素 → 棋盘坐标；超出棋盘或棋子判定范围返回 None。"""
        col = int(round((x - self.x0) / self.cell))
        row = int(round((y - self.y0) / self.cell))
        if not (0 <= row < 10 and 0 <= col < 9):
            return None
        cx, cy = self.display_point(row, col)
        if (x - cx) ** 2 + (y - cy) ** 2 > (self.cell * tolerance) ** 2:
            return None
        if flipped:
            row, col = 9 - row, 8 - col
        return row, col
