import React, { useEffect, useState } from "react";
import { get } from "../api.js";
import Table from "../Table.jsx";

export default function 删账() {
  const [rows, setRows] = useState([]);
  const [错, set错] = useState("");

  const 刷 = async () => {
    set错("");
    setRows(await get("/删账"));
  };

  useEffect(() => {
    刷().catch((e) => set错(String(e)));
  }, []);

  const 下载 = () => {
    window.location.href = "/api/删账/导出";
  };

  const 倒序三行 = rows.slice(0, 3).every((r) => r.快照号 && r.错码 && r.拒因);

  return (
    <div className="卡">
      <h2>删账</h2>
      <p>
        按快照号倒序。忙点强删与成功作废都落完整删账：快照号、错码、拒因、引用水位俱在。
        导出 CSV 可直接下载。
      </p>
      {错 && <p className="错">{错}</p>}
      <div className="钮行">
        <button className="主" onClick={下载}>
          下载删账 CSV
        </button>
        <button onClick={() => 刷().catch((e) => set错(String(e)))}>刷新</button>
      </div>
      <div className="格">
        <div className="项">删账行<b>{rows.length}</b></div>
        <div className="项">
          倒序前三行<b className={倒序三行 && rows.length ? "闲" : "忙"}>{倒序三行 ? "齐" : "缺"}</b>
        </div>
      </div>
      <Table rows={rows} />
    </div>
  );
}
