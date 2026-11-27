from fastapi.testclient import TestClient


def test_api_flow(sample_case, tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    import importlib
    import app.main as m
    importlib.reload(m)
    c = TestClient(m.app)

    health = c.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    cid = c.post("/api/cases").json()["id"]
    assert c.post(f"/api/cases/{cid}/run").status_code == 400            # nothing uploaded yet
    files = [("files", (p.name, p.read_bytes())) for p in sample_case.iterdir() if p.is_file()]
    assert c.post(f"/api/cases/{cid}/files", files=files).json()["saved"]
    run = c.post(f"/api/cases/{cid}/run").json()
    assert run["events"] > 50 and run["leads"] >= 1

    # Verify results persist on disk after in-memory cache is cleared
    m.RESULTS.clear()
    tl = c.get(f"/api/cases/{cid}/timeline", params={"deleted_only": True}).json()
    assert tl["count"] == 6
    assert c.get(f"/api/cases/{cid}/leads").json()
    assert c.get(f"/api/cases/{cid}/graph").json()["nodes"]
    assert "Forensic Intelligence Report" in c.get(f"/api/cases/{cid}/report").text
    assert c.get(f"/api/cases/{cid}/timesketch.csv").text.startswith("message,")
    assert c.get("/api/cases/../x/leads").status_code in (404, 400, 409)


def test_sample_case_endpoint(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    import importlib
    import app.main as m
    importlib.reload(m)
    c = TestClient(m.app)
    res = c.post("/api/cases/sample")
    assert res.status_code == 200
    body = res.json()
    assert body["id"].startswith("DEMO-")
    assert body["events"] > 50 and body["leads"] >= 1


def test_rejects_bad_case_id(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    import importlib
    import app.main as m
    importlib.reload(m)
    assert TestClient(m.app).post("/api/cases/bad%20id!/files", files=[("files", ("a", b"x"))]).status_code in (400, 404)
