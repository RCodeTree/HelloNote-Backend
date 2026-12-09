"""应用配置（基于 pydantic-settings 从环境变量 / .env 读取）。"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Hello!Note API"
    app_env: str = "development"
    # 开发环境启动时若 users 表为空，自动播种演示账号
    seed_demo_user: bool = True

    # 数据库连接串：真实凭据由 .env 提供，此处仅放占位符，不落任何可用的账号密码。
    database_url: str = (
        f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_DATABASE}?charset={DB_CHARSET}"
    )

    # JWT 签名密钥：生产必须由 .env 提供强随机值；留空表示未配置。
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440

    # 活跃度业务日所采用的固定 UTC 偏移（小时）。默认 +8 = Asia/Shanghai。
    # 使用固定偏移而非 IANA 时区名，避免跨平台（尤其 Windows 无 tzdata）依赖。
    activity_utc_offset_hours: int = 8

    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"

    # 头像上传：本地存储根目录（相对进程工作目录）与单文件体积上限（2MB）
    upload_dir: str = "uploads"
    avatar_max_bytes: int = 2 * 1024 * 1024

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
