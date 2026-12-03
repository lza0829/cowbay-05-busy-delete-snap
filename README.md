# 影卷（cowbay）

系统与底层 · 虚拟化/容器 · 卷快照 COW 控制台

- 前端 http://127.0.0.1:7600
- 接口 http://127.0.0.1:12600

```bash
docker compose up -d --build
```

## 忙点删快照（05-busy-delete-snap）

有克隆引用时点强删必须红并落完整删账；释放全部克隆、引用归零后才许作废绿。
引用数以克隆册“态=启”过滤行数为唯一事实源，快照簿引用数列只是同源缓存。

- 演示链：打快照 → 克隆 → 强删红 → 释克隆 → 再删绿
- `scripts/克隆强删对撞.py`：对运行中的服务做演示链 + 强删/克隆对撞（默认 `http://127.0.0.1:12600`）
- 夹具：`fixtures/busy_del_hold.json`（忙点）、`busy_del_free.json`（无引用）、
  `busy_del_halfwrite.json`（删账半写）、`busy_del_race.json`（交错终态）、
  `busy_del_neighbor.json`（邻快照删票串）
- 测试：`backend/tests/test_忙点强删红.py`、`test_释引用后再删.py`
- 删账导出：`GET /删账/导出`（按快照号倒序 CSV）
