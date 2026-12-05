"""点验④：撕签后再入红。

撕签不释放占用：态='撕'、世代/证号抹空，再开回放仍红，
错码「书签证撕」；清签后可恢复。另覆盖邻轨书签票禁串。
"""
from app.db import 连接, 库路径, 预置目录
from app.modules import 教索栈
from app.modules import bookmark_gate


def setup_function():
    if 库路径.exists():
        库路径.unlink()
    c = 连接()
    教索栈.初始化(c)
    教索栈.清场归零(c)
    c.close()


def test_撕签后再入红():
    c = 连接()
    教索栈.灌一撮录点(c, 3)
    首 = 教索栈.开回放(c)
    轨号 = 首["轨号"]
    停 = 教索栈.停书签位(c)
    assert 停["ok"]

    撕 = 教索栈.撕书签(c, 轨号)
    assert 撕["ok"] and 撕["态"] == "撕"

    证 = 教索栈.读书签证(c, 轨号)
    assert 证["有证"] is False
    assert 证["态"] == "撕" and 证["证号"] is None and 证["书签世代"] is None

    # 撕签后再入红
    再 = 教索栈.开回放(c)
    assert 再["ok"] is False and 再["错码"] == "书签证撕"

    # 清签后恢复绿
    教索栈.清书签(c, 轨号)
    assert 教索栈.开回放(c)["ok"] is True
    c.close()


def test_邻轨书签票禁串():
    """邻轨/邻臂的书签票不得串到本轨：清本轨不释放邻臂占用。"""
    c = 连接()
    教索栈.灌一撮录点(c, 2)
    r = 教索栈.开回放(c)
    教索栈.停书签位(c)

    # seed 夹具：邻臂 臂乙 持有效票
    bookmark_gate.载入夹具(c, 预置目录 / "bookmark_block_ok.json")
    邻 = bookmark_gate.核占用(c, "臂乙")
    assert 邻 is not None and 邻["臂号"] == "臂乙"
    assert 邻["证号"] and 邻["书签世代"] is not None

    # 臂甲自己的占用先红
    assert 教索栈.开回放(c)["错码"] == "书签重入"
    # 只清本轨，邻臂票仍在
    教索栈.清书签(c, r["轨号"])
    assert bookmark_gate.核占用(c, "臂乙") is not None

    # 撕签夹具同样闭置
    bookmark_gate.载入夹具(c, 预置目录 / "bookmark_block_torn.json")
    撕行 = bookmark_gate.核占用(c, "臂乙", "轨-seed-撕")
    assert 撕行 is not None and 撕行["态"] == "撕"
    assert 撕行["证号"] is None
    c.close()
