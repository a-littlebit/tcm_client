import copy

from _support import PAYLOAD, FakeEngine, make_client, tiny_jpeg


def _post(client, name="tongue.jpg", data=None, content_type="image/jpeg"):
    return client.post("/api/v1/tongue/analyze",
                       files={"file": (name, data or tiny_jpeg(), content_type)})


def test_analyze_returns_contract_payload_with_image_block(tmp_path):
    client, _, engine = make_client(tmp_path)
    with client:
        response = _post(client)

    body = response.json()
    assert response.status_code == 200
    assert body["schema_version"] == "tongue_atoms.v1"
    assert body["atoms"][0]["atom_id"] == "L1-T001"
    assert body["quality"]["level"] == "ok"
    assert body["image"]["sha256"]
    assert body["image"]["archived"] is True
    assert engine.seen and engine.seen[0].endswith(".jpg")


def test_analyze_rejects_unsupported_type(tmp_path):
    client, _, _ = make_client(tmp_path)
    with client:
        response = _post(client, name="tongue.heic", content_type="image/heic")

    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_media_type"


def test_analyze_rejects_oversized_file(tmp_path):
    client, _, _ = make_client(tmp_path, max_upload_bytes=16)
    with client:
        response = _post(client)

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "image_too_large"


def test_analyze_rejects_unreadable_image(tmp_path):
    client, _, _ = make_client(tmp_path)
    with client:
        response = _post(client, data=b"not an image")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "image_unreadable"


def test_analyze_reports_unavailable_model(tmp_path):
    engine = FakeEngine(ok=False, reason="models_missing", message="缺少模型文件")
    client, _, _ = make_client(tmp_path, engine=engine)
    with client:
        response = _post(client)

    assert response.status_code == 503
    body = response.json()["error"]
    assert body["code"] == "tongue_unavailable"
    assert body["detail"]["reason"] == "models_missing"


def test_quality_reject_is_still_200(tmp_path):
    payload = copy.deepcopy(PAYLOAD)
    payload["atoms"] = []
    payload["status"] = {"L1-T001": "not_assessed"}
    payload["quality"] = {"level": "reject", "issues": [
        {"severity": "fatal", "message": "未检测到舌体"}
    ]}
    client, _, _ = make_client(tmp_path, engine=FakeEngine(payload=payload))
    with client:
        response = _post(client)

    assert response.status_code == 200
    assert response.json()["quality"]["level"] == "reject"
    assert response.json()["atoms"] == []


def test_inference_error_is_500(tmp_path):
    class Broken(FakeEngine):
        def analyze(self, image_path):
            raise RuntimeError("cuda oom")

    client, _, _ = make_client(tmp_path, engine=Broken())
    with client:
        response = _post(client)

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "inference_failed"
