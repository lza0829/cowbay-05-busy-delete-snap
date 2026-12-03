#!/usr/bin/env python3
"""克隆强删对撞：对正在运行的服务做忙点强删 / 释克隆 / 交错对撞演示。

用法：
    python3 scripts/克隆强删对撞.py [--基址 http://127.0.0.1:12600]

演示链：打快照 → 克隆 → 强删红 → 释克隆 → 再删绿。
对撞段：同一快照上一路克隆启卷、一路强删并发发起；只许一种合法终态，
另一路必须明确拒绝并留下可核对痕迹（删账或拒票）。
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request

基址 = "http://127.0.0.1:12600"


def 编码路(路: str) -> str:
    """含中文与空格的路径段逐个百分号编码，查询串保留原有编码。"""
    if "?" in 路:
        路径, 查询 = 路.split("?", 1)
    else:
        路径, 查询 = 路, ""
    路径 = "/".join(urllib.parse.quote(段, safe="") for 段 in 路径.split("/"))
    if 查询:
        片段 = []
        for 参 in 查询.split("&"):
            if "=" in 参:
                键, 值 = 参.split("=", 1)
                片段.append(urllib.parse.quote(键, safe="") + "=" + urllib.parse.quote(值, safe=""))
            else:
                片段.append(urllib.parse.quote(参, safe=""))
        查询 = "&".join(片段)
    return 路径 + (("?" + 查询) if 查询 else "")


def 请求(方法: str, 路: str, 体: dict | None = None):
    数据 = json.dumps(体).encode() if 体 is not None else None
    请求 = urllib.request.Request(
        基址 + 编码路(路),
        data=数据,
        method=方法,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(请求, timeout=15) as r:
            文本 = r.read().decode("utf-8")
            try:
                return r.status, json.loads(文本)
            except json.JSONDecodeError:
                return r.status, 文本
    except urllib.error.HTTPError as e:
        文本 = e.read().decode("utf-8")
        try:
            return e.code, json.loads(文本)
        except json.JSONDecodeError:
            return e.code, 文本


def get(路):
    return 请求("GET", 路)


def post(路, 体=None):
    return 请求("POST", 路, 体 or {})


def 账行(快照号):
    _, 行们 = get("/删账")
    return [r for r in 行们 if r["快照号"] == 快照号]


def 簿行(快照号):
    _, 行们 = get("/快照簿")
    return [r for r in 行们 if r["快照号"] == 快照号][0]


def 打印(标, 值):
    print(f"  {标}: {值}")


def 演示链() -> bool:
    print("== 演示链：打快照 → 克隆 → 强删红 → 释克隆 → 再删绿 ==")
    post("/演示清台")
    快 = post("/演示快照", {"卷号": "卷甲"})[1]["快照号"]
    打印("快照号", 快)
    克 = post("/自快照克隆", {"快照号": 快})[1]
    打印("克隆号", 克["克隆号"])
    打印("克隆卷", 克["卷号"])

    红 = post("/强删快照", {"快照号": 快})[1]
    打印("忙点强删", f"ok={红['ok']} 错码={红.get('错码')} 引用数={红.get('引用数')}")
    账 = 账行(快)
    打印("删账行数", len(账))
    打印("删账错码", 账[0]["错码"] if 账 else "-")
    打印("删账拒因", 账[0]["拒因"] if 账 else "-")
    if 红["ok"] is not False or 红.get("错码") != "忙点仍引用" or not 账:
        print("!! 忙点强删未红或未落删账")
        return False
    if 簿行(快)["态"] != "活":
        print("!! 引用未归零却已作废")
        return False

    释 = post("/释克隆", {"克隆号": 克["克隆号"]})[1]
    打印("释克隆", f"ok={释['ok']} 引用数={释['引用数']}")
    绿 = post("/强删快照", {"快照号": 快})[1]
    打印("归零后强删", f"ok={绿['ok']} 引用数={绿['引用数']}")
    簿 = 簿行(快)
    打印("快照态", 簿["态"])
    打印("删账行数", len(账行(快)))
    if 绿["ok"] is not True or 簿["态"] != "作废":
        print("!! 引用归零后作废未绿")
        return False
    if len(账行(快)) != 2:
        print("!! 作废绿必须同样落删账")
        return False
    核 = get(f"/忙点核?快照号={快}")[1]
    打印("忙点核", 核["核对点"])
    return 核["核对点"] == "通过"


def 对撞(轮: int = 12) -> bool:
    print("\n== 对撞：强删与克隆启卷同窗 ==")
    合法终态 = {"克隆得手": 0, "删得手": 0}
    for 序 in range(轮):
        post("/演示清台")
        快 = post("/演示快照", {"卷号": "卷甲"})[1]["快照号"]
        结果 = {}

        def 克隆路():
            结果["克隆"] = post("/自快照克隆", {"快照号": 快})

        def 删路():
            结果["删"] = post("/强删快照", {"快照号": 快})

        甲 = threading.Thread(target=克隆路)
        乙 = threading.Thread(target=删路)
        甲.start()
        乙.start()
        甲.join()
        乙.join()

        克隆码, 克隆体 = 结果["克隆"]
        删码, 删体 = 结果["删"]
        册 = [r for r in get("/克隆册")[1] if r["来源快照"] == 快]
        簿 = 簿行(快)
        账 = 账行(快)
        票 = [r for r in get("/拒票")[1] if r["快照号"] == 快]

        if 簿["态"] == "作废" and not 册 and 删体.get("ok") is True:
            # 删得手：克隆那一路必须明确拒绝并留拒票
            if 克隆码 != 400 or not 票:
                print(f"!! 第{序}轮 删得手但克隆路未明确拒绝/未留拒票：{克隆码} {克隆体} 票={票}")
                return False
            合法终态["删得手"] += 1
        elif 簿["态"] == "活" and len(册) == 1 and 克隆码 == 200 and 删体.get("ok") is False:
            # 克隆得手：强删那一路必须红并落删账
            if not 账:
                print(f"!! 第{序}轮 克隆得手但强删未落删账")
                return False
            合法终态["克隆得手"] += 1
        else:
            print(f"!! 第{序}轮 非法终态：簿态={簿['态']} 册={len(册)} 克隆码={克隆码} 删体={删体}")
            return False

    print(f"  合法终态分布: {合法终态}（另一路均明确拒绝并留痕）")
    核 = get("/影卷核")[1]
    打印("影卷核对位", 核["核对位"])
    if 核["核对位"] != "通过":
        未过 = [x for x in 核["检查"] if not x["过"]]
        print(f"!! 影卷核未齐：{未过}")
        return False
    return True


def 删账导出检查() -> bool:
    print("\n== 删账导出：按快照号倒序、三列以上非空 ==")
    # 现做三笔忙点强删，保证本次演示有三行以上删账
    post("/演示清台")
    快照号们 = []
    for _ in range(3):
        快 = post("/演示快照", {"卷号": "卷甲"})[1]["快照号"]
        快照号们.append(快)
        post("/自快照克隆", {"快照号": 快})
        post("/强删快照", {"快照号": 快})
    _, 行们 = get("/删账")
    _, 文本 = get("/删账/导出")
    行们 = sorted(行们, key=lambda r: r["快照号"], reverse=True)
    数据行 = [x for x in 文本.splitlines()[1:] if x]
    打印("删账行数", len(行们))
    打印("导出数据行", len(数据行))
    if len(行们) < 3:
        print(f"!! 演示须至少三行删账（现有 {len(行们)} 行）")
        return False
    for 行 in 行们[:3]:
        if not (行["快照号"] and 行["错码"] and 行["拒因"]):
            print(f"!! 删账行有空字段：{行}")
            return False
    if len(数据行) != len(行们):
        print(f"!! 导出行数与删账行数不一致：{len(数据行)} vs {len(行们)}")
        return False
    序号 = [x.split(",")[1] for x in 数据行[:3]]
    if 序号 != sorted(序号, reverse=True):
        print(f"!! 导出未按快照号倒序：{序号}")
        return False
    打印("倒序前三", 序号)
    return True


def main() -> int:
    global 基址
    解 = argparse.ArgumentParser()
    解.add_argument("--基址", default=基址)
    参 = 解.parse_args()
    基址 = 参.基址.rstrip("/")

    码, 健 = get("/健康")
    if 码 != 200:
        print(f"服务未就绪：{码} {健}")
        return 2
    print(f"服务 {基址} 健康")

    过 = 演示链()
    过 = 对撞() and 过
    过 = 删账导出检查() and 过
    print("\n结论：", "全绿" if 过 else "有红")
    return 0 if 过 else 1


if __name__ == "__main__":
    sys.exit(main())
