import React, { useCallback, useEffect, useState } from "react";
import { get, post } from "../api.js";
import Table from "../Table.jsx";

export default function 快照簿() {
  const [rows, setRows] = useState([]);
  const [克隆行, set克隆行] = useState([]);
  const [删账, set删账] = useState([]);
  const [明细, set明细] = useState([]);
  const [选中, set选中] = useState("");
  const [错, set错] = useState("");
  const [提示, set提示] = useState("");

  const 刷 = useCallback(async () => {
    set错("");
    const [快, 克, 账, 核] = await Promise.all([
      get("/快照簿"),
      get("/克隆册"),
      get("/删账"),
      get("/影卷核"),
    ]);
    setRows(快);
    set克隆行(克);
    set删账(账);
    set明细(核.明细 || []);
    set选中((前) => (前 && 快.some((x) => x.快照号 === 前) ? 前 : 快[0]?.快照号 || ""));
  }, []);

  useEffect(() => {
    刷().catch((e) => set错(String(e)));
  }, [刷]);

  const 当前 = 明细.find((x) => x.快照号 === 选中);
  // 引用数与克隆册过滤行数同源：页上直接数克隆册里“启”的行
  const 页上引用 = 克隆行.filter((k) => k.来源快照 === 选中 && k.态 === "启").length;
  const 版账 = 删账.filter((r) => r.快照号 === 选中);

  // 忙点强删与释引用后再删同批可点：两个按钮并排，互不禁用
  const 强删 = async () => {
    if (!选中) return;
    try {
      set错("");
      set提示("");
      const 返 = await post("/强删快照", { 快照号: 选中 });
      set提示(
        返.ok
          ? `强删绿：快照已作废（删号 ${返.删号}）；副本引用已归零。`
          : `强删红：${返.错码}；仍引用 ${返.仍引用克隆 || "-"}；删账已落（删号 ${返.删号}）。`
      );
      await 刷();
    } catch (e) {
      set错(String(e));
    }
  };

  const 释引用 = async () => {
    const 启 = 克隆行.filter((k) => k.来源快照 === 选中 && k.态 === "启");
    if (!启.length) {
      set提示("该快照无启用克隆可释。");
      return;
    }
    try {
      set错("");
      set提示("");
      const 返 = await post("/释克隆", { 克隆号: 启[0].克隆号 });
      set提示(`已释克隆 ${返.克隆号}，剩余引用 ${返.引用数}。`);
      await 刷();
    } catch (e) {
      set错(String(e));
    }
  };

  const 启克隆 = async () => {
    if (!选中) return;
    try {
      set错("");
      set提示("");
      const 返 = await post("/自快照克隆", { 快照号: 选中 });
      set提示(`已启克隆卷 ${返.卷号}。`);
      await 刷();
    } catch (e) {
      set错(String(e));
    }
  };

  const 下载删账 = () => {
    window.location.href = "/api/删账/导出";
  };

  return (
    <div className="卡">
      <h2>快照簿 · 忙点删快照</h2>
      <p>
        有克隆引用时点强删必须红并落删账；引用归零后才许作废绿。引用数按克隆册启用行现算，
        与下方克隆册过滤行数同源，读页即刷新。
      </p>
      {错 && <p className="错">{错}</p>}
      {提示 && <p className="凭">{提示}</p>}
      <div className="钮行">
        <select
          className="选"
          value={选中}
          onChange={(e) => set选中(e.target.value)}
          aria-label="选择快照"
        >
          {rows.map((r) => (
            <option key={r.快照号} value={r.快照号}>
              {r.快照号} · {r.态}
            </option>
          ))}
        </select>
        <button className="主" onClick={启克隆} disabled={!选中}>
          自快照克隆
        </button>
        <button className="红" onClick={强删} disabled={!选中}>
          忙点强删
        </button>
        <button onClick={释引用} disabled={!选中}>
          释一个克隆引用
        </button>
        <button onClick={下载删账}>下载删账 CSV</button>
        <button onClick={() => 刷().catch((e) => set错(String(e)))}>刷新</button>
      </div>
      {当前 && (
        <div className="格">
          <div className="项">快照号<b className="号">{当前.快照号}</b></div>
          <div className="项">态<b>{当前.态}</b></div>
          <div className="项">
            引用数<b className={页上引用 ? "忙" : "闲"}>{页上引用}</b>
          </div>
          <div className="项">删账有无<b>{当前.删账有无}</b></div>
          <div className="项">核对点<b>{页上引用 ? "行级待核" : "可作废"}</b></div>
        </div>
      )}
      <h3 className="小节">本快照删账</h3>
      <Table rows={版账} />
      <h3 className="小节">本快照克隆（过滤行数即引用数）</h3>
      <Table rows={克隆行.filter((k) => k.来源快照 === 选中)} />
      <h3 className="小节">快照明细（按快照号倒序）</h3>
      <Table rows={明细} />
    </div>
  );
}
