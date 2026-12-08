"""메일 본문 만들기: 텍스트(대체용) + HTML(Gmail·네이버에서 깨지지 않게 표 + 인라인 CSS).

사용자가 입력한 값(서비스 이름 등)은 Jinja2 autoescape 로 항상 이스케이프된다.
"""
import os
from datetime import date
from pathlib import Path
from urllib.parse import quote

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .models import Subscription, User
from .presets import PRESETS

TEMPLATES = Path(__file__).parent / "templates" / "email"
LOGO_PATH = Path(__file__).parent / "static" / "logo.png"
LOGO_CID = "logo"           # HTML 에서는 <img src="cid:logo">

env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html"]))


def app_url() -> str:
    return os.getenv("APP_URL", "http://localhost:8000").rstrip("/")


def search_url(name: str) -> str:
    return "https://www.google.com/search?q=" + quote(f"{name} 구독 해지 방법")


# 영문 이름 끝 글자 → 받침 있게 읽히는지 (Netflix→넷플릭스(X), Gmail→지메일(O), Melon→멜론(O))
_LATIN_FINAL = set("lmn")
_DIGIT_FINAL = {"0": True, "1": True, "2": False, "3": True, "4": False, "5": False,
                "6": True, "7": True, "8": True, "9": False}


def has_batchim(word: str) -> bool:
    """마지막 글자에 받침이 있는지. 한글은 정확히, 영문·숫자는 읽는 소리로 대략 판단."""
    w = word.strip().rstrip(").]!?.+ ")
    if not w:
        return False
    c = w[-1]
    if "가" <= c <= "힣":
        return (ord(c) - 0xAC00) % 28 != 0
    if c.isdigit():
        return _DIGIT_FINAL[c]
    low = w.lower()
    return low.endswith("ng") or low[-1] in _LATIN_FINAL


def obj(word: str) -> str:
    """목적격 조사: 넷플릭스를, 멜론을, Netflix를, Melon을."""
    return word + ("을" if has_batchim(word) else "를")


def dday(target: date, today: date) -> str:
    d = (target - today).days
    return "D-Day" if d == 0 else (f"D-{d}" if d > 0 else f"D+{-d}")


def reminder_email(sub: Subscription, user: User, today: date | None = None) -> tuple[str, str, str]:
    """해지 알림 메일 → (제목, 텍스트, HTML). 테스트 메일도 같은 양식을 쓴다."""
    today = today or date.today()
    subject = f"[구독 매니저] {obj(sub.name)} 해지하세요."
    headline = f"{sub.name} 해지 기간이 도래해요."
    c = sub.cancel_on
    date_str, badge = f"{c.year}년 {c.month}월 {c.day}일", dday(c, today)
    when = f"해지 설정일: {date_str}, {badge}"
    url, btn = ((sub.cancel_url, "해지하러 가기") if sub.cancel_url
                else (search_url(sub.name), "해지 방법 찾아보기"))
    footer = [f"구독 매니저에서 {sub.name}의 해지일이 도래하여 보낸 메일입니다.",
              "알림을 그만 받으려면 대시보드에서 해지 예정일을 지워 주세요."]
    text = "\n".join([headline, when, "", f"{btn}: {url}", "", *footer])
    html = env.get_template("reminder.html").render(
        title=subject, headline=headline, date_str=date_str, badge=badge, url=url, btn=btn,
        footer=footer, logo=f"cid:{LOGO_CID}")
    return subject, text, html


SAMPLE = {"name": "Netflix", "amount": PRESETS["넷플릭스"]["amount"], "cycle": "month",
          "cancel_url": PRESETS["넷플릭스"]["cancel_url"]}


def test_email(user: User, today: date | None = None) -> tuple[str, str, str]:
    """대시보드 '테스트 메일' 버튼: 실제 해지 알림과 같은 양식에 예시 구독(Netflix)을 넣어 보낸다."""
    today = today or date.today()
    sample = Subscription(**SAMPLE, shared_count=1, started_at=today, cancel_on=today)
    return reminder_email(sample, user, today)
