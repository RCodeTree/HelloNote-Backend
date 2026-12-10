# Hello!Note Backend

Hello!Note 的后端服务，基于 FastAPI 构建，采用 `api / core / db / models / repositories / schemas / services` 分层架构，数据持久化到 MySQL 8。

## 技术栈

- Python >= 3.12（生产 Docker 镜像使用 Python 3.12）
- FastAPI + Uvicorn
- SQLAlchemy 2.x + PyMySQL
- Pydantic v2 + pydantic-settings
- python-jose（JWT）、python-multipart、python-dotenv
- [uv](https://docs.astral.sh/uv/) 管理依赖与锁文件

## 目录结构

```text
HelloNote-Backend/
├── app/
│   ├── main.py                  # 唯一入口：应用装配、CORS、异常处理、启动自愈与演示数据
│   ├── api/
│   │   ├── deps.py              # Bearer 鉴权依赖与 last_active_at 节流刷新
│   │   └── v1/                  # v1 路由聚合与 endpoints/
│   ├── core/                    # config / security / exceptions / activity_time
│   ├── db/                      # 数据库引擎、会话与自定义类型
│   ├── models/                  # SQLAlchemy ORM 模型
│   ├── repositories/            # 数据访问层
│   ├── schemas/                 # Pydantic 请求/响应模型
│   └── services/                # 业务逻辑层
├── .env.example                 # 环境变量模板（可提交 Git）
├── pyproject.toml               # 项目元信息与依赖
├── uv.lock                      # 锁定版本，保证可复现安装
├── test_main.http               # VS Code REST Client 接口测试脚本
└── Dockerfile                   # 独立构建后端镜像（部署版位于 Deploy/docker/HelloNote-Backend）
```

## 环境要求

- Python 3.12 或以上
- MySQL 8（库名 `hello_note`，字符集 `utf8mb4`）
- 已安装 uv

## 快速开始

```bash
# 1. 安装依赖
uv sync

# 2. 准备配置（按需修改）
cp .env.example .env

# 3. 启动开发服务器（热重载）
uv run uvicorn app.main:app --reload
```

启动后：

- 服务根地址：<http://127.0.0.1:8000>
- Swagger UI：<http://127.0.0.1:8000/docs>
- ReDoc：<http://127.0.0.1:8000/redoc>
- 健康检查：<http://127.0.0.1:8000/api/v1/health>

生产启动不要使用 `--reload`，示例：

```bash
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2
```

## 配置说明

配置由 `app/core/config.py` 的 `Settings` 读取，`env_file=".env"` 是**相对于进程工作目录**解析的，不是相对于 `config.py`。容器部署时请保证工作目录为 `/HelloNote-Backend`，并由 compose 挂载 `.env` 到该目录。

| 变量 | 说明 | 示例 |
| --- | --- | --- |
| `APP_NAME` | 应用名 | `Hello!Note API` |
| `APP_ENV` | 环境标识，生产设为 `production` | `production` |
| `SEED_DEMO_USER` | 开发环境是否播种演示数据，生产必须为 `false` | `false` |
| `DB_USER` / `DB_PASSWORD` | 数据库账号与密码 | 由 `.env` 提供 |
| `DB_HOST` / `DB_PORT` | 数据库地址与端口 | `HelloNote-Database:3306` |
| `DB_DATABASE` / `DB_CHARSET` | 库名与字符集 | `hello_note` / `utf8mb4` |
| `JWT_SECRET` | JWT 签名密钥，生产必须替换 | `openssl rand -hex 32` 的输出 |
| `JWT_ALGORITHM` | 签名算法 | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token 有效期（分钟） | `1440` |
| `CORS_ORIGINS` | 允许的跨域来源，逗号分隔；同源经 Nginx 代理时可留空 | `http://<服务器IP>` |
| `ACTIVITY_UTC_OFFSET_HOURS` | 活跃度业务日的固定 UTC 偏移 | `8` |
| `UPLOAD_DIR` | 上传文件根目录 | `/HelloNote-Backend/data/uploads` |
| `AVATAR_MAX_BYTES` | 头像大小上限（字节） | `2097152` |

> 数据库连接串不是环境变量：`database_url` 是由 `DB_*` 字段在 `Settings.database_url` 属性中拼装的，`.env` 中不要再写 `DATABASE_URL`。
> 部署时 `UPLOAD_DIR` 必须与 compose 的卷挂载目标一致，否则上传文件会落在容器可写层，容器重建后丢失。

## API 分组

正式接口统一挂在 `/api/v1` 前缀下，路由聚合见 `app/api/v1/router.py`：

| 前缀 | 功能 |
| --- | --- |
| `/health` | 健康检查（无需鉴权） |
| `/auth` | 注册、登录、登出、当前用户 |
| `/notes` / `/tags` | 笔记与标签 |
| `/dashboard` / `/activity` | 面板统计与活跃度 |
| `/comments` | 笔记评论 |
| `/friends` / `/chats` | 笔友关系与私聊 |
| `/notifications` | 通知 |
| `/upload` | 头像上传 |

除 `/health` 与 `/auth/register`、`/auth/login` 外，其余接口需要 Bearer Token。完整清单以自动生成的 Swagger 文档为准。

## 时间口径（重要）

- `created_at` / `updated_at` 等 DATETIME 列由 MySQL `CURRENT_TIMESTAMP` / `func.now()` 写入，按数据库服务器的本地时区（UTC+8）生成。
- 应用层直接写入 DATETIME 列的时间统一使用 `app/core/activity_time.py` 的 `business_now()`，返回去掉 `tzinfo` 的业务本地时间，避免与数据库列相差 8 小时。
- JWT 的 `exp` / `iat` 仍使用带时区的 UTC 时间（`app/core/security.py`），这是标准做法，不要改成业务时区。

## 数据库结构

建库与迁移脚本在 [`../sql/v1`](../sql/v1) 目录。全新库直接执行 `init.sql`；已有库按版本顺序执行 `v1` 到 `v12` 的升级段。应用启动时还有一层防御性自愈（`app/main.py` 中的 `_ensure_*` 函数），覆盖 V3～V11 的多数结构变更，**不覆盖 V12 的 `users.role` 列**，该列仍需通过 SQL 脚本落地。

## 测试

- `test_main.http`：在 VS Code 安装 REST Client 插件后可直接发送请求。
- 开发依赖包含 pytest / httpx / ruff，可通过 `uv sync --extra dev` 安装后运行测试与静态检查。

## 部署

生产环境的镜像构建、compose 编排、Nginx 反向代理与运维命令见 [`../HelloNote-Deploy/README.md`](../HelloNote-Deploy/README.md)。
