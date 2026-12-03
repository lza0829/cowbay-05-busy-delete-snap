"""卷快照 COW 层叠主链。

本分支（忙点删快照）在既有主链上收紧三件事：
  1. 引用数只认克隆册过滤行数，强删不再相信快照簿里可能过期的缓存列；
  2. 强删与克隆启卷都用 BEGIN IMMEDIATE 串行，交错时另一路必须明确拒绝并留痕；
  3. 强删无论成败都落一条完整删账行（快照号 + 拒因 + 引用水位），宣称作废却无账即错。
"""
from __future__ import annotations

from app import 共用
from app.共用 import (
    作废错码,
    影卷异常,
    拒因作废,
    克隆启态,
    克隆释态,
    立刻事务,
    新号,
    现在,
    引用计数,
    刷新引用,
    刷新全部引用,
    记拒票,
)


def 初始化(c) -> None:
    c.executescript(
        """
CREATE TABLE IF NOT EXISTS 卷册 (
  卷号 TEXT PRIMARY KEY,
  名 TEXT NOT NULL,
  态 TEXT NOT NULL,
  父快照 TEXT NOT NULL DEFAULT '',
  入册时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 快照簿 (
  快照号 TEXT PRIMARY KEY,
  源卷 TEXT NOT NULL,
  层代 INTEGER NOT NULL DEFAULT 1,
  态 TEXT NOT NULL DEFAULT '活',
  引用数 INTEGER NOT NULL DEFAULT 0,
  摘要 TEXT NOT NULL DEFAULT '',
  打时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cow层叠 (
  层号 TEXT PRIMARY KEY,
  快照号 TEXT NOT NULL,
  父层 TEXT NOT NULL DEFAULT '',
  序 INTEGER NOT NULL,
  摘要 TEXT NOT NULL,
  落时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 克隆册 (
  克隆号 TEXT PRIMARY KEY,
  卷号 TEXT NOT NULL,
  来源快照 TEXT NOT NULL,
  态 TEXT NOT NULL DEFAULT '启',
  启时 TEXT NOT NULL,
  释时 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 回滚点 (
  点号 TEXT PRIMARY KEY,
  卷号 TEXT NOT NULL,
  目标快照 TEXT NOT NULL,
  封印 TEXT NOT NULL DEFAULT '否',
  落时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 删账 (
  删号 TEXT PRIMARY KEY,
  快照号 TEXT NOT NULL,
  仍引用克隆 TEXT NOT NULL DEFAULT '',
  错码 TEXT NOT NULL,
  拒因 TEXT NOT NULL DEFAULT '',
  引用水位 INTEGER NOT NULL DEFAULT 0,
  记时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 拒票 (
  票号 TEXT PRIMARY KEY,
  快照号 TEXT NOT NULL,
  动作 TEXT NOT NULL,
  错码 TEXT NOT NULL,
  记时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 空桩 (
  名 TEXT PRIMARY KEY,
  说明 TEXT NOT NULL DEFAULT '',
  态 TEXT NOT NULL DEFAULT '空'
);
"""
    )
    共用.迁移(c)


def 演示清台(c) -> dict:
    初始化(c)
    for t in ("删账", "拒票", "回滚点", "克隆册", "cow层叠", "快照簿", "卷册"):
        c.execute(f"DELETE FROM {t}")
    ts = 现在()
    c.execute(
        "INSERT INTO 卷册(卷号,名,态,父快照,入册时) VALUES(?,?,?,?,?)",
        ("卷甲", "业务数据甲", "源", "", ts),
    )
    c.execute(
        "INSERT INTO 卷册(卷号,名,态,父快照,入册时) VALUES(?,?,?,?,?)",
        ("卷乙", "日志卷乙", "源", "", ts),
    )
    c.commit()
    return 总览(c)


def 总览(c) -> dict:
    return {
        "卷数": c.execute("SELECT COUNT(*) FROM 卷册").fetchone()[0],
        "快照数": c.execute("SELECT COUNT(*) FROM 快照簿").fetchone()[0],
        "活快照": c.execute("SELECT COUNT(*) FROM 快照簿 WHERE 态='活'").fetchone()[0],
        "作废快照": c.execute("SELECT COUNT(*) FROM 快照簿 WHERE 态='作废'").fetchone()[0],
        "层数": c.execute("SELECT COUNT(*) FROM cow层叠").fetchone()[0],
        "克隆数": c.execute("SELECT COUNT(*) FROM 克隆册").fetchone()[0],
        "启用克隆": c.execute(
            "SELECT COUNT(*) FROM 克隆册 WHERE 态=?", (克隆启态,)
        ).fetchone()[0],
        "回滚点": c.execute("SELECT COUNT(*) FROM 回滚点").fetchone()[0],
        "删账行": c.execute("SELECT COUNT(*) FROM 删账").fetchone()[0],
    }


def 演示快照(c, 卷号: str = "卷甲") -> dict:
    卷 = c.execute("SELECT * FROM 卷册 WHERE 卷号=?", (卷号,)).fetchone()
    if not 卷:
        raise 影卷异常("源卷不存在")
    if 卷["态"] not in ("源", "克隆"):
        raise 影卷异常("卷态不可打快照")
    ts = 现在()
    快照号 = 新号("快")
    层号 = 新号("层")
    摘要 = f"cow:{卷号}:{ts[-8:]}"
    代 = (
        c.execute("SELECT COALESCE(MAX(层代),0)+1 FROM 快照簿 WHERE 源卷=?", (卷号,)).fetchone()[0]
    )
    父层 = ""
    上行 = c.execute(
        "SELECT 层号 FROM cow层叠 WHERE 快照号 IN (SELECT 快照号 FROM 快照簿 WHERE 源卷=? AND 态!='作废') ORDER BY 序 DESC LIMIT 1",
        (卷号,),
    ).fetchone()
    if 上行:
        父层 = 上行["层号"]
    c.execute(
        "INSERT INTO 快照簿(快照号,源卷,层代,态,引用数,摘要,打时) VALUES(?,?,?,?,?,?,?)",
        (快照号, 卷号, 代, "活", 0, 摘要, ts),
    )
    序 = c.execute("SELECT COALESCE(MAX(序),0)+1 FROM cow层叠").fetchone()[0]
    c.execute(
        "INSERT INTO cow层叠(层号,快照号,父层,序,摘要,落时) VALUES(?,?,?,?,?,?)",
        (层号, 快照号, 父层, 序, 摘要, ts),
    )
    c.commit()
    return {"快照号": 快照号, "层号": 层号, "层代": 代, "总览": 总览(c)}


def 自快照克隆(c, 快照号: str) -> dict:
    拒绝 = ""
    with 立刻事务(c):
        快 = c.execute("SELECT * FROM 快照簿 WHERE 快照号=?", (快照号,)).fetchone()
        if not 快:
            raise 影卷异常("快照不存在")
        if 快["态"] == 作废错码:
            # 与强删交错：删除方先得手，克隆这一路明确拒绝并留核票（须提交后再抛）
            记拒票(c, 快照号, "克隆", "快照已作废")
            拒绝 = "作废快照不可克隆"
        else:
            ts = 现在()
            卷号 = 新号("克卷")
            克隆号 = 新号("克")
            c.execute(
                "INSERT INTO 卷册(卷号,名,态,父快照,入册时) VALUES(?,?,?,?,?)",
                (卷号, f"克隆自{快照号[-6:]}", "克隆", 快照号, ts),
            )
            c.execute(
                "INSERT INTO 克隆册(克隆号,卷号,来源快照,态,启时,释时) VALUES(?,?,?,?,?,?)",
                (克隆号, 卷号, 快照号, 克隆启态, ts, ""),
            )
            刷新引用(c, 快照号)
    if 拒绝:
        raise 影卷异常(拒绝)
    return {"克隆号": 克隆号, "卷号": 卷号, "总览": 总览(c)}


def 释克隆(c, 克隆号: str = "", 卷号: str = "") -> dict:
    """释放一个克隆引用。全部克隆释放后，引用数归零，快照才许作废。"""
    if not 克隆号 and not 卷号:
        raise 影卷异常("须给克隆号或卷号")
    with 立刻事务(c):
        if 克隆号:
            行 = c.execute("SELECT * FROM 克隆册 WHERE 克隆号=?", (克隆号,)).fetchone()
        else:
            行 = c.execute(
                "SELECT * FROM 克隆册 WHERE 卷号=? AND 态=? ORDER BY 启时 DESC LIMIT 1",
                (卷号, 克隆启态),
            ).fetchone()
        if not 行:
            raise 影卷异常("克隆不存在")
        if 行["态"] == 克隆释态:
            记拒票(c, 行["来源快照"], "释克隆", "克隆已释")
            return {"ok": False, "错码": "克隆已释", "克隆号": 行["克隆号"]}
        释时 = 现在()
        c.execute(
            "UPDATE 克隆册 SET 态=?, 释时=? WHERE 克隆号=?",
            (克隆释态, 释时, 行["克隆号"]),
        )
        c.execute(
            "UPDATE 卷册 SET 态='已释' WHERE 卷号=?", (行["卷号"],)
        )
        水位 = 刷新引用(c, 行["来源快照"])
    return {
        "ok": True,
        "克隆号": 行["克隆号"],
        "卷号": 行["卷号"],
        "快照号": 行["来源快照"],
        "引用数": 水位,
        "总览": 总览(c),
    }


def 强删快照(c, 快照号: str) -> dict:
    """兼容旧入口：转交忙点删快照模块（只此一处实现，避免两套删证）。"""
    from app.modules import 忙点删快照

    return 忙点删快照.强删(c, 快照号)


def 封印回滚点(c, 卷号: str, 目标快照: str) -> dict:
    卷 = c.execute("SELECT * FROM 卷册 WHERE 卷号=?", (卷号,)).fetchone()
    快 = c.execute("SELECT * FROM 快照簿 WHERE 快照号=?", (目标快照,)).fetchone()
    if not 卷 or not 快:
        raise 影卷异常("卷或快照不存在")
    if 快["态"] == 作废错码:
        raise 影卷异常("作废快照不可封印")
    if 快["源卷"] != 卷号 and 卷["父快照"] != 目标快照:
        # 允许源卷回滚到本卷快照；克隆卷也可钉到来源快照
        if 快["源卷"] != 卷["父快照"] and 卷["态"] == "源" and 快["源卷"] != 卷号:
            raise 影卷异常("快照不属于该卷链")
    点号 = 新号("回")
    c.execute(
        "INSERT INTO 回滚点(点号,卷号,目标快照,封印,落时) VALUES(?,?,?,?,?)",
        (点号, 卷号, 目标快照, "是", 现在()),
    )
    c.execute("UPDATE 快照簿 SET 态='封印' WHERE 快照号=?", (目标快照,))
    c.commit()
    return {"点号": 点号, "总览": 总览(c)}


def 删账行们(c, 快照号: str = ""):
    if 快照号:
        return c.execute(
            "SELECT * FROM 删账 WHERE 快照号=? ORDER BY 快照号 DESC, 记时 DESC",
            (快照号,),
        ).fetchall()
    return c.execute("SELECT * FROM 删账 ORDER BY 快照号 DESC, 记时 DESC").fetchall()


def 快照明细(c) -> list[dict]:
    """每条快照带：注册引用数（克隆册现算）、快照簿缓存数、删账有无。"""
    明细 = []
    for 快 in c.execute("SELECT * FROM 快照簿 ORDER BY 快照号 DESC").fetchall():
        引用 = 引用计数(c, 快["快照号"])
        账 = c.execute(
            "SELECT COUNT(*) FROM 删账 WHERE 快照号=? AND 拒因 != ''",
            (快["快照号"],),
        ).fetchone()[0]
        明细.append(
            {
                "快照号": 快["快照号"],
                "源卷": 快["源卷"],
                "态": 快["态"],
                "引用数": 引用,
                "缓存引用数": 快["引用数"],
                "删账有无": "有" if 账 else "无",
                "删账行数": 账,
            }
        )
    return 明细


def 影卷核(c) -> dict:
    # 页上引用数与克隆册过滤行数同源：读核即刷新缓存列后再核。
    刷新全部引用(c)
    c.commit()
    卷数 = c.execute("SELECT COUNT(*) FROM 卷册").fetchone()[0]
    快照簿数 = c.execute("SELECT COUNT(*) FROM 快照簿").fetchone()[0]
    层 = c.execute("SELECT COUNT(*) FROM cow层叠").fetchone()[0]
    引用和 = int(
        c.execute(
            "SELECT COUNT(*) FROM 克隆册 WHERE 态=?", (克隆启态,)
        ).fetchone()[0]
    )
    缓存和 = c.execute("SELECT COALESCE(SUM(引用数),0) FROM 快照簿").fetchone()[0]
    克隆 = c.execute("SELECT COUNT(*) FROM 克隆册").fetchone()[0]
    启用克隆 = c.execute(
        "SELECT COUNT(*) FROM 克隆册 WHERE 态=?", (克隆启态,)
    ).fetchone()[0]
    封印点 = c.execute("SELECT COUNT(*) FROM 回滚点 WHERE 封印='是'").fetchone()[0]
    删账行 = c.execute("SELECT COUNT(*) FROM 删账").fetchone()[0]
    空账行 = c.execute(
        "SELECT COUNT(*) FROM 删账 WHERE 拒因='' OR 快照号='' OR 错码=''"
    ).fetchone()[0]
    悬空账 = c.execute(
        "SELECT COUNT(*) FROM 删账 WHERE 快照号 NOT IN (SELECT 快照号 FROM 快照簿)"
    ).fetchone()[0]
    作废快照 = c.execute("SELECT 快照号 FROM 快照簿 WHERE 态='作废'").fetchall()
    无账作废 = 0
    for 快 in 作废快照:
        账 = c.execute(
            "SELECT COUNT(*) FROM 删账 WHERE 快照号=? AND 错码=? AND 拒因=?",
            (快["快照号"], 作废错码, 拒因作废),
        ).fetchone()[0]
        if 账 == 0:
            无账作废 += 1
    串票 = 0
    for 删 in c.execute("SELECT * FROM 删账").fetchall():
        if 删["仍引用克隆"]:
            卷号们 = [x for x in 删["仍引用克隆"].split(",") if x]
            for 卷号 in 卷号们:
                克 = c.execute(
                    "SELECT * FROM 克隆册 WHERE 卷号=?", (卷号,)
                ).fetchone()
                if not 克 or 克["来源快照"] != 删["快照号"]:
                    串票 += 1

    检查 = [
        ("卷册非空", 卷数 >= 1, f"卷数={卷数}"),
        ("快照簿非空", 快照簿数 >= 1, f"快照簿={快照簿数}"),
        ("层叠非空", 层 >= 1, f"层数={层}"),
        (
            "引用数与克隆册同源",
            缓存和 == 引用和,
            f"快照簿缓存和={缓存和}，克隆册启用行={引用和}",
        ),
        (
            "删账行完整",
            空账行 == 0,
            f"空账行={空账行}（缺快照号/错码/拒因即半写）",
        ),
        ("删账不悬空", 悬空账 == 0, f"悬空账={悬空账}"),
        (
            "作废必有删账",
            无账作废 == 0,
            f"无账作废={无账作废}（宣称删成却无删账即错）",
        ),
        ("邻快照删票不串", 串票 == 0, f"串票={串票}"),
        (
            "封印或克隆留痕",
            (封印点 >= 1 or 克隆 >= 1 or 删账行 >= 1),
            f"封印点={封印点}，克隆={克隆}，删账={删账行}",
        ),
    ]
    核对 = all(过 for _, 过, _ in 检查)
    return {
        "卷数": 卷数,
        "有效快照": 快照簿数,
        "层数": 层,
        "引用和": 引用和,
        "克隆数": 克隆,
        "启用克隆": 启用克隆,
        "封印回滚点": 封印点,
        "删账行": 删账行,
        "核对位": "通过" if 核对 else "未齐",
        "检查": [{"项": 名, "过": 过, "detail": 细} for 名, 过, 细 in 检查],
        "明细": 快照明细(c),
    }
