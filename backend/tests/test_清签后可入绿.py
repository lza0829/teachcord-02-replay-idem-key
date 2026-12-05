"""点验②：清签后正例须绿。

清签是唯一合法释放路径；清后再开回放成功，且新轨新证世代递增。
单测覆盖清签路径。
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


def test_清签后可入绿():
    c = 连接()
    教索栈.灌一撮录点(c, 3)
    首 = 教索栈.开回放(c)
    轨号 = 首["轨号"]
    停 = 教索栈.停书签位(c)
    assert 停["ok"]
    旧世代 = 停["书签世代"]

    # 未清前是红
    assert 教索栈.开回放(c)["错码"] == "书签重入"

    清 = 教索栈.清书签(c, 轨号)
    assert 清["ok"] and 轨号 in 清["释放"]

    # 清签后正例绿
    再 = 教索栈.开回放(c)
    assert 再["ok"] is True
    新轨 = 再["轨号"]
    assert 新轨 != 轨号

    停2 = 教索栈.停书签位(c)
    assert 停2["ok"] and 停2["轨号"] == 新轨
    # 新轨是第一世代
    assert 停2["书签世代"] == 1
    assert 旧世代 >= 1

    # 旧轨占用已撤，读证有证=False
    旧证 = 教索栈.读书签证(c, 轨号)
    assert 旧证["有证"] is False and 旧证["态"] == "撤"
    c.close()


def test_清签路径单测():
    """清签路径单测：按轨清、无占用空清、全清（含 seed 邻臂票）三种。"""
    c = 连接()
    教索栈.灌一撮录点(c, 2)
    r1 = 教索栈.开回放(c)
    教索栈.停书签位(c)
    # 按轨清，只放本轨，seed 邻臂票不动
    按轨清 = 教索栈.清书签(c, r1["轨号"])
    assert 按轨清["ok"] and 按轨清["释放"] == [r1["轨号"]]
    from app.modules import bookmark_gate
    assert bookmark_gate.核占用(c, "臂乙") is not None

    # 无占用空清（本臂已无占）不报错
    空清 = 教索栈.清书签(c, "轨-不存在")
    assert 空清["ok"] and 空清["释放"] == []

    # 全清：无参清签是唯一全局释放，含 seed 邻臂占用
    r2 = 教索栈.开回放(c)
    教索栈.停书签位(c)
    全清 = 教索栈.清书签(c)
    assert 全清["ok"] and r2["轨号"] in 全清["释放"]
    占用 = [x for x in 教索栈.列表(c, "书签占用簿") if x["态"] in ("占", "撕")]
    assert 占用 == []
    c.close()
