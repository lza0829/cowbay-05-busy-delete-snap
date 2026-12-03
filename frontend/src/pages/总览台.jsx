import React, { useCallback, useEffect, useState } from "react";
import { get, post } from "../api.js";

export default function 总览台() {
  const [概, set概] = useState(null);
  const [空桩, set空桩] = useState([]);
  const [夹具, set夹具] = useState([]);
  const [错, set错] = useState("");
  const [提示, set提示] = useState("");

  const 刷 = useCallback(async () => {
    set错("");
    const [概, 桩, 夹] = await Promise.all([get("/总览"), get("/空桩"), get("/夹具")]);
    set概(概);
    set空桩(桩);
    set夹具(夹);
  }, []);

  useEffect(() => {
    刷().catch((e) => set错(String(e)));
  }, [刷]);

  const 跑 = async (fn, 提 = "") => {
    try {
      set错("");
      set提示("");
      await fn();
      if (提) set提示(提);
      await 刷();
    } catch (e) {
      set错(String(e));
    }
  };

  const 装夹具 = async (名) => {
    try {
      set错("");
      set提示("");
      const 返 = await post("/载入夹具", { 名 });
      set提示(`已载入夹具 ${返.载入}：快照 ${返.快照数}，克隆 ${返.克隆数}。`);
      await 刷();
    } catch (e) {
      set错(String(e));
    }
  };

  const 演示链 = async () => {
    try {
      set错("");
      set提示("");
      await 跑(async () => {
        const 台 = await post("/演示清台");
        const 快 = await post("/演示快照", { 卷号: "卷甲" });
        const 克 = await post("/自快照克隆", { 快照号: 快.快照号 });
        const 红 = await post("/强删快照", { 快照号: 快.快照号 });
        const 释 = await post("/释克隆", { 克隆号: 克.克隆号 });
        const 绿 = await post("/强删快照", { 快照号: 快.快照号 });
        set提示(
          `链路：${快.快照号} → 克隆 ${克.卷号} → 强删${红.ok ? "绿(异常)" : "红(" + 红.错码 + ")"} → ` +
            `释引用剩 ${释.引用数} → 再删${绿.ok ? "绿(作废)" : "红(异常)"}`
        );
        return 台;
      });
    } catch (e) {
      set错(String(e));
    }
  };

  return (
    <div className="卡">
      <h2>总览台 · 忙点删快照</h2>
      <p>
        清台后打快照，再克隆；强删被引用快照应落删账。演示链：打快照 → 克隆 → 强删红 →
        释克隆 → 再删绿。
      </p>
      <div className="钮行">
        <button className="主" onClick={() => 跑(() => post("/演示清台"))}>
          演示清台
        </button>
        <button onClick={() => 跑(() => post("/演示快照", { 卷号: "卷甲" }))}>演示快照</button>
        <button onClick={演示链}>跑整链</button>
        <button onClick={() => 刷().catch((e) => set错(String(e)))}>刷新</button>
      </div>
      {错 && <p className="错">{错}</p>}
      {提示 && <p className="凭">{提示}</p>}
      {概 && (
        <div className="格">
          {Object.entries(概).map(([k, v]) => (
            <div className="项" key={k}>
              {k}
              <b>{v}</b>
            </div>
          ))}
        </div>
      )}
      <h2 style={{ marginTop: 18 }}>夹具</h2>
      <p>忙点/空闲/半写/对撞/邻快照五袋，载入即复位库。</p>
      <div className="钮行">
        {夹具.map((名) => (
          <button key={名} onClick={() => 装夹具(名)}>
            {名}
          </button>
        ))}
      </div>
      <h2 style={{ marginTop: 18 }}>空桩</h2>
      <p>邻题扩展入口；忙点删快照已实装。</p>
      <div className="表壳">
        <table>
          <thead>
            <tr>
              <th>名</th>
              <th>说明</th>
              <th>态</th>
            </tr>
          </thead>
          <tbody>
            {空桩.map((r) => (
              <tr key={r.名}>
                <td>{r.名}</td>
                <td>{r.说明}</td>
                <td>{r.态}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
