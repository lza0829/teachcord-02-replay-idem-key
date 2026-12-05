"""HTTP 端到端冒烟：书签禁重入全链走真实路由（TestClient）。"""
from fastapi.testclient import TestClient

from app.db import 连接, 库路径
from app.main import app
from app.modules import 教索栈


def setup_function():
    if 库路径.exists():
        库路径.unlink()
    c = 连接()
    教索栈.初始化(c)
    教索栈.清场归零(c)
    c.close()


def test_书签占用全链_http():
    客 = TestClient(app)
    assert 客.get("/api/健康").json()["ok"]
    assert 客.post("/api/清场归零").json()["ok"]
    assert 客.post("/api/灌一撮录点", json={"条数": 3}).json()["ok"]

    首 = 客.post("/api/开回放").json()
    assert 首["ok"]
    轨 = 首["轨号"]

    停 = 客.post("/api/停书签位").json()
    assert 停["ok"] and 停["证号"] and 停["书签世代"] is not None

    # 占用未清，二次开回放红，错码前缀「书签」
    红 = 客.post("/api/开回放").json()
    assert 红["ok"] is False and 红["错码"] == "书签重入"

    # 书签证四要素
    证 = 客.get(f"/api/读书签证/{轨}").json()
    assert 证["有证"]
    assert {"臂号", "轨号", "书签世代", "证号"} <= set(证)

    # 清签后绿
    assert 客.post("/api/清签", json={"轨号": 轨}).json()["ok"]
    r2 = 客.post("/api/开回放").json()
    assert r2["ok"]

    # 半写后禁假双开
    客.post("/api/书签证半写", json={"轨号": r2["轨号"]})
    红2 = 客.post("/api/开回放").json()
    assert 红2["ok"] is False and 红2["错码"] == "书签证半写"
    assert 客.get(f"/api/双开样张/{r2['轨号']}").json()["样张"] == []

    # 撕签后再入红，清签恢复
    客.post("/api/撕签", json={"轨号": r2["轨号"]})
    红3 = 客.post("/api/开回放").json()
    assert 红3["ok"] is False and 红3["错码"] == "书签证撕"
    客.post("/api/清签", json={"轨号": r2["轨号"]})
    assert 客.post("/api/开回放").json()["ok"]

    # 徽、世代表、核列、三表列表
    徽 = 客.get("/api/书签徽").json()
    assert 徽["行"] and {"轨号", "书签号", "书签世代"} <= set(徽["行"][0])
    代表 = 客.get("/api/世代表").json()
    assert all("书签世代" in x and "超时世代" not in x for x in 代表["行"])
    核 = 客.get("/api/教索核").json()
    assert {"臂号", "书签证有无", "轨态", "书签世代"} <= set(核["书签核列"][0])
    for t in ("书签位", "书签占用簿", "书签拒行"):
        assert isinstance(客.get(f"/api/列表/{t}").json(), list)


def test_无body清签与seed水位_http():
    客 = TestClient(app)
    概 = 客.get("/api/情概况").json()
    # seed 书签已占：清场后即有邻臂水位
    assert 概["书签占用"] >= 1
    r = 客.post("/api/清签").json()
    assert r["ok"] and "轨-seed-占" in r["释放"]
    assert 客.get("/api/情概况").json()["书签占用"] == 0
