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
│   ├── main.py                  # 唯一入口：应用装配、CORS、日志与异常处理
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
| `LOG_LEVEL` | 日志级别，生产建议 `INFO`，排障时可临时 `DEBUG` | `INFO` |
| `LOG_DIR` | 日志目录，容器内建议指向挂载卷 | `/HelloNote-Backend/logs` |
| `LOG_FILE` | 日志文件名，相对 `LOG_DIR`，也可写绝对路径 | `hellonote.log` |
| `LOG_MAX_BYTES` | 单文件轮转阈值（字节） | `10485760` |
| `LOG_BACKUP_COUNT` | 保留的历史文件数 | `7` |
| `LOG_TO_CONSOLE` | 同时输出到 stdout，便于 `docker logs` / journald | `true` |
| `LOG_TO_FILE` | 写入滚动文件；目录不可写时自动退回控制台 | `true` |
| `LOG_ACCESS` | 记录每次请求的方法、路径、状态、耗时与来源 IP | `true` |

> 数据库连接串不是环境变量：`database_url` 是由 `DB_*` 字段在 `Settings.database_url` 属性中拼装的，`.env` 中不要再写 `DATABASE_URL`。
> 部署时 `UPLOAD_DIR` 必须与 compose 的卷挂载目标一致，否则上传文件会落在容器可写层，容器重建后丢失。

## 日志输出

- 记录格式：`[日志级别]日期时间 - 业务模块 - 业务type - 错误摘要`，例如 `[INFO]2026-12-13 10:00:00 - app.access - http_access - req=8f3c... method=GET path=/api/v1/health status=200 duration=1.2ms client=127.0.0.1`。
- 文件位置：`LOG_DIR/LOG_FILE`。本地默认 `logs/hellonote.log`；容器内默认 `/HelloNote-Backend/logs/hellonote.log`。卷由 `docker-compose.yaml` 统一管理，例如将 `/HelloNote/data/logs/hellonote-backend` 挂载到 `/HelloNote-Backend/logs` 即可持久保存。
- 轮转：单文件达到 `LOG_MAX_BYTES` 后依次生成 `hellonote.log.1` … `hellonote.log.N`，最多保留 `LOG_BACKUP_COUNT` 个历史文件。
- 请求关联 ID：每个响应头都会返回 `X-Request-ID`，日志摘要含 `req=...`，可用它串联 Access 日志、业务日志与异常堆栈。客户端传入的 `X-Request-ID` 会保留（仅保留字母数字、`.`、`_`、`-`，最长 64 位）。
- 业务 type：`http_access`（请求）、`business_error`（业务异常）、`unhandled_exception`（未捕获异常）、`startup_check`（启动配置告警）、`lifecycle`（启动/关闭）；未显式声明的第三方日志为 `-`。
- 未捕获异常：完整堆栈写入日志文件，客户端只收到通用文案 `{"detail":"服务器内部错误，请稍后重试"}`，避免内部实现泄露。
- Uvicorn 自带的 access 日志已关闭，统一由应用输出一条带 `request_id` 的请求日志，避免重复。
- SQL 语句默认不记录（`sqlalchemy.engine` 固定 `WARNING`），避免日志膨胀与敏感数据落盘。

> 本地若直接复用仓库中的生产 `.env` 调试，可用环境变量临时覆盖容器内路径，例如：
> `LOG_DIR=logs uv run uvicorn app.main:app --reload`。环境变量优先级高于 `.env`。

## 开发期演示数据示例

启动流程不再自动播种 demo 账号或演示笔记。开发环境需要登录体验时，可把下面代码保存为 `scripts/dev_seed.py`，手动执行一次；生产环境会因 `APP_ENV` 校验直接拒绝写入。

```python
# scripts/dev_seed.py —— 仅开发环境手动运行，不进入应用启动流程
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.database import SessionLocal
from app.models import Note, Tag, note_tags
from app.repositories.note_repository import NoteRepository
from app.repositories.user_repository import UserRepository


def seed_demo() -> None:
    settings = get_settings()
    if settings.app_env != "development":
        raise RuntimeError("演示数据只允许写入 development 环境")

    db = SessionLocal()
    try:
        users = UserRepository(db)
        user = users.get_by_username("demo")
        if user is None:
            user = users.create(
                username="demo",
                display_name="演示用户",
                email="demo@hellonote.app",
                password_hash=hash_password("demo1234"),
            )

        # 已有笔记则视为已播种，重复运行不会追加脏数据
        if NoteRepository(db).count_by_user(user.id):
            return

        tag = Tag(user_id=user.id, name="灵感", color="#9A8052")
        db.add(tag)
        db.flush()

        note = Note(
            user_id=user.id,
            title="第一篇笔记",
            content="这是开发演示数据。",
            is_pinned=True,
        )
        db.add(note)
        db.flush()

        db.execute(note_tags.insert().values(note_id=note.id, tag_id=tag.id))
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    seed_demo()
```

运行：

```bash
uv run python scripts/dev_seed.py
```

执行后才可以使用 `demo / demo1234` 登录；`test_main.http` 中的演示账号请求也依赖这一步。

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

建库与迁移脚本在 [`../sql/v1`](../sql/v1) 目录。全新库直接执行 `init.sql`；已有库按版本顺序执行 `v1` 到 `v12` 的升级段。应用启动流程不再执行任何自愈建表 / 加列逻辑，部署前必须确认目标库已跑完对应版本的 SQL 迁移，包括 V12 的 `users.role` 列。

## 测试

- `test_main.http`：在 VS Code 安装 REST Client 插件后可直接发送请求。
- 开发依赖包含 pytest / httpx / ruff，可通过 `uv sync --extra dev` 安装后运行测试与静态检查。

## 部署

生产环境的镜像构建、compose 编排、Nginx 反向代理与运维命令见 [`../HelloNote-Deploy/README.md`](../HelloNote-Deploy/README.md)。
