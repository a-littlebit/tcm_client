# tcm-client

舌象本地客户端：云服务器算力不足，舌象推理放在医生工位，因此做成**独立进程**。

- 本地跑 `tcm_tongue`（torch + 两份权重），输出 `tongue_atoms.v1` 契约 payload；
- 其余 `/api/v1/**` **原样流式反代**到推理后端（`tcm_backend/inference`）；
- 托管前端构建产物，和推理后端同源，前端不需要改任何地址。

```
浏览器（同一份 dist）
   │  /api/v1/**  /healthz
   ▼
tcm-client 127.0.0.1:8765 (py310)
   ├─ GET  /healthz                 本地答（含上游可达性）
   ├─ GET  /api/v1/capabilities     本地答 available=true/false 现算
   ├─ POST /api/v1/tongue/analyze   本地跑模型
   └─ *    /api/v1/**               流式反代 → 推理后端
```

## 快速开始

推理后端 `requires-python >=3.12`，舌象依赖 torch 装在本机 py310，两者不能同进程，所以客户端自起 uvicorn（`--workers 1`）。

依赖：Python 3.10（本机默认 `python`）、`fastapi`、`uvicorn`、`httpx`、`python-multipart`、`pydantic-settings`、`Pillow`；`tcm_tongue`（`../tongue/src`，不安装成包，靠 `PYTHONPATH`）；权重 `../tongue/models/{v17_tdx,v24_shape_only}/model.pt` + `dual_caps.json`，可用 `TCM_TONGUE_DIR` 指向别处。

以下命令均在 `tcm_backend/client` 仓库根目录执行：

```powershell
# 指向推理后端，托管 dist（自动探测 ../tcm_frontend/dist）
.\start_client.ps1 -Remote http://172.197.200.153:8000

.\start_client.ps1 -NoWeb    # 只提供 /api
.\start_client.ps1 -Reload   # 开发模式（自动重载）
```

`start_client.ps1` 会在启动前 `import` 一遍依赖，缺了直接报错。

手工启动：

```bash
PYTHONPATH="src;../tongue/src" \
TCM_TONGUE_DIR="../tongue/models" \
TCM_CLIENT_WEB_DIR="../../tcm_frontend/dist" \
TCM_CLIENT_REMOTE="http://127.0.0.1:8000" \
python -m tcm_client --port 8765
```

开发期前端（vite 5173）把 `/api`、`/healthz` 代理到 **8765**，不是 8000——否则永远走不到本地舌象接口。

## 接口

| 接口 | 说明 |
|---|---|
| `GET /healthz` | 本地状态 + 上游可达性 + 舌象可用性 |
| `GET /api/v1/capabilities` | `available` 由 `tcm_tongue.available()` 现算；不可用时给 `reason`（`models_missing` / `deps_missing`） |
| `POST /api/v1/tongue/analyze` | multipart `file`，返回契约 payload 本体，额外带 `image` 指纹块 |
| `* /api/v1/**` | 其余全部透传，方法/查询/头/请求体/状态码/SSE 原样 |

错误码：415 格式不支持、413 超 15MB、422 打不开或短边 <320、503 模型缺失、500 推理异常。质量门控 `reject` **不是错误**：返回 200 + 空 atoms + 全 `not_assessed`，由前端引导重拍。

## 图片留档

归一化顺序固定：EXIF 方向纠正 → RGB → 长边压到 2048 → JPEG q90 → sha256 → `var/tongue/<sha256>.jpg`。转码顺带丢掉 EXIF（GPS、设备信息）。同一张图二次识别命中同文件，不重写。

payload 里的 `image` 块（`sha256`/宽高/`captured_at`）随识别结果一起被推理后端存档，可追溯到是哪张图；图片本身不上传。

## 配置

| 键 | 环境变量 | 默认 |
|---|---|---|
| `remote_base` | `TCM_CLIENT_REMOTE` | `http://127.0.0.1:8000` |
| `port` | `TCM_CLIENT_PORT` | `8765` |
| `bind_host` | `TCM_CLIENT_BIND` | `127.0.0.1` |
| `web_dir` | `TCM_CLIENT_WEB_DIR` | `./web` |
| `disable_web` | `TCM_CLIENT_DISABLE_WEB` | `false` |
| `data_dir` | `TCM_CLIENT_DATA_DIR` | `./var` |
| `tongue_dir` | `TCM_TONGUE_DIR` | `../tongue/models` |
| `tongue_src` | `TCM_CLIENT_TONGUE_SRC` | `../tongue/src` |
| `max_upload_bytes` | `TCM_CLIENT_MAX_UPLOAD` | 15MB |
| `max_body_bytes` | `TCM_CLIENT_MAX_BODY` | 8MB |
| `connect_timeout` | `TCM_CLIENT_CONNECT_TIMEOUT` | 5s |
| `warmup` | `TCM_CLIENT_WARMUP` | `true` |

优先级：命令行 > 环境变量 > `.env`。

只绑 `127.0.0.1`；舌象接口不校验身份（同机单用户），不写业务数据、不存 token；日志只记 sha256 前 8 位。写会话仍走前端 token → 反代 → 远端校验。

## 目录结构

```
.
├── src/tcm_client/   app / config / proxy / tongue / archive / errors
├── tests/            healthz / capabilities / tongue_api / proxy / static / archive
├── start_client.ps1  Windows 启动脚本（探测依赖与前端 dist）
├── pyproject.toml
└── docs/INDEX.md     文档索引
```

## 测试

```bash
python -m pytest
```

测试注入假引擎 + `httpx.MockTransport`，**不加载 torch、不起第二个进程**。真机链路：

```bash
python -m pytest && python -c "from tcm_client.tongue import LocalTongueEngine; print(LocalTongueEngine().available())"
```

交付打包尚未做：dist + `tcm_client` + `tcm_tongue` + 权重 + py310 运行时；torch CUDA 版 2GB+，换 CPU-only wheel 可压到 ~200MB，单张 30ms → 约 200–400ms，需实测后决定。

## 文档导航与资产获取

- 文档清单：[docs/INDEX.md](docs/INDEX.md)
- 资产：本项目无网盘资产。
