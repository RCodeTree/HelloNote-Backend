"""应用入口：装配路由、CORS、日志与全局异常处理。

数据库结构变更统一由 sql/ 下的迁移脚本负责，启动时不再做自愈建表/加列；
演示数据也不再随启动播种，开发环境需要时按 README 的示例手动写入。
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.log_config import (
    RequestLoggingMiddleware,
    configure_logging,
    get_logger,
    request_id_var,
)
from app.models import (  # noqa: F401  确保 ORM 映射与关联表注册
    Conversation,
    FriendSetting,
    Friendship,
    Message,
    Notification,
    Note,
    NoteComment,
    NoteLike,
    Tag,
    User,
    UserActivity,
    note_tags,
)

settings = get_settings()
# 模块导入时先配置一次，保证启动期日志也落盘；lifespan 中再配置一次，
# 以覆盖 Uvicorn 自身对 loggers 的初始化（重复配置不会叠加 handler）。
configure_logging(settings)
logger = get_logger(__name__)


def log_config_warning(message: str) -> None:
    """启动期配置告警统一带上业务 type，便于按 event 过滤。"""
    logger.warning(message, extra={"event": "startup_check"})


def _check_production_config() -> None:
    """生产环境关键配置校验：弱密钥 / 占位值仅告警，不阻断启动。"""
    if settings.app_env != "production":
        return
    secret = settings.jwt_secret or ""
    weak = (
        not secret
        or secret.startswith("dev-only")
        or "CHANGE" in secret
        or "<" in secret
    )
    if weak:
        log_config_warning("[startup] 警告：生产环境 JWT_SECRET 未设置为强随机值！请检查 .env")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Uvicorn 会在服务启动阶段重置自己的 loggers，这里再配置一次以覆盖它。
    configure_logging(settings)
    logger.info(
        "startup app=%s env=%s log_level=%s",
        settings.app_name,
        settings.app_env,
        settings.log_level,
        extra={"event": "lifecycle"},
    )
    _check_production_config()
    logger.info("startup complete", extra={"event": "lifecycle"})
    try:
        yield
    finally:
        logger.info("shutdown", extra={"event": "lifecycle"})


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# 后添加的中间件位于最外层：即使 CORS 预检或异常提前返回，也能带上 X-Request-ID。
app.add_middleware(RequestLoggingMiddleware, enabled=settings.log_access)

app.include_router(api_router)

# 静态资源：头像上传目录对外暴露为 /uploads（api_router 前缀为 /api/v1，不会冲突）。
# 先建目录再挂载，避免 StaticFiles 在目录不存在时启动报错。
upload_root = Path(settings.upload_dir)
upload_root.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=upload_root), name="uploads")


@app.exception_handler(AppError)
async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    log = logger.info if exc.status_code < 500 else logger.warning
    log(
        "req=%s status=%s detail=%s method=%s path=%s",
        request_id_var.get(),
        exc.status_code,
        exc.detail,
        request.method,
        request.url.path,
        extra={"event": "business_error"},
    )
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    # 堆栈写入日志文件；响应只给通用文案，避免把内部实现暴露给客户端。
    logger.error(
        "req=%s unhandled exception method=%s path=%s",
        request_id_var.get(),
        request.method,
        request.url.path,
        exc_info=exc,
        extra={"event": "unhandled_exception"},
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "服务器内部错误，请稍后重试"},
    )
