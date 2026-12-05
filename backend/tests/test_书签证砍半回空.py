"""点验③：书签证砍半（半写）回空。

半写书签证（证号缺省）拉起后禁假双开：无证却双开绿即错，
闸门须闭置拒绝，错码「书签证半写」；清签后才能再开。
"""
from app.db import 连接, 库路径
from app.modules import 教索栈


def setup_function():
    if 库路径.exists():
        库路径.unlink()
    c = 连接()
    教索栈.初始化(c)
    教索栈.清场归零(c)
    c.close()


def test_书签证砍半回空():
    c = 连接()
    教索栈.灌一撮录点(c, 3)
    首 = 教索栈.开回放(c)
    轨号 = 首["轨号"]

    # 故障注入：半写书签证——占用行落簿，证号缺省
    半 = 教索栈.半写书签证(c, 轨号, "臂甲", 序=2)
    assert 半["ok"] and 半["证号"] is None

    证 = 教索栈.读书签证(c, 轨号)
    assert 证["有证"] is False
    assert 证["态"] == "占" and 证["证号"] is None

    # 无证双开必须红（禁假双开），闭置
    再 = 教索栈.开回放(c)
    assert 再["ok"] is False
    assert 再["错码"] == "书签证半写"

    # 双开样张按轨号过滤后必须空
    assert 教索栈.双开样张(c, 轨号)["样张"] == []

    # 拒行目录留痕
    拒行 = 教索栈.列表(c, "书签拒行")
    assert any(j["错码"] == "书签证半写" and j["轨号"] == 轨号 for j in 拒行)

    # 清签回空后可再开
    教索栈.清书签(c, 轨号)
    绿 = 教索栈.开回放(c)
    assert 绿["ok"] is True and 绿["轨号"] != 轨号
    c.close()


def test_对账闭置补占():
    """回放停在书签位却查无有效证（半写窗），对账按闭置补占。"""
    c = 连接()
    教索栈.灌一撮录点(c, 2)
    r = 教索栈.开回放(c)
    轨号 = r["轨号"]
    # 直接把轨置停、不写占用簿，模拟半写现场
    c.execute("UPDATE 回放轨 SET 态='停' WHERE 轨号=?", (轨号,))
    c.commit()

    报 = 教索栈.书签对账(c)
    assert 轨号 in 报["闭置补占"]

    # 补占为无证闭置态，再开仍红
    再 = 教索栈.开回放(c)
    assert 再["ok"] is False and 再["错码"] == "书签证半写"
    c.close()


def test_开回放与证写入同成败回滚():
    """轨行插入失败时整事务回滚：回放账不留残、无半吊占用。

    用触发器在 INSERT 回放轨 时抛错，模拟真实写入失败（C 级 execute 不可补丁）。
    """
    import pytest

    c = 连接()
    教索栈.灌一撮录点(c, 2)
    c.execute(
        "CREATE TRIGGER 回放轨写炸 BEFORE INSERT ON 回放轨 "
        "BEGIN SELECT RAISE(ABORT, '模拟轨行写入失败'); END"
    )
    c.commit()

    with pytest.raises(Exception):
        教索栈.开回放(c)

    # 事务已回滚：无新回放账、无书签占用，闸门干净可正常再开
    账 = c.execute("SELECT COUNT(*) AS n FROM 回放账").fetchone()["n"]
    assert 账 == 0
    c.execute("DROP TRIGGER 回放轨写炸")
    c.commit()
    绿 = 教索栈.开回放(c)
    assert 绿["ok"] and 绿["轨号"]
    c.close()
