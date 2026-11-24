from _support import make_client


def _web(tmp_path):
    web = tmp_path / "web"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text("<html>spa</html>", encoding="utf-8")
    (web / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    return web


def test_serves_assets_and_falls_back_to_index(tmp_path):
    _web(tmp_path)
    client, _, _ = make_client(tmp_path)
    with client:
        asset = client.get("/assets/app.js")
        page = client.get("/patients/123")

    assert asset.status_code == 200
    assert "console.log" in asset.text
    assert page.status_code == 200
    assert "spa" in page.text


def test_does_not_escape_web_dir(tmp_path):
    _web(tmp_path)
    (tmp_path / "secret.txt").write_text("top-secret", encoding="utf-8")
    client, _, _ = make_client(tmp_path)
    with client:
        response = client.get("/%2e%2e/secret.txt")

    assert "top-secret" not in response.text
