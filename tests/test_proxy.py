import httpx

from _support import json_stream, make_client


def test_forwards_method_query_headers_and_status(tmp_path):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = request.content
        return json_stream({"ok": True}, status=201)

    client, _, _ = make_client(tmp_path, handler=handler)
    with client:
        response = client.post(
            "/api/v1/sessions/s1/evidence?from=begin",
            json={"add": ["L1-T001"]},
            headers={"Authorization": "Bearer token-1"},
        )

    assert response.status_code == 201
    assert seen["method"] == "POST"
    assert seen["url"] == "http://upstream.test/api/v1/sessions/s1/evidence?from=begin"
    assert seen["auth"] == "Bearer token-1"
    assert seen["body"] == b'{"add":["L1-T001"]}'


def test_passes_error_body_through(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        return json_stream({"error": {
            "code": "session_busy",
            "message": "本会话还有一轮未结束",
            "detail": {},
        }}, status=409)

    client, _, _ = make_client(tmp_path, handler=handler)
    with client:
        response = client.post("/api/v1/sessions/s1/modality", json={})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "session_busy"


def test_upstream_unreachable_is_502(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    client, _, _ = make_client(tmp_path, handler=handler)
    with client:
        response = client.get("/api/v1/sessions")

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "upstream_unreachable"


def test_body_limit_is_413(tmp_path):
    client, _, _ = make_client(tmp_path, max_body_bytes=8)
    with client:
        response = client.post("/api/v1/sessions", content=b"0123456789")

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"


def test_sse_headers_and_frames_survive(tmp_path):
    async def frames():
        yield b'event: run_started\ndata: {"run_id":"r1"}\n\n'
        yield b'event: done\ndata: {}\n\n'

    def handler(request: httpx.Request) -> httpx.Response:
        # 用异步生成器：AsyncClient 的 aiter_raw 只吃 AsyncByteStream
        return httpx.Response(200, content=frames(),
                              headers={"content-type": "text/event-stream",
                                       "cache-control": "no-cache"})

    client, _, _ = make_client(tmp_path, handler=handler)
    with client:
        response = client.get("/api/v1/sessions/s1/stream?from=begin")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert response.text.count("event:") == 2
    assert '"run_id":"r1"' in response.text


def test_healthz_stays_ok_when_upstream_down(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    client, _, _ = make_client(tmp_path, handler=handler)
    with client:
        response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json()["upstream"]["reachable"] is False
