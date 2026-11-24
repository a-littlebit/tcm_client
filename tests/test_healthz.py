from _support import make_client


def test_healthz_reports_client_and_tongue(tmp_path):
    client, _, _ = make_client(tmp_path)
    with client:
        body = client.get("/healthz").json()

    assert body["status"] == "ok"
    assert body["backend"] == "client"
    assert body["tongue"]["available"] is True
    assert body["upstream"] == {"url": "http://upstream.test", "reachable": True}
