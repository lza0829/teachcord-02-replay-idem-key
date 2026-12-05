"""书签禁重入闸门（bookmark_gate）。

占用态全局只贯彻一种做法：独立书签占用簿，按轨号持证（方案二）。
不存在回放轨行内世代闩与占用簿并行的第二套占用通道。

凭证（书签证）四要素：臂号、轨号、书签世代、证号。
无证、撕签、半写（证号缺省）一律按占用闭置（fail-closed），
禁止第二次开回放；清签是唯一合法释放路径。

回放轨主写占用簿，录点链与急停栓只旁听，不写本模块的表。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.db import 预置目录

# ---- 表 DDL ----------------------------------------------------------------

DDL = """
CREATE TABLE IF NOT EXISTS 书签位 (
  臂号 TEXT NOT NULL,
  轨号 TEXT PRIMARY KEY,
  序 INTEGER NOT NULL,
  书签世代 INTEGER NOT NULL,
  态 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 书签占用簿 (
  轨号 TEXT PRIMARY KEY,
  臂号 TEXT NOT NULL,
  书签号 TEXT NOT NULL,
  书签世代 INTEGER,
  证号 TEXT,
  态 TEXT NOT NULL,
  时 REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS 书签拒行 (
  拒号 TEXT PRIMARY KEY,
  轨号 TEXT NOT NULL,
  臂号 TEXT NOT NULL,
  错码 TEXT NOT NULL,
  时 REAL NOT NULL
);
"""

占用态 = "占"
撤签态 = "撤"
撕签态 = "撕"
重入错码 = "书签重入"
半写错码 = "书签证半写"
撕写错码 = "书签证撕"


def 初始化(c) -> None:
    c.executescript(DDL)
    c.commit()


# ---- 事务与杂项 ------------------------------------------------------------

def _now(c) -> float:
    return c.execute("SELECT 1.0 * strftime('%s','now')").fetchone()[0]


def _immediate(c):
    """开 IMMEDIATE 事务：多线程对撞时由 SQLite 行锁串行化，无静默双开。"""
    if c.in_transaction:
        c.commit()  # 同连接复用入口时，先收口既有事务，避免 BEGIN 静默失败
    c.execute("BEGIN IMMEDIATE")
    return c


def _拒行号(c) -> str:
    n = c.execute("SELECT COUNT(*) FROM 书签拒行").fetchone()[0]
    return f"书签拒-{n + 1}"


def _记拒行(c, 轨号: str, 臂号: str, 错码: str, ts: float) -> None:
    c.execute(
        "INSERT INTO 书签拒行(拒号,轨号,臂号,错码,时) VALUES(?,?,?,?,?)",
        (_拒行号(c), 轨号, 臂号, 错码, ts),
    )


def _书签号(轨号: str, 世代: int) -> str:
    return f"书签-{轨号}-{世代}"


def _证号(轨号: str, 世代: int) -> str:
    return f"书签证-{轨号}-{世代}"


def _下一世代(c, 轨号: str) -> int:
    row = c.execute(
        "SELECT MAX(书签世代) AS g FROM 书签占用簿 WHERE 轨号=?", (轨号,)
    ).fetchone()
    return int(row["g"] or 0) + 1


def 核占用(c, 臂号: str, 轨号: str | None = None) -> dict[str, Any] | None:
    """返回该臂（或指定轨）未释放的占用行；撕签/无证/半写也算占用（闭置）。"""
    sql = "SELECT * FROM 书签占用簿 WHERE 态 IN (?,?) AND 臂号=?"
    参数: list[Any] = [占用态, 撕签态, 臂号]
    if 轨号 is not None:
        sql += " AND 轨号=?"
        参数.append(轨号)
    row = c.execute(sql, 参数).fetchone()
    return dict(row) if row else None


def 读书签证(c, 轨号: str) -> dict[str, Any]:
    """按题面核证：臂号、轨号、书签世代、证号四要素；无证则有证=False。"""
    row = c.execute(
        "SELECT * FROM 书签占用簿 WHERE 轨号=? ORDER BY 时 DESC LIMIT 1",
        (轨号,),
    ).fetchone()
    if not row:
        return {"有证": False, "轨号": 轨号}
    d = dict(row)
    d["有证"] = bool(d["态"] == 占用态 and d["证号"] and d["书签世代"] is not None)
    return d


# ---- 主流程：回放轨主写 ----------------------------------------------------

def 开回放闸(c, 臂号: str, 轨号: str) -> dict[str, Any] | None:
    """占用未清禁二次开回放。放行返回 None，拒绝返回错误回执。"""
    _immediate(c)
    try:
        拦 = _开回放检查(c, 臂号, 轨号)
        c.commit()
        return 拦
    except Exception:
        c.rollback()
        raise


def _开回放检查(c, 臂号: str, 轨号: str) -> dict[str, Any] | None:
    """纯检查（含拒行留痕），不自管事务；供主链并入同一开回放事务。"""
    旧 = 核占用(c, 臂号)
    if 旧 is not None:
        ts = _now(c)
        错码 = 重入错码 if 旧["证号"] and 旧["书签世代"] is not None else (
            撕写错码 if 旧["态"] == 撕签态 else 半写错码
        )
        _记拒行(c, 旧["轨号"], 臂号, 错码, ts)
        return {
            "ok": False,
            "错码": 错码,
            "轨号": 旧["轨号"],
            "书签世代": 旧["书签世代"],
            "证号": 旧["证号"],
        }
    # 放行；占用簿由后续「停书签位」写入，此处不预占位，杜绝两套占用通道。
    return None


def 停书签位(c, 轨号: str, 臂号: str, 序: int) -> dict[str, Any]:
    """回放停在书签位：占用行与书签证在同一事务同成败写入。"""
    _immediate(c)
    try:
        r = _停书签位写(c, 轨号, 臂号, 序)
        c.commit()
        return r
    except Exception:
        c.rollback()
        raise


def _停书签位写(c, 轨号: str, 臂号: str, 序: int) -> dict[str, Any]:
    """纯写入，不自管事务：供主链把轨行更新与证写入并入同一事务。"""
    既占 = c.execute(
        "SELECT 1 FROM 书签占用簿 WHERE 轨号=? AND 态=?", (轨号, 占用态)
    ).fetchone()
    if 既占:
        return {"ok": False, "错码": 重入错码, "轨号": 轨号}
    ts = _now(c)
    世代 = _下一世代(c, 轨号)
    书签号 = _书签号(轨号, 世代)
    证号 = _证号(轨号, 世代)
    c.execute(
        "INSERT INTO 书签位(臂号,轨号,序,书签世代,态) VALUES(?,?,?,?,?) "
        "ON CONFLICT(轨号) DO UPDATE SET 臂号=excluded.臂号, 序=excluded.序, "
        "书签世代=excluded.书签世代, 态=excluded.态",
        (臂号, 轨号, 序, 世代, 占用态),
    )
    c.execute(
        "INSERT INTO 书签占用簿(轨号,臂号,书签号,书签世代,证号,态,时) "
        "VALUES(?,?,?,?,?,?,?)",
        (轨号, 臂号, 书签号, 世代, 证号, 占用态, ts),
    )
    return {
        "ok": True,
        "轨号": 轨号,
        "臂号": 臂号,
        "书签号": 书签号,
        "书签世代": 世代,
        "证号": 证号,
        "序": 序,
    }


def 清签(c, 轨号: str | None = None) -> dict[str, Any]:
    """清签是唯一合法释放：占用簿置撤，书签位置撤；清后正例可再入绿。

    占用态与撕签态都靠清签释放，撕签不能成为锁死态。
    """
    _immediate(c)
    try:
        if 轨号 is None:
            行 = c.execute(
                "SELECT 轨号 FROM 书签占用簿 WHERE 态 IN (?,?)",
                (占用态, 撕签态),
            ).fetchall()
        else:
            行 = c.execute(
                "SELECT 轨号 FROM 书签占用簿 WHERE 态 IN (?,?) AND 轨号=?",
                (占用态, 撕签态, 轨号),
            ).fetchall()
        释放 = [r["轨号"] for r in 行]
        if not 释放:
            c.commit()
            return {"ok": True, "释放": []}
        c.executemany(
            "UPDATE 书签占用簿 SET 态=? WHERE 轨号=? AND 态 IN (?,?)",
            [(撤签态, g, 占用态, 撕签态) for g in 释放],
        )
        c.executemany(
            "UPDATE 书签位 SET 态=? WHERE 轨号=?",
            [(撤签态, g) for g in 释放],
        )
        c.commit()
        return {"ok": True, "释放": 释放}
    except Exception:
        c.rollback()
        raise


# ---- 故障注入（仅供脚本/测试）----------------------------------------------

def 半写注入(c, 轨号: str, 臂号: str, 序: int) -> dict[str, Any]:
    """模拟书签证半写：占用行落簿但证号缺省。拉起后禁假双开（闭置）。

    半写窗语义是回放已停在书签位、证砍半，故同步把轨置停，
    使「占用+轨放」的双开样张不被正常注入路径触发。
    """
    _immediate(c)
    try:
        ts = _now(c)
        世代 = _下一世代(c, 轨号)
        书签号 = _书签号(轨号, 世代)
        c.execute(
            "INSERT INTO 书签位(臂号,轨号,序,书签世代,态) VALUES(?,?,?,?,?) "
            "ON CONFLICT(轨号) DO UPDATE SET 臂号=excluded.臂号, 序=excluded.序, "
            "书签世代=excluded.书签世代, 态=excluded.态",
            (臂号, 轨号, 序, 世代, 占用态),
        )
        c.execute(
            "INSERT INTO 书签占用簿(轨号,臂号,书签号,书签世代,证号,态,时) "
            "VALUES(?,?,?,?,?,?,?)",
            (轨号, 臂号, 书签号, None, None, 占用态, ts),
        )
        c.execute("UPDATE 回放轨 SET 态='停' WHERE 轨号=?", (轨号,))
        c.commit()
        return {"ok": True, "轨号": 轨号, "书签号": 书签号, "证号": None}
    except Exception:
        c.rollback()
        raise


def 撕签(c, 轨号: str) -> dict[str, Any]:
    """撕签：占用仍在（态='撕'），世代/证号抹空；撕后再开回放仍红。"""
    _immediate(c)
    try:
        row = c.execute(
            "SELECT * FROM 书签占用簿 WHERE 轨号=? ORDER BY 时 DESC LIMIT 1",
            (轨号,),
        ).fetchone()
        if not row:
            c.commit()
            return {"ok": False, "错码": "无书签占用", "轨号": 轨号}
        ts = _now(c)
        c.execute(
            "UPDATE 书签占用簿 SET 态=?, 书签世代=NULL, 证号=NULL, 时=? WHERE 轨号=?",
            (撕签态, ts, 轨号),
        )
        c.execute("UPDATE 书签位 SET 态=? WHERE 轨号=?", (撕签态, 轨号))
        c.commit()
        return {"ok": True, "轨号": 轨号, "态": 撕签态}
    except Exception:
        c.rollback()
        raise


# ---- 旁听与对账 ------------------------------------------------------------

def 旁听停轨(c, 轨号: str) -> None:
    """急停旁听钩子：急停栓是旁听者，只转轨态，不动书签占用。"""
    return None


def 对账闭置(c) -> list[str]:
    """回放停在书签位却查无有效书签证（半写/撕签窗）的轨，一律闭置补占。

    只咬书签占用窗，不碰回放超时作废钩子。
    """
    _immediate(c)
    try:
        候选 = c.execute(
            "SELECT 轨号, 进度序 FROM 回放轨 WHERE 态='停'"
        ).fetchall()
        补: list[str] = []
        for r in 候选:
            已占 = c.execute(
                "SELECT 1 FROM 书签占用簿 WHERE 轨号=? AND 态 IN (?,?)",
                (r["轨号"], 占用态, 撕签态),
            ).fetchone()
            if 已占:
                continue
            ts = _now(c)
            世代 = _下一世代(c, r["轨号"])
            书签号 = _书签号(r["轨号"], 世代)
            c.execute(
                "INSERT INTO 书签位(臂号,轨号,序,书签世代,态) VALUES(?,?,?,?,?) "
                "ON CONFLICT(轨号) DO UPDATE SET 臂号=excluded.臂号, 序=excluded.序, "
                "书签世代=excluded.书签世代, 态=excluded.态",
                ("臂甲", r["轨号"], r["进度序"], 世代, 占用态),
            )
            # 闭置：补占不给证，等同半写态，必须清签才能再开。
            c.execute(
                "INSERT INTO 书签占用簿(轨号,臂号,书签号,书签世代,证号,态,时) "
                "VALUES(?,?,?,?,?,?,?)",
                (r["轨号"], "臂甲", 书签号, None, None, 占用态, ts),
            )
            补.append(r["轨号"])
        c.commit()
        return 补
    except Exception:
        c.rollback()
        raise


# ---- 查询与导出 ------------------------------------------------------------

def 书签徽(c) -> dict[str, Any]:
    """回放轨页书签徽：按轨列出书签号与占用态，书签号与轨号同屏。"""
    rows = c.execute(
        "SELECT w.轨号, w.臂号, w.书签号, w.书签世代, w.证号, w.态, b.序 "
        "FROM 书签占用簿 w LEFT JOIN 书签位 b ON w.轨号=b.轨号 "
        "ORDER BY w.时 DESC"
    ).fetchall()
    return {"行": [dict(r) for r in rows]}


def 双开样张(c, 轨号: str) -> list[dict[str, Any]]:
    """按轨号过滤的双开证据样张，正常必须空。

    两层：
      a) 同轨号在回放轨出现多行（结构层，轨号为主键时恒为空，留作不变量）；
      b) 书签占用窗（占/撕）内该轨仍是「放」态——停书签位后轨未停又再开，
         即现场偶发双开的行为证据。
    """
    重号 = c.execute(
        "SELECT 轨号, COUNT(*) AS n FROM 回放轨 WHERE 轨号=? GROUP BY 轨号 "
        "HAVING COUNT(*) > 1",
        (轨号,),
    ).fetchall()
    样 = [dict(r) for r in 重号]
    放占 = c.execute(
        "SELECT t.轨号, t.态 AS 轨态, w.态 AS 占用态, w.书签世代 "
        "FROM 回放轨 t JOIN 书签占用簿 w ON w.轨号=t.轨号 "
        "WHERE t.轨号=? AND t.态='放' AND w.态 IN (?,?)",
        (轨号, 占用态, 撕签态),
    ).fetchall()
    样.extend(dict(r) for r in 放占)
    return 样


def 世代表(c) -> list[dict[str, Any]]:
    """导出书签世代表：列名固定「书签世代」，禁止与超时世代列同名。"""
    rows = c.execute(
        "SELECT 轨号, 臂号, 书签号, 书签世代, 证号, 态, 时 "
        "FROM 书签占用簿 ORDER BY 轨号, 时"
    ).fetchall()
    return [dict(r) for r in rows]


def 核列(c) -> dict[str, Any]:
    """教索核列：臂号、书签证有无、轨态、书签世代。"""
    行 = c.execute(
        "SELECT w.臂号, w.轨号, w.书签世代, w.证号, w.态 AS 占用态, "
        "t.态 AS 轨态 FROM 书签占用簿 w "
        "LEFT JOIN 回放轨 t ON t.轨号=w.轨号 "
        "WHERE w.态 IN (?, ?) ORDER BY w.时 DESC",
        (占用态, 撕签态),
    ).fetchall()
    return {
        "行": [
            {
                "臂号": r["臂号"],
                "轨号": r["轨号"],
                "书签证有无": bool(r["证号"] and r["书签世代"] is not None),
                "轨态": r["轨态"],
                "书签世代": r["书签世代"],
            }
            for r in 行
        ]
    }


# ---- 夹具（seed 书签已占）---------------------------------------------------

def 载入夹具(c, 路径: str | Path) -> dict[str, Any]:
    """载入 bookmark_block_ok / bookmark_block_torn 夹具，复现已占现场。"""
    data = json.loads(Path(路径).read_text(encoding="utf-8"))
    _immediate(c)
    try:
        ts = _now(c)
        载入: list[str] = []
        for item in data:
            轨号 = item["轨号"]
            臂号 = item["臂号"]
            序 = int(item["序"])
            撕 = item.get("态") == 撕签态
            世代0 = item.get("书签世代")
            世代 = int(世代0) if 世代0 is not None else _下一世代(c, 轨号)
            书签号 = item.get("书签号") or _书签号(轨号, 世代)
            证号 = None if 撕 else (item.get("证号") or _证号(轨号, 世代))
            c.execute(
                "INSERT INTO 书签位(臂号,轨号,序,书签世代,态) VALUES(?,?,?,?,?) "
                "ON CONFLICT(轨号) DO UPDATE SET 臂号=excluded.臂号, 序=excluded.序, "
                "书签世代=excluded.书签世代, 态=excluded.态",
                (臂号, 轨号, 序, 世代, 撕签态 if 撕 else 占用态),
            )
            c.execute(
                "INSERT OR REPLACE INTO 书签占用簿"
                "(轨号,臂号,书签号,书签世代,证号,态,时) VALUES(?,?,?,?,?,?,?)",
                (轨号, 臂号, 书签号, None if 撕 else 世代, 证号,
                 撕签态 if 撕 else 占用态, ts),
            )
            载入.append(轨号)
        c.commit()
        return {"ok": True, "载入": 载入}
    except Exception:
        c.rollback()
        raise


def 预置书签已占(c) -> None:
    """seed：预置一条已占书签（邻臂 臂乙），开机即见书签水位。"""
    路径 = 预置目录 / "bookmark_block_ok.json"
    if 路径.exists():
        载入夹具(c, 路径)
