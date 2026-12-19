# -*- coding: utf-8 -*-
"""统一引擎入口：优先 Pikafish，不可用或出错时回退自研 Python 引擎。"""

import engine as local_engine
import pikafish
from rules import RED, to_fen


def search(board, side, max_depth=4, time_limit=1.0, multipv=5):
    if pikafish.available():
        try:
            eng = pikafish.get_engine()
            if eng is not None:
                res = eng.search(to_fen(board, side), max_depth=max_depth,
                                 time_limit=time_limit, multipv=multipv)
                if res is not None:
                    return res
        except Exception:
            pass
    return local_engine.Engine().search(board, side, max_depth=max_depth,
                                        time_limit=time_limit)


def evaluate_for_red(board, side, max_depth=8, time_limit=0.25):
    if pikafish.available():
        try:
            eng = pikafish.get_engine()
            if eng is not None:
                res = eng.search(to_fen(board, side), max_depth=max_depth,
                                 time_limit=time_limit, multipv=1)
                if res is not None and res.get('move') is not None:
                    score = res['score'] if side == RED else -res['score']
                    return {'score': score, 'depth': res.get('depth', 0), 'source': 'Pikafish'}
        except Exception:
            pass
    return {'score': local_engine.evaluate(board), 'depth': 0, 'source': '静态'}


def engine_name():
    return 'Pikafish' if pikafish.available() else '自研引擎'


def shutdown():
    pikafish.shutdown()
