"""邮件发送服务。SMTP 未配置时静默跳过（开发模式由调用方返回重置链接）。"""
from __future__ import annotations

import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.core.config import get_settings

settings = get_settings()


def send_email(to: str, subject: str, body: str) -> bool:
    """发送邮件。返回 True 表示发送成功，False 表示 SMTP 未配置或发送失败。"""
    if not settings.smtp_host or not settings.smtp_from:
        return False
    msg = MIMEMultipart("alternative")
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain", "utf-8"))
    try:
        if settings.smtp_use_ssl:
            with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15) as srv:
                if settings.smtp_user:
                    srv.login(settings.smtp_user, settings.smtp_password)
                srv.sendmail(settings.smtp_from, [to], msg.as_string())
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as srv:
                if settings.smtp_user:
                    srv.login(settings.smtp_user, settings.smtp_password)
                srv.starttls()
                srv.sendmail(settings.smtp_from, [to], msg.as_string())
        return True
    except Exception:  # noqa: BLE001
        return False
