from _support import FakeEngine, make_client


def test_capabilities_true_on_client(tmp_path):
    client, _, _ = make_client(tmp_path)
    with client:
        body = client.get("/api/v1/capabilities").json()

    assert body["backend"] == "client"
    tongue = body["tongue"]
    assert tongue["available"] is True
    assert tongue["reason"] is None
    assert tongue["schema_version"] == "tongue_atoms.v1"
    assert tongue["archive"] is True
    assert tongue["models"] == {"axes": "v17_tdx", "shape": "v24_shape_only"}


def test_capabilities_reports_missing_models(tmp_path):
    engine = FakeEngine(ok=False, reason="models_missing", message="缺少模型文件")
    client, _, _ = make_client(tmp_path, engine=engine)
    with client:
        body = client.get("/api/v1/capabilities").json()

    assert body["tongue"]["available"] is False
    assert body["tongue"]["reason"] == "models_missing"
    assert body["tongue"]["models"] is None


def test_capabilities_is_not_proxied(tmp_path):
    def handler(request):
        raise AssertionError("capabilities 不应打到上游")

    client, _, _ = make_client(tmp_path, handler=handler)
    with client:
        assert client.get("/api/v1/capabilities").status_code == 200
