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

    # 数据库连接参数：由 .env 中的 DB_USER / DB_PASSWORD / DB_HOST / DB_PORT / DB_DATABASE / DB_CHARSET 提供
    # 当 服务器 / .env 中未提供时，取默认值
    db_user: str = "root"
    db_password: str = ""
    db_host: str = "localhost"
    db_port: int = 3306
    db_database: str = "hello_note"
    db_charset: str = "utf8mb4"

    # 由上述字段拼装的数据库连接串
    @property
    def database_url(self) -> str:
        return (
            f"mysql+pymysql://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_database}"
            f"?charset={self.db_charset}"
        )

    # JWT 签名密钥：生产必须由 .env 提供强随机值；留空表示未配置。
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440

    # 活跃度业务日所采用的固定 UTC 偏移（小时）。默认 +8 = Asia/Shanghai。
    # 使用固定偏移而非 IANA 时区名，避免跨平台（尤其 Windows 无 tzdata）依赖。
    activity_utc_offset_hours: int = 8

    # 跨域来源：由 .env 中的 CORS_ORIGINS 提供，多个来源用逗号分隔
    cors_origins: str = ""

    # 头像上传：本地存储根目录（相对进程工作目录）与单文件体积上限（2MB）
    upload_dir: str = "uploads"
    avatar_max_bytes: int = 2 * 1024 * 1024

    # 日志输出：控制台 + 按大小轮转文件，服务器运维可通过 LOG_* 调整级别与保留策略。
    log_level: str = "INFO"
    log_dir: str = "logs"
    log_file: str = "hellonote.log"
    log_max_bytes: int = 10 * 1024 * 1024
    log_backup_count: int = 7
    log_to_console: bool = True
    log_to_file: bool = True
    log_access: bool = True

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
