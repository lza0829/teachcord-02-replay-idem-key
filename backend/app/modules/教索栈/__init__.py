"""教索主链：示教录点 → 回放 → 急停互锁 → 围栏核证。"""
from __future__ import annotations

import hashlib
import time
from typing import Any

from app.modules import bookmark_gate


DDL = """
CREATE TABLE IF NOT EXISTS 录点链 (
  点号 TEXT PRIMARY KEY,
  臂号 TEXT NOT NULL,
  位姿摘要 TEXT NOT NULL,
  序 INTEGER NOT NULL,
  态 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 回放轨 (
  轨号 TEXT PRIMARY KEY,
  链号 TEXT NOT NULL,
  进度序 INTEGER NOT NULL,
  态 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 急停栓 (
  栓号 TEXT PRIMARY KEY,
  态 TEXT NOT NULL,
  时 REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS 围栏区 (
  区号 TEXT PRIMARY KEY,
  名 TEXT NOT NULL,
  边界摘要 TEXT NOT NULL,
  态 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 关节态 (
  臂号 TEXT PRIMARY KEY,
  当前摘要 TEXT NOT NULL,
  更新时 REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS 传感册 (
  传感号 TEXT PRIMARY KEY,
  臂号 TEXT NOT NULL,
  读数摘要 TEXT NOT NULL,
  时 REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS 回放账 (
  账号 TEXT PRIMARY KEY,
  轨号 TEXT NOT NULL,
  结果 TEXT NOT NULL,
  时 REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS 空桩 (
  名 TEXT PRIMARY KEY,
  说明 TEXT NOT NULL,
  态 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 半截脏 (
  键 TEXT PRIMARY KEY,
  脏 INTEGER NOT NULL
);
"""


def 初始化(c) -> None:
    c.executescript(DDL)
    bookmark_gate.初始化(c)
    c.commit()


def _now() -> float:
    return time.time()


def _摘要(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def 清场归零(c) -> dict:
    for t in ("录点链", "回放轨", "围栏区", "关节态", "传感册", "回放账", "半截脏"):
        c.execute(f"DELETE FROM {t}")
    c.execute("DELETE FROM 急停栓")
    for t in ("书签位", "书签占用簿", "书签拒行"):
        c.execute(f"DELETE FROM {t}")
    c.execute("INSERT INTO 急停栓(栓号,态,时) VALUES(?,?,?)", ("栓甲", "松", _now()))
    c.execute(
        "INSERT INTO 围栏区(区号,名,边界摘要,态) VALUES(?,?,?,?)",
        ("区甲", "作业围栏", _摘要("fence-A"), "开"),
    )
    c.execute(
        "INSERT INTO 关节态(臂号,当前摘要,更新时) VALUES(?,?,?)",
        ("臂甲", _摘要("home"), _now()),
    )
    c.execute(
        "INSERT INTO 传感册(传感号,臂号,读数摘要,时) VALUES(?,?,?,?)",
        ("感甲", "臂甲", _摘要("0"), _now()),
    )
    c.execute("DELETE FROM 半截脏")
    c.execute("INSERT INTO 半截脏(键,脏) VALUES('录点',0)")
    c.commit()
    # seed 书签已占：邻臂 臂乙 持有效书签证，开机即见书签水位（不挡臂甲正例）。
    bookmark_gate.预置书签已占(c)
    return {"ok": True, "急停": "松", "围栏": 1}


def 灌一撮录点(c, 条数: int = 3) -> dict:
    n = max(1, min(条数, 6))
    ts = _now()
    出 = []
    for i in range(n):
        点号 = f"点-{int(ts)}-{i}"
        摘要 = _摘要(f"pose-{i}-{ts}")
        c.execute(
            "INSERT INTO 录点链(点号,臂号,位姿摘要,序,态) VALUES(?,?,?,?,?)",
            (点号, "臂甲", 摘要, i + 1, "活"),
        )
        c.execute(
            "UPDATE 关节态 SET 当前摘要=?,更新时=? WHERE 臂号=?",
            (摘要, ts, "臂甲"),
        )
        出.append({"点号": 点号, "序": i + 1})
    c.commit()
    return {"ok": True, "行": 出}


def 开回放(c) -> dict:
    栓 = c.execute("SELECT 态 FROM 急停栓 WHERE 栓号='栓甲'").fetchone()
    if 栓 and 栓["态"] == "扳":
        return {"ok": False, "错码": "急停已扳"}
    点 = c.execute(
        "SELECT COUNT(*) FROM 录点链 WHERE 臂号='臂甲' AND 态='活'"
    ).fetchone()[0]
    if 点 == 0:
        return {"ok": False, "错码": "无活录点"}
    栏 = c.execute("SELECT 态 FROM 围栏区 WHERE 区号='区甲'").fetchone()
    if 栏 and 栏["态"] != "开":
        return {"ok": False, "错码": "围栏已封"}
    ts = _now()
    # 同秒内可能多次开回放，后缀取既有轨行数，保证轨号唯一且有序。
    序 = c.execute("SELECT COUNT(*) FROM 回放轨").fetchone()[0] + 1
    轨号 = f"轨-{int(ts)}-{序}"
    # 书签占用窗：占用未清（含无证/半写/撕签）禁二次开回放，闭置。
    # 闸门检查、拒行留痕、轨行插入同一事务，同成败。
    bookmark_gate._immediate(c)
    try:
        拦 = bookmark_gate._开回放检查(c, "臂甲", 轨号)
        if 拦 is not None:
            # 拦截是业务结果而非异常：拒行留痕须持久，提交后返回红。
            c.commit()
            return 拦
        c.execute("UPDATE 回放轨 SET 态='停' WHERE 态='放'")
        c.execute(
            "INSERT INTO 回放轨(轨号,链号,进度序,态) VALUES(?,?,?,?)",
            (轨号, "链甲", 点, "放"),
        )
        c.execute(
            "INSERT INTO 回放账(账号,轨号,结果,时) VALUES(?,?,?,?)",
            (f"账-{轨号}", 轨号, "放成", ts),
        )
        c.commit()
    except Exception:
        c.rollback()
        raise
    return {"ok": True, "轨号": 轨号, "进度序": 点}


def 停书签位(c) -> dict:
    """回放停在书签位：回放轨主写，占用簿/书签证与轨行更新同一事务同成败。"""
    # 只停当前在放的轨；seed 邻臂票不在回放轨内，绝不串轨。
    行 = c.execute(
        "SELECT 轨号, 进度序 FROM 回放轨 WHERE 态='放' "
        "ORDER BY 轨号 DESC LIMIT 1"
    ).fetchone()
    if not 行:
        行 = c.execute(
            "SELECT 轨号, 进度序 FROM 回放轨 ORDER BY 轨号 DESC LIMIT 1"
        ).fetchone()
    if not 行:
        return {"ok": False, "错码": "无回放轨"}
    bookmark_gate._immediate(c)
    try:
        r = bookmark_gate._停书签位写(c, 行["轨号"], "臂甲", 行["进度序"])
        if not r.get("ok"):
            # 重入拦截：提交收口（无副作用写入），返回红。
            c.commit()
            return r
        c.execute("UPDATE 回放轨 SET 态='停' WHERE 轨号=?", (行["轨号"],))
        c.execute(
            "INSERT INTO 回放账(账号,轨号,结果,时) VALUES(?,?,?,?)",
            (f"账-书签-{行['轨号']}", 行["轨号"], "停书签位", _now()),
        )
        c.commit()
        return r
    except Exception:
        c.rollback()
        raise


def 扳急停(c) -> dict:
    ts = _now()
    c.execute("UPDATE 急停栓 SET 态=?,时=? WHERE 栓号='栓甲'", ("扳", ts))
    放 = c.execute("SELECT 轨号 FROM 回放轨 WHERE 态='放'").fetchall()
    for row in 放:
        c.execute("UPDATE 回放轨 SET 态='停' WHERE 轨号=?", (row["轨号"],))
        c.execute(
            "INSERT INTO 回放账(账号,轨号,结果,时) VALUES(?,?,?,?)",
            (f"账-急-{row['轨号']}-{int(ts)}", row["轨号"], "急停打断", ts),
        )
        # 急停栓只旁听：转轨态，不持有、不释放书签占用。
        bookmark_gate.旁听停轨(c, row["轨号"])
    c.commit()
    return {"ok": True, "急停": "扳", "打断轨": len(放)}


def 松急停(c) -> dict:
    c.execute("UPDATE 急停栓 SET 态=?,时=? WHERE 栓号='栓甲'", ("松", _now()))
    c.commit()
    return {"ok": True, "急停": "松"}


def 半截录点(c) -> dict:
    c.execute("UPDATE 半截脏 SET 脏=1 WHERE 键='录点'")
    c.commit()
    return {"ok": True, "半截脏": True}


def 教索核(c) -> dict:
    活点 = c.execute("SELECT COUNT(*) FROM 录点链 WHERE 态='活'").fetchone()[0]
    放中 = c.execute("SELECT COUNT(*) FROM 回放轨 WHERE 态='放'").fetchone()[0]
    栓 = c.execute("SELECT 态 FROM 急停栓 WHERE 栓号='栓甲'").fetchone()
    急停态 = 栓["态"] if 栓 else "松"
    栏 = c.execute("SELECT 态 FROM 围栏区 WHERE 区号='区甲'").fetchone()
    围栏态 = 栏["态"] if 栏 else "开"
    脏 = c.execute("SELECT 脏 FROM 半截脏 WHERE 键='录点'").fetchone()
    半截脏 = bool(脏 and 脏[0])
    急停松 = 急停态 == "松"
    围栏开 = 围栏态 == "开"
    # 急停扳起时允许无放中；半截脏则未齐
    核对位 = "通过" if (not 半截脏 and 围栏开 and (急停松 or 放中 == 0)) else "未齐"
    书签核列 = bookmark_gate.核列(c)
    return {
        "核对位": 核对位,
        "录点活": 活点,
        "回放中": 放中,
        "急停态": 急停态,
        "围栏态": 围栏态,
        "半截脏": 半截脏,
        "急停松": 急停松,
        "围栏开": 围栏开,
        "书签核列": 书签核列["行"],
    }


def 清书签(c, 轨号: str | None = None) -> dict:
    """清签门面：唯一合法释放路径，清后正例可再入绿。"""
    return bookmark_gate.清签(c, 轨号)


def 读书签证(c, 轨号: str) -> dict:
    return bookmark_gate.读书签证(c, 轨号)


def 撕书签(c, 轨号: str) -> dict:
    return bookmark_gate.撕签(c, 轨号)


def 半写书签证(c, 轨号: str, 臂号: str = "臂甲", 序: int = 1) -> dict:
    return bookmark_gate.半写注入(c, 轨号, 臂号, 序)


def 书签对账(c) -> dict:
    return {"ok": True, "闭置补占": bookmark_gate.对账闭置(c)}


def 书签徽(c) -> dict:
    return bookmark_gate.书签徽(c)


def 双开样张(c, 轨号: str) -> dict:
    return {"轨号": 轨号, "样张": bookmark_gate.双开样张(c, 轨号)}


def 世代表(c) -> dict:
    return {"行": bookmark_gate.世代表(c)}


def 列表(c, 名: str) -> list[dict[str, Any]]:
    允许 = {
        "录点链",
        "回放轨",
        "急停栓",
        "围栏区",
        "关节态",
        "传感册",
        "回放账",
        "空桩",
        "书签位",
        "书签占用簿",
        "书签拒行",
    }
    if 名 not in 允许:
        raise ValueError(f"未知表:{名}")
    rows = c.execute(f"SELECT * FROM {名}").fetchall()
    return [dict(r) for r in rows]


def 情概况(c) -> dict:
    return {
        "录点活": c.execute("SELECT COUNT(*) FROM 录点链 WHERE 态='活'").fetchone()[0],
        "回放中": c.execute("SELECT COUNT(*) FROM 回放轨 WHERE 态='放'").fetchone()[0],
        "急停态": (c.execute("SELECT 态 FROM 急停栓 WHERE 栓号='栓甲'").fetchone() or {"态": "松"})[
            "态"
        ],
        "围栏开": c.execute("SELECT COUNT(*) FROM 围栏区 WHERE 态='开'").fetchone()[0],
        "回放账": c.execute("SELECT COUNT(*) FROM 回放账").fetchone()[0],
        "空桩": c.execute("SELECT COUNT(*) FROM 空桩").fetchone()[0],
        "书签占用": c.execute(
            "SELECT COUNT(*) FROM 书签占用簿 WHERE 态 IN ('占','撕')"
        ).fetchone()[0],
    }
