"""GitHub Codespaces 运行环境识别。

Codespaces 会自动注入 CODESPACE_NAME、CODESPACES 与
GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN，转发地址形如：
https://<CODESPACE_NAME>-8000.app.github.dev
"""

from __future__ import annotations

import os
from collections.abc import Mapping

DEFAULT_FORWARDING_DOMAIN = "app.github.dev"
FORWARDED_PORT = "8000"

# Codespaces 的端口转发层可能把 POST 请求的 Origin 重写为 localhost 地址；
# 这些 Origin 仅在检测到 Codespaces 环境时加入信任列表。
CODESPACE_LOCAL_ORIGINS = (
    "https://localhost:8000",
    "http://localhost:8000",
    "https://127.0.0.1:8000",
    "http://127.0.0.1:8000",
)


def _is_truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def _forwarding_domain(env: Mapping[str, str]) -> str:
    return (
        (env.get("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN") or "").strip().lstrip(".")
        or DEFAULT_FORWARDING_DOMAIN
    )


def codespace_host_and_origin(
    environ: Mapping[str, str] | None = None,
) -> tuple[str, str] | None:
    """返回 (转发主机名, HTTPS Origin)；不在 Codespaces 中时返回 None。"""
    env = os.environ if environ is None else environ
    name = (env.get("CODESPACE_NAME") or "").strip()
    if not name:
        return None
    domain = _forwarding_domain(env)
    host = f"{name}-{FORWARDED_PORT}.{domain}"
    return host, f"https://{host}"


def codespaces_trusted_values(
    environ: Mapping[str, str] | None = None,
) -> tuple[list[str], list[str]]:
    """返回 Codespaces 下应信任的 (ALLOWED_HOSTS 条目, CSRF_TRUSTED_ORIGINS 条目)。

    除具体转发域名外，还包含 .app.github.dev / https://*.app.github.dev 通配，
    以兼容端口预览、域名变化等情况。
    """
    env = os.environ if environ is None else environ
    name = (env.get("CODESPACE_NAME") or "").strip()
    if not name and not _is_truthy(env.get("CODESPACES")):
        return [], []

    domain = _forwarding_domain(env)
    hosts = [f".{domain}"]
    origins = [f"https://*.{domain}", *CODESPACE_LOCAL_ORIGINS]
    if name:
        host = f"{name}-{FORWARDED_PORT}.{domain}"
        hosts.insert(0, host)
        origins.insert(0, f"https://{host}")
    return hosts, origins
