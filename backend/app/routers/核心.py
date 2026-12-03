from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from app import 共用, db
from app.db import 连接
from app.modules import 影卷栈, 忙点删快照

api = APIRouter()


def 行(r):
    return dict(r) if r is not None else None


@api.get("/健康")
def 健康():
    return {"ok": True, "服务": "影卷"}


@api.get("/总览")
def 总览():
    c = 连接()
    try:
        return 影卷栈.总览(c)
    finally:
        c.close()


@api.get("/空桩")
def 空桩列表():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 空桩 ORDER BY 名").fetchall()]
    c.close()
    return rows


@api.get("/卷册")
def 列卷():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 卷册 ORDER BY 入册时, 卷号").fetchall()]
    c.close()
    return rows


@api.get("/快照簿")
def 列快照():
    c = 连接()
    try:
        影卷栈.刷新全部引用(c)
        c.commit()
        rows = [行(r) for r in c.execute("SELECT * FROM 快照簿 ORDER BY 打时 DESC, 快照号 DESC").fetchall()]
    finally:
        c.close()
    return rows


@api.get("/cow层叠")
def 列层():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM cow层叠 ORDER BY 序").fetchall()]
    c.close()
    return rows


@api.get("/克隆册")
def 列克隆():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 克隆册 ORDER BY 启时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/回滚点")
def 列回滚():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 回滚点 ORDER BY 落时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/删账")
def 列删账():
    c = 连接()
    rows = [
        行(r)
        for r in c.execute(
            "SELECT * FROM 删账 ORDER BY 快照号 DESC, 记时 DESC"
        ).fetchall()
    ]
    c.close()
    return rows


@api.get("/删账/导出", response_class=PlainTextResponse)
def 导出删账():
    """删账按快照号倒序导出三列以上非空 CSV，可直接下载。"""
    c = 连接()
    try:
        行们 = 影卷栈.删账行们(c)
        文 = 共用.删账CSV(行们)
    finally:
        c.close()
    return PlainTextResponse(
        文,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                "attachment; filename=\"ledger.csv\"; "
                "filename*=UTF-8''%E5%88%A0%E8%B4%A6.csv"
            )
        },
    )


@api.get("/夹具")
def 列夹具():
    """可用夹具：文件名即 load 名，供演示与联调。"""
    return sorted(p.stem for p in db.预置目录.glob("*.json"))



@api.get("/拒票")
def 列拒票():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 拒票 ORDER BY 记时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/影卷核")
def 核():
    c = 连接()
    try:
        return 影卷栈.影卷核(c)
    finally:
        c.close()


@api.get("/忙点核")
def 忙点核(快照号: str):
    c = 连接()
    try:
        return 忙点删快照.核对(c, 快照号)
    finally:
        c.close()


@api.post("/演示清台")
def 清台():
    c = 连接()
    try:
        return 影卷栈.演示清台(c)
    finally:
        c.close()


class 快照体(BaseModel):
    卷号: str = "卷甲"


@api.post("/演示快照")
def 打快照(body: 快照体):
    c = 连接()
    try:
        return 影卷栈.演示快照(c, body.卷号)
    except 影卷栈.影卷异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 克隆体(BaseModel):
    快照号: str


@api.post("/自快照克隆")
def 克隆(body: 克隆体):
    c = 连接()
    try:
        return 影卷栈.自快照克隆(c, body.快照号)
    except 影卷栈.影卷异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 释体(BaseModel):
    克隆号: str = ""
    卷号: str = ""


@api.post("/释克隆")
def 释克隆(body: 释体):
    c = 连接()
    try:
        return 影卷栈.释克隆(c, body.克隆号, body.卷号)
    except 影卷栈.影卷异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 删体(BaseModel):
    快照号: str


@api.post("/强删快照")
def 强删(body: 删体):
    """忙点强删走本分支模块；有引用必红落删账，无引用才绿。"""
    c = 连接()
    try:
        return 忙点删快照.强删(c, body.快照号)
    except 影卷栈.影卷异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 撕账体(BaseModel):
    快照号: str


@api.post("/自检/撕账再删")
def 撕账再删(body: 撕账体):
    c = 连接()
    try:
        return 忙点删快照.撕账后再强删应红(c, body.快照号)
    except 影卷栈.影卷异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 夹具体(BaseModel):
    名: str


@api.post("/载入夹具")
def 载入夹具(body: 夹具体):
    c = 连接()
    try:
        路径 = db.预置目录 / f"{body.名}.json"
        if not 路径.exists():
            raise HTTPException(404, f"夹具不存在: {body.名}")
        return 共用.载入夹具文件(c, 路径)
    except 影卷栈.影卷异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 回滚体(BaseModel):
    卷号: str
    目标快照: str


@api.post("/封印回滚点")
def 封印(body: 回滚体):
    c = 连接()
    try:
        return 影卷栈.封印回滚点(c, body.卷号, body.目标快照)
    except 影卷栈.影卷异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()
