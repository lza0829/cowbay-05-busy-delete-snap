import React, { useCallback, useEffect, useState } from "react";
import { get, post } from "../api.js";
import Table from "../Table.jsx";

export default function 克隆册() {
  const [rows, setRows] = useState([]);
  const [快照, set快照] = useState([]);
  const [错, set错] = useState("");
  const [提示, set提示] = useState("");

  const 刷 = useCallback(async () => {
    set错("");
    const [克, 快] = await Promise.all([get("/克隆册"), get("/快照簿")]);
    setRows(克);
    set快照(快);
  }, []);

  useEffect(() => {
    刷().catch((e) => set错(String(e)));
  }, [刷]);

  const 克隆 = async () => {
    const 活 = 快照.find((x) => x.态 === "活" && x.引用数 >= 0);
    if (!活) {
      set错("无可用快照");
      return;
    }
    try {
      set错("");
      set提示("");
      const 返 = await post("/自快照克隆", { 快照号: 活.快照号 });
      set提示(`已启克隆卷 ${返.卷号}。`);
      await 刷();
    } catch (e) {
      set错(String(e));
    }
  };

  const 释 = async (克隆号) => {
    try {
      set错("");
      set提示("");
      const 返 = await post("/释克隆", { 克隆号 });
      set提示(`已释 ${返.克隆号}，来源快照剩余引用 ${返.引用数}。`);
      await 刷();
    } catch (e) {
      set错(String(e));
    }
  };

  const 启用行 = rows.filter((r) => r.态 === "启");

  return (
    <div className="卡">
      <h2>克隆册</h2>
      <p>自最新活快照启克隆卷；释克隆后引用数同源回落到克隆册启用行数。</p>
      {错 && <p className="错">{错}</p>}
      {提示 && <p className="凭">{提示}</p>}
      <div className="钮行">
        <button className="主" onClick={克隆}>
          自快照克隆
        </button>
        <button onClick={() => 刷().catch((e) => set错(String(e)))}>刷新</button>
      </div>
      <div className="格">
        <div className="项">克隆总行<b>{rows.length}</b></div>
        <div className="项">启用克隆<b className={启用行.length ? "忙" : "闲"}>{启用行.length}</b></div>
      </div>
      <div className="表壳">
        <table>
          <thead>
            <tr>
              <th>克隆号</th>
              <th>卷号</th>
              <th>来源快照</th>
              <th>态</th>
              <th>启时</th>
              <th>释时</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.克隆号}>
                <td>{r.克隆号}</td>
                <td>{r.卷号}</td>
                <td>{r.来源快照}</td>
                <td>{r.态}</td>
                <td>{r.启时}</td>
                <td>{r.释时}</td>
                <td>
                  {r.态 === "启" ? (
                    <button onClick={() => 释(r.克隆号)}>释引用</button>
                  ) : (
                    <span className="空">已释</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!rows.length && <p className="空">暂无行</p>}
      </div>
    </div>
  );
}
