import React, { useEffect, useState } from "react";
import { get } from "../api.js";

export default function 影卷核() {
  const [核, set核] = useState(null);
  const [错, set错] = useState("");
  const 刷 = async () => {
    set错("");
    set核(await get("/影卷核"));
  };
  useEffect(() => {
    刷().catch((e) => set错(String(e)));
  }, []);
  return (
    <div className="卡">
      <h2>影卷核</h2>
      <p>快照簿、克隆册、删账、影卷同动核对；引用数按克隆册过滤行数同源。</p>
      {错 && <p className="错">{错}</p>}
      <div className="钮行">
        <button onClick={() => 刷().catch((e) => set错(String(e)))}>刷新</button>
      </div>
      {核 && (
        <>
          <div className="格">
            {Object.entries(核)
              .filter(([k]) => k !== "检查" && k !== "明细")
              .map(([k, v]) => (
                <div className="项" key={k}>
                  {k}
                  <b className={k === "核对位" ? (v === "通过" ? "闲" : "忙") : ""}>{String(v)}</b>
                </div>
              ))}
          </div>
          <h3 className="小节">核对项</h3>
          <div className="票行">
            {核.检查?.map((x) => (
              <div key={x.项} className={"票 " + (x.过 ? "过" : "未")}>
                <strong>{x.过 ? "✓" : "✗"} {x.项}</strong>
                <span>{x.detail}</span>
              </div>
            ))}
          </div>
          <h3 className="小节">快照明细（按快照号倒序）</h3>
          <div className="表壳">
            <table>
              <thead>
                <tr>
                  <th>快照号</th>
                  <th>源卷</th>
                  <th>态</th>
                  <th>引用数</th>
                  <th>缓存引用数</th>
                  <th>删账有无</th>
                  <th>删账行数</th>
                </tr>
              </thead>
              <tbody>
                {(核.明细 || []).map((r) => (
                  <tr key={r.快照号}>
                    <td>{r.快照号}</td>
                    <td>{r.源卷}</td>
                    <td>{r.态}</td>
                    <td>{r.引用数}</td>
                    <td>{r.缓存引用数}</td>
                    <td>{r.删账有无}</td>
                    <td>{r.删账行数}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
