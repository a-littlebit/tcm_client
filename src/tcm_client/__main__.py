"""python -m tcm_client：把命令行参数落成环境变量，再用 uvicorn 起单进程。"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def _bootstrap_tongue(src: str) -> None:
    resolved = str(Path(src).resolve())
    if resolved not in sys.path:
        sys.path.insert(0, resolved)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tcm_client", description="舌象本地客户端")
    parser.add_argument("--remote", help="推理后端地址，如 http://1.2.3.4:8000")
    parser.add_argument("--port", type=int, help="本地端口，默认 8765")
    parser.add_argument("--web-dir", help="前端产物目录")
    parser.add_argument("--no-web", action="store_true", help="只提供 /api")
    parser.add_argument("--reload", action="store_true", help="开发模式自动重载")
    args = parser.parse_args(argv)

    if args.remote:
        os.environ["TCM_CLIENT_REMOTE"] = args.remote
    if args.port:
        os.environ["TCM_CLIENT_PORT"] = str(args.port)
    if args.web_dir:
        os.environ["TCM_CLIENT_WEB_DIR"] = args.web_dir
    if args.no_web:
        os.environ["TCM_CLIENT_DISABLE_WEB"] = "true"

    from .config import ClientSettings

    settings = ClientSettings()
    _bootstrap_tongue(str(settings.tongue_src))

    import uvicorn

    uvicorn.run(
        "tcm_client.app:create_app",
        factory=True,
        host=settings.bind_host,
        port=settings.port,
        reload=args.reload,
        workers=1,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
