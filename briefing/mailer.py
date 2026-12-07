"""4단계: 완성된 브리핑을 이메일로 보냅니다. (Gmail 기준)

필요한 값 (.env 파일 또는 GitHub Secrets 에 저장)
- SMTP_USER     : 보내는 Gmail 주소
- SMTP_PASSWORD : Gmail '앱 비밀번호' 16자리 (일반 로그인 비밀번호 아님!)
- EMAIL_TO      : 받는 주소. 여러 명이면 쉼표로 구분 (a@x.com,b@y.com)
- SMTP_HOST / SMTP_PORT : 생략하면 Gmail(smtp.gmail.com / 465)
"""

from __future__ import annotations

import os
import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


def email_configured() -> bool:
    return all(os.getenv(k) for k in ("SMTP_USER", "SMTP_PASSWORD", "EMAIL_TO"))


def send_email(subject: str, html_body: str, text_body: str) -> None:
    user = os.environ["SMTP_USER"]
    password = os.environ["SMTP_PASSWORD"].replace(" ", "")  # 앱 비밀번호의 띄어쓰기 제거
    recipients = [r.strip() for r in os.environ["EMAIL_TO"].split(",") if r.strip()]
    host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    port = int(os.getenv("SMTP_PORT", "465"))

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = user          # 받는 사람 목록은 숨은참조(BCC)처럼 처리
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=30) as server:
        server.login(user, password)
        server.sendmail(user, recipients, msg.as_string())
