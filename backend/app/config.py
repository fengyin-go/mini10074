"""运行配置：端口、跨域、运行环境。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    app_name: str = "港口泊位作业协同台"
    env: str = "local"
    port: int = 8110
    allowed_origins: list[str] = field(
        default_factory=lambda: [
            "http://127.0.0.1:5283",
            "http://localhost:5283",
        ]
    )
    page_size_default: int = 20
    page_size_max: int = 200


settings = Settings()
