"""活跃度业务日工具。

统一以「可配置的固定 UTC 偏移」计算业务日（默认 UTC+8，等价 Asia/Shanghai），
不依赖 zoneinfo/tzdata（Windows 无系统时区库时也能稳定工作），
与 sql/v3 中 `stat_date DATE` 的口径保持一致。
"""
from datetime import date, datetime, timedelta, timezone

from app.core.config import get_settings


def _biz_timezone() -> timezone:
    return timezone(timedelta(hours=get_settings().activity_utc_offset_hours))


def business_today() -> date:
    """当前业务日（DATE，不含时分秒）。"""
    return datetime.now(_biz_timezone()).date()


def business_now() -> datetime:
    """当前业务时间（naive datetime，与 MySQL DATETIME / CURRENT_TIMESTAMP 同口径）。

    MySQL 服务器按本地时区（UTC+8）写入 CURRENT_TIMESTAMP，因此 Python 侧写入
    DATETIME 列时必须去掉 tzinfo，否则会与 created_at / updated_at 相差 8 小时。
    """
    return datetime.now(_biz_timezone()).replace(tzinfo=None)
