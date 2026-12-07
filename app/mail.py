"""메일 발송. 개발 중에는 콘솔(로그)에 찍고, 실제 메일은 SMTP 로 보낸다.

MAIL_BACKEND=console (기본) | smtp
SMTP_HOST, SMTP_PORT(587=STARTTLS, 465=SSL), SMTP_USER, SMTP_PASSWORD, MAIL_FROM
"""
import logging
import os
import smtplib
import socket
import ssl
from dataclasses import dataclass, field
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import parseaddr
from pathlib import Path
from typing import Protocol

log = logging.getLogger("mail")

# SMTP_HOST 를 비워 두면 보내는 주소의 도메인으로 추측
FROM_NAME = "구독 매니저"          # 받은편지함에 주소 대신 보이는 이름
LOGO = Path(__file__).parent / "static" / "logo.png"

KNOWN_HOSTS = {"gmail.com": ("smtp.gmail.com", 587), "naver.com": ("smtp.naver.com", 587),
               "daum.net": ("smtp.daum.net", 465), "kakao.com": ("smtp.kakao.com", 465)}


class EmailSender(Protocol):
    backend: str          # "console" | "smtp"

    def send(self, to: str, subject: str, text: str, html: str | None = None) -> None:
        """실패하면 예외를 던진다 (호출한 쪽에서 '보냄' 표시를 하지 않도록)."""
        ...

    def describe(self) -> str:
        """화면·로그에 보여 줄 현재 설정 (비밀번호 제외)."""
        ...


@dataclass
class ConsoleSender:
    """실제로 보내지 않고 서버 로그에 출력. 보낸 메일은 outbox 에도 쌓인다(테스트·시연용)."""
    backend: str = "console"
    problem: str | None = None     # smtp 로 설정했지만 값이 빠져서 콘솔로 대신 동작하는 이유
    reason: str = ""               # 같은 이유의 ASCII 코드 (cmd findstr 로 찾기 쉽게)
    outbox: list[dict] = field(default_factory=list)

    def send(self, to: str, subject: str, text: str, html: str | None = None) -> None:
        self.outbox.append({"to": to, "subject": subject, "text": text, "html": html})
        log.warning("[메일(콘솔 모드) - 실제로 발송되지 않음] to=%s subject=%s\n%s", to, subject, text)

    def describe(self) -> str:
        return "콘솔 모드" + (f" ({self.problem})" if self.problem else "")


def from_header(mail_from: str) -> Address:
    """'a@gmail.com' → '구독 매니저 <a@gmail.com>'. MAIL_FROM 에 이름이 있으면 그 이름을 쓴다."""
    name, addr = parseaddr(mail_from)
    addr = addr or "no-reply@localhost"
    local, _, domain = addr.partition("@")
    return Address(display_name=name or FROM_NAME, username=local, domain=domain or "localhost")


def build_email(mail_from: str, to: str, subject: str, text: str, html: str | None = None) -> EmailMessage:
    """텍스트(대체용) + HTML(multipart/alternative). HTML 이 cid:logo 를 쓰면 로고를 본문에 첨부."""
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = from_header(mail_from), to, subject
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
        if "cid:logo" in html and LOGO.exists():
            msg.get_payload()[1].add_related(LOGO.read_bytes(), "image", "png", cid="<logo>",
                                             filename="logo.png")
    return msg


@dataclass
class SmtpSender:
    host: str
    port: int
    user: str | None
    password: str | None = field(repr=False)     # repr/로그에 비밀번호가 찍히지 않게
    mail_from: str = ""
    backend: str = "smtp"
    timeout: int = 15

    def send(self, to: str, subject: str, text: str, html: str | None = None) -> None:
        msg = build_email(self.mail_from or self.user or "", to, subject, text, html)
        ctx = ssl.create_default_context()
        if self.port == 465:
            with smtplib.SMTP_SSL(self.host, self.port, context=ctx, timeout=self.timeout) as smtp:
                self._login_and_send(smtp, msg)
        else:
            with smtplib.SMTP(self.host, self.port, timeout=self.timeout) as smtp:
                smtp.starttls(context=ctx)
                self._login_and_send(smtp, msg)

    def _login_and_send(self, smtp: smtplib.SMTP, msg: EmailMessage) -> None:
        if self.user:
            smtp.login(self.user, self.password or "")
        smtp.send_message(msg)

    def describe(self) -> str:
        return f"SMTP 모드 · {self.host}:{self.port} · {self.user or '로그인 없음'}"

    @property
    def provider(self) -> str:
        h = self.host.lower()
        for key, label in (("gmail", "Gmail"), ("naver", "네이버"), ("daum", "다음"), ("kakao", "카카오")):
            if key in h:
                return label
        return self.host


def build_sender() -> EmailSender:
    backend = os.getenv("MAIL_BACKEND", "console").strip().lower()
    if backend != "smtp":
        return ConsoleSender()
    user = (os.getenv("SMTP_USER") or "").strip() or None
    password = (os.getenv("SMTP_PASSWORD") or "").replace(" ", "")   # 앱 비밀번호의 띄어쓰기 제거
    host = (os.getenv("SMTP_HOST") or "").strip()
    port = (os.getenv("SMTP_PORT") or "").strip()
    if not host and user and "@" in user:
        host, default_port = KNOWN_HOSTS.get(user.rsplit("@", 1)[1].lower(), ("", 587))
        port = port or str(default_port)
    if not host:
        return ConsoleSender(problem="MAIL_BACKEND=smtp 인데 SMTP_HOST가 비어 있어요", reason="SMTP_HOST_EMPTY")
    if user and not password:
        return ConsoleSender(problem="SMTP_PASSWORD가 비어 있어요", reason="SMTP_PASSWORD_EMPTY")
    return SmtpSender(host=host, port=int(port or 587), user=user, password=password,
                      mail_from=(os.getenv("MAIL_FROM") or "").strip() or user or "no-reply@localhost")


def explain_error(e: Exception, sender: EmailSender) -> str:
    """SMTP 오류를 사용자에게 보여 줄 한국어 문장으로 (비밀번호는 절대 넣지 않음)."""
    where = sender.describe()
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return ("메일 계정 로그인 실패: SMTP_USER와 앱 비밀번호(Gmail은 16자리)를 확인해 주세요. "
                "Gmail은 2단계 인증을 켠 뒤 만든 앱 비밀번호만 쓸 수 있어요.")
    if isinstance(e, (socket.gaierror, smtplib.SMTPConnectError, ConnectionRefusedError)):
        return f"메일 서버에 연결하지 못했어요. SMTP_HOST/SMTP_PORT를 확인해 주세요. ({where})"
    if isinstance(e, (TimeoutError, socket.timeout)):
        return f"메일 서버 응답이 없어요(시간 초과). 네트워크나 포트를 확인해 주세요. ({where})"
    if isinstance(e, smtplib.SMTPSenderRefused):
        return "보내는 주소(MAIL_FROM)를 메일 서버가 거부했어요. SMTP_USER와 같은 주소로 맞춰 주세요."
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return "받는 주소를 메일 서버가 거부했어요. 계정 이메일 주소를 확인해 주세요."
    if isinstance(e, ssl.SSLError):
        return f"보안 연결(SSL/TLS)에 실패했어요. 포트는 587(STARTTLS) 또는 465(SSL)를 써 주세요. ({where})"
    return f"메일을 보내지 못했어요: {type(e).__name__}. ({where})"


_sender: EmailSender | None = None


def get_mail_sender() -> EmailSender:
    """FastAPI 의존성 겸 스케줄러용. 테스트에서는 dependency_overrides / set_mail_sender 로 교체."""
    global _sender
    if _sender is None:
        _sender = build_sender()
    return _sender


def set_mail_sender(sender: EmailSender | None) -> None:
    global _sender
    _sender = sender


def env_summary() -> str:
    """각 메일 환경변수가 컨테이너에 들어왔는지만 ASCII 로 (값·비밀번호는 절대 출력 안 함)."""
    def state(k: str) -> str:
        return "set" if (os.getenv(k) or "").strip() else "empty"
    return " ".join(f"{k}={state(k)}" for k in ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "MAIL_FROM"))


def log_mail_config() -> None:
    """서버 시작 시 어떤 모드로 메일을 보내는지 로그에 남긴다 (비밀번호 제외).

    cmd 에서도 찾을 수 있게 ASCII 표식으로 시작: docker compose logs web | findstr MAIL_BACKEND
    """
    sender = get_mail_sender()
    if sender.backend == "console":
        reason = getattr(sender, "reason", "") or "MAIL_BACKEND_NOT_SMTP"
        log.warning("MAIL_BACKEND=console reason=%s [%s] | 메일: %s - 실제 메일은 발송되지 않아요. "
                    ".env에 MAIL_BACKEND=smtp 설정이 필요해요.", reason, env_summary(), sender.describe())
    else:
        log.warning("MAIL_BACKEND=smtp host=%s:%s user=%s [%s] | 메일: %s", sender.host, sender.port,
                    sender.user or "-", env_summary(), sender.describe())
