"""忙点强删红：有克隆引用时强删必须红、必须落完整删账、快照不得作废。

只咬有引用强删；不写半截打快照/回滚封印之类夹具名。
"""
import pytest


def 账行(client, 快照号):
    return [r for r in client.get("/删账").json() if r["快照号"] == 快照号]


def test_有引用强删必红并落删账(client):
    assert client.post("/演示清台").status_code == 200
    快 = client.post("/演示快照", json={"卷号": "卷甲"}).json()["快照号"]
    克 = client.post("/自快照克隆", json={"快照号": 快}).json()
    assert 克["卷号"]

    返回 = client.post("/强删快照", json={"快照号": 快}).json()
    assert 返回["ok"] is False
    assert 返回["错码"] == "忙点仍引用"
    assert 返回["引用数"] == 1

    账 = 账行(client, 快)
    assert len(账) == 1
    行 = 账[0]
    assert 行["快照号"] == 快
    assert 行["错码"] == "忙点仍引用"
    assert 行["拒因"]  # 删账行须带拒因
    assert 行["引用水位"] == 1
    assert 克["卷号"] in 行["仍引用克隆"]

    簿 = [r for r in client.get("/快照簿").json() if r["快照号"] == 快][0]
    assert 簿["态"] == "活"  # 未归零前禁止作废
    assert 簿["引用数"] == 1

    核 = client.get(f"/忙点核?快照号={快}").json()
    assert 核["核对点"] == "通过"


def 簿行(client, 快照号):
    return [r for r in client.get("/快照簿").json() if r["快照号"] == 快照号][0]


def 原库缓存引用(tmp_path, 快照号):
    import sqlite3

    c = sqlite3.connect(tmp_path / "影卷.db")
    c.row_factory = sqlite3.Row
    try:
        return c.execute(
            "SELECT 引用数 FROM 快照簿 WHERE 快照号=?", (快照号,)
        ).fetchone()["引用数"]
    finally:
        c.close()


def test_夹具缓存引用陈旧也必红(client, 夹具, tmp_path):
    """快照簿缓存被夹具覆写成 0，但克隆册仍有启用行：判红只认克隆册。"""
    夹具("busy_del_hold")
    快 = "快-甲1"
    assert 原库缓存引用(tmp_path, 快) == 0  # 夹具故意把缓存覆写陈旧

    返回 = client.post("/强删快照", json={"快照号": 快}).json()
    assert 返回["ok"] is False
    assert 返回["错码"] == "忙点仍引用"
    assert 返回["引用数"] == 2
    assert len(账行(client, 快)) == 1

    核 = client.get(f"/忙点核?快照号={快}").json()
    assert 核["引用数"] == 2
    assert 核["删账有无"] == "有"
    # 页上引用数与克隆册过滤行数同源：读页即把陈旧缓存刷成 2
    assert 簿行(client, 快)["引用数"] == 2


def test_撕账后再强删绿即红(client):
    """把删账拒因撕空模拟半写；有引用重删必须红并补完整账，不许借半截账变绿。"""
    assert client.post("/演示清台").status_code == 200
    快 = client.post("/演示快照", json={"卷号": "卷甲"}).json()["快照号"]
    client.post("/自快照克隆", json={"快照号": 快})
    client.post("/强删快照", json={"快照号": 快})

    撕 = client.post("/自检/撕账再删", json={"快照号": 快}).json()
    assert 撕["ok"] is False, "撕账后借半截账作废变绿即红"
    assert 撕["错码"] == "忙点仍引用"
    簿 = [r for r in client.get("/快照簿").json() if r["快照号"] == 快][0]
    assert 簿["态"] == "活"

    完整账 = [r for r in 账行(client, 快) if r["拒因"]]
    assert len(完整账) >= 1, "重删必须补一条完整删账"


def test_连点强删只是串行双击(client):
    """连点不算双线程：两次强删各自落完整账，快照仍活，不许任一次蒙混变绿。"""
    assert client.post("/演示清台").status_code == 200
    快 = client.post("/演示快照", json={"卷号": "卷甲"}).json()["快照号"]
    client.post("/自快照克隆", json={"快照号": 快})

    甲 = client.post("/强删快照", json={"快照号": 快}).json()
    乙 = client.post("/强删快照", json={"快照号": 快}).json()
    assert 甲["ok"] is False and 乙["ok"] is False
    assert 甲["删号"] != 乙["删号"]
    账 = 账行(client, 快)
    assert len(账) == 2
    assert all(r["拒因"] and r["快照号"] == 快 for r in 账)
    assert 簿行(client, 快)["态"] == "活"


def test_邻快照删票不串(client, 夹具):
    """删无引用的邻快照，账里不得夹带忙点快照的克隆；乱夹的账须被核红。"""
    夹具("busy_del_hold")
    忙 = "快-甲1"
    邻 = "快-乙1"

    绿 = client.post("/强删快照", json={"快照号": 邻}).json()
    assert 绿["ok"] is True
    邻账 = 账行(client, 邻)
    assert len(邻账) == 1
    assert 邻账[0]["快照号"] == 邻
    assert 邻账[0]["仍引用克隆"] == ""
    忙账 = 账行(client, 忙)
    assert 忙账 == [], "删邻快照不得在本快照落账"

    核 = client.get("/影卷核").json()
    串 = [x for x in 核["检查"] if x["项"] == "邻快照删票不串"][0]
    assert 串["过"] is True

    # 人为把邻账的仍引用克隆写成忙快照的克隆：这是串票，必须被判红
    from app.db import 连接

    c = 连接()
    try:
        c.execute(
            "UPDATE 删账 SET 仍引用克隆='克卷-甲1' WHERE 快照号=?", (邻,)
        )
        c.commit()
    finally:
        c.close()
    核2 = client.get("/影卷核").json()
    串2 = [x for x in 核2["检查"] if x["项"] == "邻快照删票不串"][0]
    assert 串2["过"] is False
    assert 核2["核对位"] == "未齐"


def test_克隆得手先_强删必红(client):
    assert client.post("/演示清台").status_code == 200
    快 = client.post("/演示快照", json={"卷号": "卷甲"}).json()["快照号"]
    克 = client.post("/自快照克隆", json={"快照号": 快}).json()
    assert 克["卷号"]
    删 = client.post("/强删快照", json={"快照号": 快}).json()
    assert 删["ok"] is False
    assert 删["错码"] == "忙点仍引用"


def test_删得手先_克隆明确拒绝留拒票(client):
    assert client.post("/演示清台").status_code == 200
    快 = client.post("/演示快照", json={"卷号": "卷甲"}).json()["快照号"]
    删 = client.post("/强删快照", json={"快照号": 快}).json()
    assert 删["ok"] is True

    拒 = client.post("/自快照克隆", json={"快照号": 快})
    assert 拒.status_code == 400
    票 = client.get("/拒票").json()
    assert any(r["快照号"] == 快 and r["动作"] == "克隆" and r["错码"] == "快照已作废" for r in 票)
    # 一路得手另一路拒绝，不得出现“删也绿克隆也绿”
    册 = client.get("/克隆册").json()
    assert not any(r["来源快照"] == 快 for r in 册)


def test_禁用作废钮冒充强删无效(client, 夹具):
    """未归零时把快照态直接置作废（模拟禁用钮绕过后端）必须被核对判红。"""
    夹具("busy_del_hold")
    快 = "快-甲1"
    from app.db import 连接

    c = 连接()
    try:
        c.execute("UPDATE 快照簿 SET 态='作废' WHERE 快照号=?", (快,))
        c.commit()
    finally:
        c.close()

    核 = client.get("/影卷核").json()
    未过 = {x["项"] for x in 核["检查"] if not x["过"]}
    assert "作废必有删账" in 未过
    assert 核["核对位"] == "未齐"

    忙核 = client.get(f"/忙点核?快照号={快}").json()
    assert 忙核["核对点"] == "未过"


def test_夹具半写账不得冒充作废凭据(client, 夹具):
    """账行缺拒因即半写；有引用时会话重删必须红并补完整账，不许借半截账变绿。"""
    夹具("busy_del_halfwrite")
    快 = "快-甲1"
    半 = 账行(client, 快)
    assert len(半) == 1 and 半[0]["拒因"] == ""

    核 = client.get(f"/忙点核?快照号={快}").json()
    assert 核["删账完整"] == "否"
    assert 核["核对点"] == "未过"

    重 = client.post("/自检/撕账再删", json={"快照号": 快}).json()
    assert 重["ok"] is False
    assert 重["错码"] == "忙点仍引用"
    完整 = [r for r in 账行(client, 快) if r["拒因"]]
    assert len(完整) == 1
    assert 簿行(client, 快)["态"] == "活"


def test_夹具对撞合法终态_另一路留拒票(client, 夹具):
    夹具("busy_del_race")
    快 = "快-甲1"
    assert 簿行(client, 快)["态"] == "作废"
    assert 账行(client, 快)[0]["错码"] == "作废"
    票 = [r for r in client.get("/拒票").json() if r["快照号"] == 快]
    assert any(r["动作"] == "克隆" and r["错码"] == "快照已作废" for r in 票)
    assert client.get("/影卷核").json()["核对位"] == "通过"


def test_夹具邻快照串票被判红(client, 夹具):
    夹具("busy_del_neighbor")
    核 = client.get("/影卷核").json()
    串 = [x for x in 核["检查"] if x["项"] == "邻快照删票不串"][0]
    assert 串["过"] is False
    assert 核["核对位"] == "未齐"
