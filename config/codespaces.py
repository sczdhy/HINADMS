"""GitHub Codespaces 运行环境识别。

Codespaces 会自动注入 CODESPACE_NAME 与
GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN，转发地址形如：
https://<CODESPACE_NAME>-8000.app.github.dev
"""

from __future__ import annotations

import os
from collections.abc import Mapping

DEFAULT_FORWARDING_DOMAIN = "app.github.dev"
FORWARDED_PORT = "8000"


def codespace_host_and_origin(
    environ: Mapping[str, str] | None = None,
) -> tuple[str, str] | None:
    """返回 (转发主机名, HTTPS Origin)；不在 Codespaces 中时返回 None。"""
    env = os.environ if environ is None else environ
    name = (env.get("CODESPACE_NAME") or "").strip()
    if not name:
        return None
    domain = (
        (env.get("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN") or "").strip().lstrip(".")
        or DEFAULT_FORWARDING_DOMAIN
    )
    host = f"{name}-{FORWARDED_PORT}.{domain}"
    return host, f"https://{host}"
