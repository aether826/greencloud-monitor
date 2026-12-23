#!/usr/bin/env python3
"""Monitor GreenCloud VPS stock status and send SMTP email alerts."""

from __future__ import annotations

import datetime as dt
import os
import re
import smtplib
import sys
import time
import urllib.error
import urllib.request
from email.header import Header
from email.mime.text import MIMEText
from email.utils import formataddr

DEFAULT_TARGET_URL = (
    "https://greencloudvps.com/billing/store/ssd-kvm-vps/kvmjp-1-softbank"
)
DEFAULT_ITEM_NAME = "GreenCloud SSDKVM-1 日本东京（软银）"
BJT = dt.timezone(dt.timedelta(hours=8))

REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Stop at 3xx responses because WHMCS redirects in-stock SKUs to cart.php."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_once(url: str, timeout: int = 20) -> tuple[str, str]:
    """Return (status, detail) where status is IN_STOCK, OUT_OF_STOCK, or ERROR."""
    opener = urllib.request.build_opener(NoRedirectHandler)
    req = urllib.request.Request(url, headers=REQUEST_HEADERS)

    try:
        with opener.open(req, timeout=timeout) as resp:
            http_status = resp.status
            html = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        if exc.code in (301, 302, 303, 307, 308):
            location = exc.headers.get("Location", "")
            loc_lower = location.lower()
            if "cart.php" in loc_lower and (
                "confproduct" in loc_lower or "a=add" in loc_lower
            ):
                return "IN_STOCK", f"HTTP {exc.code} 重定向到下单配置页：{location}"
            return "ERROR", f"HTTP {exc.code} 非预期重定向：{location or '(空)'}"
        return "ERROR", f"HTTP {exc.code}: {exc.reason}"
    except Exception as exc:
        return "ERROR", f"{type(exc).__name__}: {exc}"

    html_lower = html.lower()

    if any(
        marker in html_lower
        for marker in (
            "cf-chl",
            "challenge-platform",
            "just a moment",
            "attention required",
            "checking your browser",
            "one moment, please",
            "being verified",
        )
    ):
        return "CHALLENGE", f"HTTP {http_status}，页面触发了反爬/人机验证（长度 {len(html)}）"

    if "out of stock" in html_lower or "currently out of stock" in html_lower:
        return "OUT_OF_STOCK", f"HTTP {http_status}，页面明确显示 Out of Stock"

    if any(
        marker in html_lower
        for marker in ("frmconfigureproduct", "btncompleteproductconfig", "billingcycle")
    ):
        return "IN_STOCK", f"HTTP {http_status}，页面已出现产品配置/计费周期表单"

    title_match = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    title = re.sub(r"\s+", " ", title_match.group(1)).strip() if title_match else "(无标题)"
    text_only = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    text_only = re.sub(r"<[^>]+>", " ", text_only)
    snippet = re.sub(r"\s+", " ", text_only).strip()[:200]
    return (
        "ERROR",
        f"HTTP {http_status}，未匹配到已知缺货或有货特征（长度 {len(html)}，标题: {title}，摘要: {snippet}）",
    )


def check_stock(url: str, retries: int = 1, retry_delay: int = 5) -> tuple[str, str]:
    status, detail = fetch_once(url)
    for attempt in range(retries):
        if status != "ERROR":
            break
        print(f"[WARN] 第 {attempt + 1} 次检测异常 ({detail})，{retry_delay}s 后重试...")
        time.sleep(retry_delay)
        status, detail = fetch_once(url)
    return status, detail


def parse_recipients(raw: str) -> list[str]:
    """Split NOTIFY_TO by commas, semicolons, or whitespace and deduplicate."""
    parts = [p.strip() for p in re.split(r"[,，;；\s]+", raw) if p.strip()]
    return list(dict.fromkeys(parts))


def send_email(subject: str, body: str) -> None:
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASS", "").strip()
    notify_to_raw = os.environ.get("NOTIFY_TO", "").strip()
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com").strip() or "smtp.gmail.com"
    smtp_port = int(os.environ.get("SMTP_PORT", "465").strip() or "465")

    recipients = parse_recipients(notify_to_raw)
    missing = [
        name
        for name, val in (
            ("SMTP_USER", smtp_user),
            ("SMTP_PASS", smtp_pass),
            ("NOTIFY_TO", recipients),
        )
        if not val
    ]
    if missing:
        raise RuntimeError(f"缺少必要的环境变量/Secret: {', '.join(missing)}")

    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = Header(subject, "utf-8")
    msg["From"] = formataddr((str(Header("GreenCloud 补货监控", "utf-8")), smtp_user))
    msg["To"] = ", ".join(recipients)

    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=20) as server:
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, recipients, msg.as_string())
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, recipients, msg.as_string())

    print(f"[MAIL] 已发送邮件至 {len(recipients)} 个邮箱 | 主题: {subject}")


def main() -> int:
    url = os.environ.get("TARGET_URL", DEFAULT_TARGET_URL).strip() or DEFAULT_TARGET_URL
    item_name = os.environ.get("ITEM_NAME", DEFAULT_ITEM_NAME).strip() or DEFAULT_ITEM_NAME
    force_heartbeat = os.environ.get("FORCE_HEARTBEAT", "").strip().lower() == "true"
    auto_heartbeat = os.environ.get("AUTO_HEARTBEAT", "").strip().lower() == "true"
    test_email = os.environ.get("TEST_EMAIL", "").strip().lower() == "true"
    dry_run = os.environ.get("DRY_RUN", "").strip().lower() == "true"

    now_dt = dt.datetime.now(BJT)
    now_bjt = now_dt.strftime("%Y-%m-%d %H:%M:%S GMT+8")
    in_heartbeat_window = auto_heartbeat and now_dt.hour == 9 and now_dt.minute < 15
    status, detail = check_stock(url, retries=1, retry_delay=5)
    print(f"[{now_bjt}] {item_name} -> {status} ({detail})")

    subject: str | None = None
    body: str | None = None

    if test_email:
        subject = f"【测试】{item_name} 监控邮件通道正常"
        body = (
            f"这是一封来自 GitHub Actions 的测试邮件。\n\n"
            f"当前北京时间：{now_bjt}\n"
            f"监控商品：{item_name}\n"
            f"当前检测状态：{status}\n"
            f"状态详情：{detail}\n"
            f"直达链接：{url}\n"
        )
    elif status == "IN_STOCK":
        subject = f"【有货！】{item_name} 已补货"
        body = (
            f"{item_name} 检测到补货！\n\n"
            f"检测时间：{now_bjt}\n"
            f"判断依据：{detail}\n"
            f"直达订购链接：{url}\n"
        )
    elif status == "ERROR":
        subject = f"【监控异常】{item_name} 检测失败"
        body = (
            f"{item_name} 库存检测连续失败（已自动重试 1 次）。\n\n"
            f"检测时间：{now_bjt}\n"
            f"失败原因：{detail}\n"
            f"目标链接：{url}\n"
        )
    elif force_heartbeat or in_heartbeat_window:
        status_label = (
            "缺货（Out of Stock）"
            if status == "OUT_OF_STOCK"
            else "被反爬/人机验证页暂时拦截（本轮未判定库存，将在后续轮次继续监测）"
        )
        subject = f"【日报】{item_name} 监控正常运行中"
        body = (
            f"每日运行状态汇总：监控脚本正常工作中。\n\n"
            f"检测时间：{now_bjt}\n"
            f"当前状态：{status_label}\n"
            f"判断依据：{detail}\n"
            f"目标链接：{url}\n"
        )

    if subject and body:
        if dry_run:
            print(f"[DRY_RUN] 将发送邮件 | 主题: {subject}\n{body}")
        else:
            send_email(subject, body)
    elif status == "CHALLENGE":
        print("[INFO] 本次命中反爬/人机验证页，已静默跳过（不发异常报警邮件刷屏）。")
    else:
        print("[INFO] 当前仍缺货且非日报时间，本次不发送邮件。")

    return 0


if __name__ == "__main__":
    sys.exit(main())
