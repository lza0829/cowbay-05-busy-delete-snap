"""释引用后再删：全部克隆释放、引用归零后才许作废绿；作废也须落完整删账。"""
import pytest


def 账行(client, 快照号):
    return [r for r in client.get("/删账").json() if r["快照号"] == 快照号]


def 簿行(client, 快照号):
    return [r for r in client.get("/快照簿").json() if r["快照号"] == 快照号][0]


def test_释克隆前强删仍红_归零后再删才绿(client):
    assert client.post("/演示清台").status_code == 200
    快 = client.post("/演示快照", json={"卷号": "卷甲"}).json()["快照号"]
    克 = client.post("/自快照克隆", json={"快照号": 快}).json()

    红 = client.post("/强删快照", json={"快照号": 快}).json()
    assert 红["ok"] is False

    释 = client.post("/释克隆", json={"克隆号": 克["克隆号"]}).json()
    assert 释["ok"] is True
    assert 释["引用数"] == 0

    绿 = client.post("/强删快照", json={"快照号": 快}).json()
    assert 绿["ok"] is True
    assert 绿["引用数"] == 0
    簿 = 簿行(client, 快)
    assert 簿["态"] == "作废"
    assert 簿["引用数"] == 0

    账 = 账行(client, 快)
    assert len(账) == 2
    作废账 = [r for r in 账 if r["错码"] == "作废"]
    assert len(作废账) == 1
    assert 作废账[0]["快照号"] == 快
    assert 作废账[0]["拒因"]

    核 = client.get(f"/忙点核?快照号={快}").json()
    assert 核["核对点"] == "通过"
    assert client.get("/影卷核").json()["核对位"] == "通过"


def test_引用未归零禁止作废绿(client, 夹具):
    """夹具里两个启用克隆；只释一个后再删仍红，全部释完才许绿。"""
    夹具("busy_del_hold")
    快 = "快-甲1"

    首 = client.post("/强删快照", json={"快照号": 快}).json()
    assert 首["ok"] is False
    assert 首["引用数"] == 2

    一 = client.post("/释克隆", json={"卷号": "克卷-甲1"}).json()
    assert 一["ok"] is True
    assert 一["引用数"] == 1

    中 = client.post("/强删快照", json={"快照号": 快}).json()
    assert 中["ok"] is False, "仍剩一个引用时作废必须红"
    assert 中["引用数"] == 1
    assert 簿行(client, 快)["态"] == "活"

    二 = client.post("/释克隆", json={"卷号": "克卷-甲2"}).json()
    assert 二["ok"] is True
    assert 二["引用数"] == 0

    末 = client.post("/强删快照", json={"快照号": 快}).json()
    assert 末["ok"] is True
    assert 簿行(client, 快)["态"] == "作废"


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


def test_无引用正例作废须绿并留删账(client, 夹具, tmp_path):
    夹具("busy_del_free")
    快 = "快-甲1"
    # 夹具故意把缓存引用数覆写成 5；克隆已全释，服务端现算为 0，作废须绿。
    assert 原库缓存引用(tmp_path, 快) == 5
    assert client.get(f"/忙点核?快照号={快}").json()["引用数"] == 0

    绿 = client.post("/强删快照", json={"快照号": 快}).json()
    assert 绿["ok"] is True
    assert 簿行(client, 快)["态"] == "作废"
    账 = 账行(client, 快)
    assert len(账) == 1
    assert 账[0]["错码"] == "作废"
    assert 账[0]["拒因"]


def test_重复释克隆留拒票不重复扣引用(client):
    assert client.post("/演示清台").status_code == 200
    快 = client.post("/演示快照", json={"卷号": "卷甲"}).json()["快照号"]
    克 = client.post("/自快照克隆", json={"快照号": 快}).json()
    client.post("/释克隆", json={"克隆号": 克["克隆号"]})
    再释 = client.post("/释克隆", json={"克隆号": 克["克隆号"]}).json()
    assert 再释["ok"] is False
    assert 再释["错码"] == "克隆已释"
    票 = client.get("/拒票").json()
    assert any(r["错码"] == "克隆已释" and r["快照号"] == 快 for r in 票)
