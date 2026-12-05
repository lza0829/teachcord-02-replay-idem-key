#!/usr/bin/env python3
"""书签证半写清残：半写书签证拉起后禁假双开，清残后才复绿。

跑法（仓库根目录）：
    python3 -I scripts/书签证半写.py

现场点验链（只咬书签占用窗，不碰超时作废钩子）：
    停书签位 → 二次开回放 → 读证 → 半写 → 邻轨对照 → 清签 → 撕签 → 导出世代表
任一断言失败，进程以非零退出。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.db import 连接, 库路径, 预置目录  # noqa: E402
from app.modules import 教索栈  # noqa: E402
from app.modules import bookmark_gate  # noqa: E402


def _重置(c):
    if 库路径.exists():
        库路径.unlink()
    c.close()
    c = 连接()
    教索栈.初始化(c)
    教索栈.清场归零(c)
    return c


def main() -> int:
    失败: list[str] = []

    def 验(cond: bool, 文案: str) -> None:
        print(("PASS " if cond else "FAIL ") + 文案)
        if not cond:
            失败.append(文案)

    c = 连接()
    c = _重置(c)
    教索栈.灌一撮录点(c, 3)

    # ① 停书签位
    首 = 教索栈.开回放(c)
    验(首["ok"], "开回放基线绿")
    轨号 = 首["轨号"]
    停 = 教索栈.停书签位(c)
    验(停["ok"] and 停["证号"], "停书签位并签发书签证（臂号/轨号/书签世代/证号）")

    # ② 二次开回放看红
    再 = 教索栈.开回放(c)
    验(再["ok"] is False and 再["错码"] == "书签重入", "占用未清二次开回放红（书签重入）")

    # ③ 读证四要素
    证 = 教索栈.读书签证(c, 轨号)
    验(
        证["有证"] and 证["臂号"] and 证["轨号"] == 轨号
        and 证["书签世代"] is not None and 证["证号"],
        "书签证四要素可核：臂号、轨号、书签世代、证号",
    )

    # ④ 半写：证号砍半回空
    教索栈.清书签(c, 轨号)
    教索栈.开回放(c)  # 清后再开，拿新轨做半写
    轨2 = c.execute("SELECT 轨号 FROM 回放轨 ORDER BY 轨号 DESC LIMIT 1").fetchone()["轨号"]
    半 = 教索栈.半写书签证(c, 轨2, "臂甲", 序=2)
    验(半["ok"] and 半["证号"] is None, "半写书签证：占用行落簿、证号缺省")
    假双开 = 教索栈.开回放(c)
    验(假双开["ok"] is False and 假双开["错码"] == "书签证半写", "半写后禁假双开（闭置红）")
    验(教索栈.双开样张(c, 轨2)["样张"] == [], "半写窗双开样张按轨号过滤为空")

    # ⑤ 邻轨对照：邻臂 seed 票不串轨
    bookmark_gate.载入夹具(c, 预置目录 / "bookmark_block_ok.json")
    邻 = bookmark_gate.核占用(c, "臂乙")
    验(邻 is not None and 邻["轨号"] != 轨2 and 邻["证号"], "邻轨书签票独立，不串本轨")

    # ⑥ 清签复测
    教索栈.清书签(c, 轨2)
    绿 = 教索栈.开回放(c)
    验(绿["ok"], "清签回空后正例绿")
    轨3 = 绿["轨号"]
    停3 = 教索栈.停书签位(c)
    验(停3["ok"] and 停3["轨号"] == 轨3, "再停书签位重新持证")

    # ⑦ 撕签再入红
    撕 = 教索栈.撕书签(c, 轨3)
    验(撕["ok"] and 撕["态"] == "撕", "撕签成立")
    撕后 = 教索栈.开回放(c)
    验(撕后["ok"] is False and 撕后["错码"] == "书签证撕", "撕签后再入红")
    教索栈.清书签(c, 轨3)
    验(教索栈.开回放(c)["ok"], "撕签清签后复绿")

    # ⑧ 导出世代表：列名固定「书签世代」，无超时世代同名列
    代表 = 教索栈.世代表(c)["行"]
    验(len(代表) >= 1 and all("书签世代" in r for r in 代表), "导出书签世代表，列名为书签世代")
    验(all("超时世代" not in r for r in 代表), "世代表无超时世代同名列")

    # 教索核列：臂号、书签证有无、轨态、书签世代
    核 = 教索栈.教索核(c)
    验({"臂号", "书签证有无", "轨态", "书签世代"} <= set(核["书签核列"][0]),
       "教索核列含臂号/书签证有无/轨态/书签世代")

    c.close()
    if 失败:
        print(f"\n{len(失败)} 项未过，清残失败。")
        return 1
    print("\n全部通过：半写清残闭环，无证不假绿，清签可复绿。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
