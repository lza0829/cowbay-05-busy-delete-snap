import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

仓库根 = Path(__file__).resolve().parent.parent.parent
夹具目录 = 仓库根 / "fixtures"
os.environ.setdefault("预置目录", str(夹具目录))


@pytest.fixture()
def 库(tmp_path, monkeypatch):
    import app.db as dbmod
    from app import seed

    monkeypatch.setattr(dbmod, "数据目录", Path(tmp_path))
    monkeypatch.setattr(dbmod, "库路径", Path(tmp_path) / "影卷.db")
    monkeypatch.setattr(dbmod, "预置目录", 夹具目录)
    monkeypatch.setenv("数据目录", str(tmp_path))
    monkeypatch.setenv("预置目录", str(夹具目录))
    seed.初始化库()
    return tmp_path


@pytest.fixture()
def client(库):
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app)


@pytest.fixture()
def 夹具(client):
    def 装(名: str):
        返回 = client.post("/载入夹具", json={"名": 名})
        assert 返回.status_code == 200, 返回.text
        return 返回.json()

    return 装
