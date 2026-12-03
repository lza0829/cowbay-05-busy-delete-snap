"""影卷跨模块共用件：编号、时间、立刻事务、引用计数与删账/拒票票根。

删证架构（本实现选定一种，册与位不双写）：
  * 只落删账侧（册）：忙点强删被拒时写完整删账行，快照行不写“拒删”位。
  * 成功作废也必须写一条完整删账行；宣称删成却无删账即错。
  * 引用数的唯一事实源是克隆册中“态=启”的过滤行数；快照簿的引用数列只是
    事务内缓存，页上两数同源刷新。
"""
from __future__ import annotations

import csv
import io
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

# 固定错码：忙点强删的删账错码必须可断言
忙点错码 = "忙点仍引用"
作废错码 = "作废"
已作废错码 = "已作废"

拒因忙点 = "快照仍被克隆引用，禁止作废"
拒因作废 = "引用归零，允许作废"
拒因已作废 = "快照已作废，重复强删"
拒因克隆已释 = "克隆已释，重复释放"

克隆启态 = "启"
克隆释态 = "释"


class 影卷异常(Exception):
    pass


def 现在() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def 新号(前缀: str) -> str:
    return f"{前缀}-{uuid.uuid4().hex[:10]}"


@contextmanager
def 立刻事务(c):
    """立刻拿写锁：强删与克隆启卷在同一窗口只能串行，失败整笔回滚。"""
    if c.in_transaction:
        c.commit()
    c.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        c.rollback()
        raise
    else:
        c.commit()


def 引用计数(c, 快照号: str) -> int:
    """引用数的唯一事实源：克隆册里来源快照等于它且未释放的行数。"""
    return int(
        c.execute(
            "SELECT COUNT(*) FROM 克隆册 WHERE 来源快照=? AND 态=?",
            (快照号, 克隆启态),
        ).fetchone()[0]
    )


def 刷新引用(c, 快照号: str) -> int:
    """把克隆册过滤行数同源刷进快照簿的引用数列（缓存，不作事实源）。"""
    n = 引用计数(c, 快照号)
    c.execute("UPDATE 快照簿 SET 引用数=? WHERE 快照号=?", (n, 快照号))
    return n


def 刷新全部引用(c) -> None:
    for 行 in c.execute("SELECT 快照号 FROM 快照簿").fetchall():
        刷新引用(c, 行["快照号"])


def 记删账(
    c,
    快照号: str,
    仍引用克隆: str,
    错码: str,
    拒因: str,
    引用水位: int,
) -> str:
    删号 = 新号("删")
    c.execute(
        "INSERT INTO 删账(删号,快照号,仍引用克隆,错码,拒因,引用水位,记时)"
        " VALUES(?,?,?,?,?,?,?)",
        (删号, 快照号, 仍引用克隆, 错码, 拒因, int(引用水位), 现在()),
    )
    return 删号


def 记拒票(c, 快照号: str, 动作: str, 错码: str) -> str:
    票号 = 新号("票")
    c.execute(
        "INSERT INTO 拒票(票号,快照号,动作,错码,记时) VALUES(?,?,?,?,?)",
        (票号, 快照号, 动作, 错码, 现在()),
    )
    return 票号


def 删账完整(行) -> bool:
    """删账行必须带快照号与拒因；半写行不得当删证。"""
    try:
        return bool(行["快照号"]) and bool(行["错码"]) and bool(行["拒因"])
    except (KeyError, IndexError):
        return False


def 删账排序键(行) -> tuple:
    return (str(行["快照号"]), str(行["记时"]))


def 删账CSV(行们) -> str:
    """删账按快照号倒序导出；固定列序，空值也占位以便核对。"""
    列 = ("删号", "快照号", "仍引用克隆", "错码", "拒因", "引用水位", "记时")
    缓 = io.StringIO()
    w = csv.writer(缓, lineterminator="\n")
    w.writerow(列)
    for 行 in 行们:
        w.writerow([行[k] if k in 行.keys() else "" for k in 列])
    return 缓.getvalue()


def 迁移(c) -> None:
    """老库升级：补删账拒因/引用水位、克隆册态/释时，并建拒票表。"""
    c.executescript(
        """
CREATE TABLE IF NOT EXISTS 拒票 (
  票号 TEXT PRIMARY KEY,
  快照号 TEXT NOT NULL,
  动作 TEXT NOT NULL,
  错码 TEXT NOT NULL,
  记时 TEXT NOT NULL
);
"""
    )
    删账列 = {r["name"] for r in c.execute("PRAGMA table_info(删账)")}
    if "拒因" not in 删账列:
        c.execute("ALTER TABLE 删账 ADD COLUMN 拒因 TEXT NOT NULL DEFAULT ''")
    if "引用水位" not in 删账列:
        c.execute("ALTER TABLE 删账 ADD COLUMN 引用水位 INTEGER NOT NULL DEFAULT 0")
    克列 = {r["name"] for r in c.execute("PRAGMA table_info(克隆册)")}
    if "态" not in 克列:
        c.execute("ALTER TABLE 克隆册 ADD COLUMN 态 TEXT NOT NULL DEFAULT '启'")
    if "释时" not in 克列:
        c.execute("ALTER TABLE 克隆册 ADD COLUMN 释时 TEXT NOT NULL DEFAULT ''")


def 载入夹具文件(c, 路径: Path, 清台: bool = True) -> dict:
    import json

    数据 = json.loads(Path(路径).read_text(encoding="utf-8"))
    return 载入夹具数据(c, 数据, 清台=清台)


def 载入夹具数据(c, 数据: dict, 清台: bool = True) -> dict:
    """把夹具装进库。夹具可含：卷、快照、克隆、删账、拒票；引用数一律按克隆册重算。"""
    if 清台:
        for 表 in ("删账", "拒票", "回滚点", "克隆册", "cow层叠", "快照簿", "卷册"):
            c.execute(f"DELETE FROM {表}")
    ts = 现在()

    卷们 = 数据.get("卷") or []
    for 卷 in 卷们:
        c.execute(
            "INSERT INTO 卷册(卷号,名,态,父快照,入册时) VALUES(?,?,?,?,?)",
            (
                卷["卷号"],
                str(卷.get("名", 卷["卷号"])),
                str(卷.get("态", "源")),
                str(卷.get("父快照", "")),
                str(卷.get("入册时", ts)),
            ),
        )

    序 = 0
    快们 = 数据.get("快照") or []
    for 快 in 快们:
        快照号 = 快["快照号"]
        源卷 = str(快.get("源卷", "卷甲"))
        if not c.execute("SELECT 1 FROM 卷册 WHERE 卷号=?", (源卷,)).fetchone():
            c.execute(
                "INSERT INTO 卷册(卷号,名,态,父快照,入册时) VALUES(?,?,?,?,?)",
                (源卷, 源卷, "源", "", ts),
            )
        c.execute(
            "INSERT INTO 快照簿(快照号,源卷,层代,态,引用数,摘要,打时)"
            " VALUES(?,?,?,?,?,?,?)",
            (
                快照号,
                源卷,
                int(快.get("层代", 序 + 1)),
                str(快.get("态", "活")),
                0,
                str(快.get("摘要", f"fixture:{快照号}")),
                str(快.get("打时", ts)),
            ),
        )
        序 += 1
        层号 = str(快.get("层号", f"层-{快照号}"))
        c.execute(
            "INSERT INTO cow层叠(层号,快照号,父层,序,摘要,落时) VALUES(?,?,?,?,?,?)",
            (层号, 快照号, str(快.get("父层", "")), 序, f"fixture:{快照号}", ts),
        )

    克们 = 数据.get("克隆") or []
    for 克 in 克们:
        卷号 = str(克["卷号"])
        if not c.execute("SELECT 1 FROM 卷册 WHERE 卷号=?", (卷号,)).fetchone():
            c.execute(
                "INSERT INTO 卷册(卷号,名,态,父快照,入册时) VALUES(?,?,?,?,?)",
                (卷号, f"克隆自{克['来源快照'][-6:]}", "克隆", str(克["来源快照"]), ts),
            )
        c.execute(
            "INSERT INTO 克隆册(克隆号,卷号,来源快照,态,启时,释时) VALUES(?,?,?,?,?,?)",
            (
                str(克["克隆号"]),
                卷号,
                str(克["来源快照"]),
                str(克.get("态", 克隆启态)),
                str(克.get("启时", ts)),
                str(克.get("释时", "")),
            ),
        )

    删们 = 数据.get("删账") or []
    for 删 in 删们:
        c.execute(
            "INSERT INTO 删账(删号,快照号,仍引用克隆,错码,拒因,引用水位,记时)"
            " VALUES(?,?,?,?,?,?,?)",
            (
                str(删["删号"]),
                str(删["快照号"]),
                str(删.get("仍引用克隆", "")),
                str(删["错码"]),
                str(删.get("拒因", "")),
                int(删.get("引用水位", 0)),
                str(删.get("记时", ts)),
            ),
        )

    票们 = 数据.get("拒票") or []
    for 票 in 票们:
        c.execute(
            "INSERT INTO 拒票(票号,快照号,动作,错码,记时) VALUES(?,?,?,?,?)",
            (
                str(票["票号"]),
                str(票["快照号"]),
                str(票.get("动作", "强删")),
                str(票["错码"]),
                str(票.get("记时", ts)),
            ),
        )

    刷新全部引用(c)
    # 允许夹具故意留下“缓存陈旧”的快照簿引用数：服务端只认克隆册，仍须判红。
    覆写 = 数据.get("缓存引用覆写") or {}
    for 快照号, 数 in 覆写.items():
        c.execute(
            "UPDATE 快照簿 SET 引用数=? WHERE 快照号=?", (int(数), str(快照号))
        )
    c.commit()
    return {"载入": str(数据.get("名", "夹具")), "快照数": len(快们), "克隆数": len(克们)}
