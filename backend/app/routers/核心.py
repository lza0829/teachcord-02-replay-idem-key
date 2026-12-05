from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import 连接
from app.modules import 教索栈

api = APIRouter()


class 窗体(BaseModel):
    条数: int = Field(default=3, ge=1, le=8)


class 轨窗体(BaseModel):
    轨号: str


class 半写窗体(BaseModel):
    轨号: str
    臂号: str = "臂甲"
    序: int = 1


def _run(fn, *a, **kw):
    c = 连接()
    try:
        return fn(c, *a, **kw)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


@api.get("/api/健康")
def 健康():
    return {"ok": True, "名": "教索"}


@api.get("/api/情概况")
def 情概况():
    return _run(教索栈.情概况)


@api.get("/api/列表/{name}")
def 列表(name: str):
    return _run(教索栈.列表, name)


@api.post("/api/清场归零")
def 清场归零():
    return _run(教索栈.清场归零)


@api.post("/api/灌一撮录点")
def 灌一撮录点(body: 窗体):
    return _run(教索栈.灌一撮录点, body.条数)


@api.post("/api/开回放")
def 开回放():
    return _run(教索栈.开回放)


@api.post("/api/停书签位")
def 停书签位():
    return _run(教索栈.停书签位)


@api.post("/api/清签")
def 清签(body: 轨窗体 | None = None):
    return _run(教索栈.清书签, body.轨号 if body else None)


@api.post("/api/撕签")
def 撕签(body: 轨窗体):
    return _run(教索栈.撕书签, body.轨号)


@api.post("/api/书签证半写")
def 书签证半写(body: 半写窗体):
    return _run(教索栈.半写书签证, body.轨号, body.臂号, body.序)


@api.get("/api/读书签证/{gui}")
def 读书签证(gui: str):
    return _run(教索栈.读书签证, gui)


@api.post("/api/书签对账")
def 书签对账():
    return _run(教索栈.书签对账)


@api.get("/api/书签徽")
def 书签徽():
    return _run(教索栈.书签徽)


@api.get("/api/双开样张/{gui}")
def 双开样张(gui: str):
    return _run(教索栈.双开样张, gui)


@api.get("/api/世代表")
def 世代表():
    return _run(教索栈.世代表)


@api.post("/api/扳急停")
def 扳急停():
    return _run(教索栈.扳急停)


@api.post("/api/松急停")
def 松急停():
    return _run(教索栈.松急停)


@api.post("/api/半截录点")
def 半截录点():
    return _run(教索栈.半截录点)


@api.get("/api/教索核")
def 教索核():
    return _run(教索栈.教索核)
