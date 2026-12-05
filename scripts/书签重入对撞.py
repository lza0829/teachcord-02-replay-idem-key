#!/usr/bin/env python3
"""书签重入对撞：真双线程同时开回放，须失败闭，禁止双开。

跑法（仓库根目录）：
    python3 -I scripts/书签重入对撞.py

验：
  1. 先灌录点并停书签位，造出书签占用窗；
  2. 多线程同时撞「开回放闸」，IMMEDIATE 事务串行化，最多一个放行；
  3. 双开样张按轨号过滤后必须空；
  4. 拒行目录按错码「书签重入」留痕。
任何一项不满足，进程以非零退出。
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.db import 连接, 库路径  # noqa: E402
from app.modules import 教索栈  # noqa: E402

臂号 = "臂甲"
结果锁 = threading.Lock()


def _重置():
    if 库路径.exists():
        库路径.unlink()
    c = 连接()
    教索栈.初始化(c)
    教索栈.清场归零(c)
    c.close()


def _撞(放行: list, 拒绝: list,  barrier: threading.Barrier) -> None:
    c = 连接()
    try:
        barrier.wait()  # 所有线程同时起跑，制造真对撞
        轨号 = f"轨-撞-{threading.get_ident()}"
        拦 = 教索栈.bookmark_gate.开回放闸(c, 臂号, 轨号)
        with 结果锁:
            if 拦 is None:
                放行.append(轨号)
            else:
                拒绝.append(拦["错码"])
    finally:
        c.close()


def main() -> int:
    _重置()
    c = 连接()
    教索栈.灌一撮录点(c, 3)
    首 = 教索栈.开回放(c)
    assert 首["ok"], "基线开回放失败"
    轨号 = 首["轨号"]
    停 = 教索栈.停书签位(c)
    assert 停["ok"] and 停["证号"], "停书签位未发书签证"
    c.close()

    n = 8
    barrier = threading.Barrier(n)
    放行: list[str] = []
    拒绝: list[str] = []
    线程 = [threading.Thread(target=_撞, args=(放行, 拒绝, barrier)) for _ in range(n)]
    for t in 线程:
        t.start()
    for t in 线程:
        t.join()

    失败: list[str] = []
    if 放行:
        失败.append(f"占用窗内有 {len(放行)} 个线程被假绿放行：{放行}")
    if len(拒绝) != n:
        失败.append(f"拒绝数 {len(拒绝)} != 线程数 {n}")
    if any(code != "书签重入" for code in 拒绝):
        失败.append(f"出现非「书签重入」错码：{sorted(set(拒绝))}")

    c = 连接()
    for 候选 in (轨号, *放行):
        样张 = 教索栈.bookmark_gate.双开样张(c, 候选)
        if 样张:
            失败.append(f"双开样张按轨号 {候选} 过滤非空：{样张}")
    拒行 = 教索栈.列表(c, "书签拒行")
    if len([j for j in 拒行 if j["错码"] == "书签重入"]) != n:
        失败.append(f"拒行目录留痕数不对：{len(拒行)}")
    # 清签复测：清后正例绿
    教索栈.清书签(c, 轨号)
    绿 = 教索栈.开回放(c)
    if not 绿["ok"]:
        失败.append(f"清签后未能再开回放：{绿}")
    c.close()

    print(f"对撞线程={n} 放行={len(放行)} 拒绝={len(拒绝)} 错码集合={sorted(set(拒绝))}")
    if 失败:
        for f in 失败:
            print(f"FAIL: {f}")
        return 1
    print("PASS: 真双线程开回放对撞失败闭，无双开，拒行留痕，清签可复绿。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
