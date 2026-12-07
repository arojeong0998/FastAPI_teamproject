"""자주 쓰는 구독 서비스 목록.

금액은 2026년 기준 대표 요금제의 '참고 가격'이다. 요금제·환율에 따라 다를 수 있어서
폼에 자동으로 채워 주기만 하고, 사용자가 언제든 고칠 수 있다.
"""
from pathlib import Path
from typing import TypedDict


class Preset(TypedDict):
    category: str
    amount: int
    cycle: str
    plan: str          # 어떤 요금제 기준 가격인지
    cancel_url: str | None


PRESETS: dict[str, Preset] = {
    "넷플릭스": {"category": "영상", "amount": 13500, "cycle": "month", "plan": "스탠다드",
              "cancel_url": "https://www.netflix.com/cancelplan"},
    "유튜브 프리미엄": {"category": "영상", "amount": 14900, "cycle": "month", "plan": "개인",
                "cancel_url": "https://www.youtube.com/paid_memberships"},
    "디즈니+": {"category": "영상", "amount": 9900, "cycle": "month", "plan": "스탠다드",
              "cancel_url": "https://www.disneyplus.com/account"},
    "티빙": {"category": "영상", "amount": 9500, "cycle": "month", "plan": "베이직",
           "cancel_url": "https://www.tving.com"},
    "ChatGPT": {"category": "AI", "amount": 29000, "cycle": "month", "plan": "Plus, 약 $20",
                "cancel_url": "https://chatgpt.com"},
    "Claude": {"category": "AI", "amount": 29000, "cycle": "month", "plan": "Pro, 약 $20",
               "cancel_url": "https://claude.ai/settings/billing"},
    "쿠팡 와우": {"category": "쇼핑·배달", "amount": 7890, "cycle": "month", "plan": "와우 멤버십",
              "cancel_url": "https://www.coupang.com"},
    "배민클럽": {"category": "쇼핑·배달", "amount": 3990, "cycle": "month", "plan": "배민클럽",
             "cancel_url": None},
    "멜론": {"category": "음악", "amount": 10900, "cycle": "month", "plan": "스트리밍 클럽",
           "cancel_url": "https://www.melon.com"},
    "스포티파이": {"category": "음악", "amount": 10900, "cycle": "month", "plan": "개인",
              "cancel_url": "https://www.spotify.com/account/subscription"},
}


def grouped() -> dict[str, list[str]]:
    """카테고리별로 묶은 서비스 이름 (폼의 <optgroup>용)."""
    groups: dict[str, list[str]] = {}
    for name, p in PRESETS.items():
        groups.setdefault(p["category"], []).append(name)
    return groups


# 첫 화면 하단 로고 띠용: 서비스 이름 → (파일 이름 slug, 로고가 없을 때 동그라미 색)
# 공식 로고는 상표라 직접 내려받지 않는다. app/static/logos/<slug>.png(.svg) 를 넣으면 그 이미지를 쓰고,
# 없으면 색 동그라미 + 첫 글자로 보여 준다.
LOGOS: dict[str, tuple[str, str]] = {
    "넷플릭스": ("netflix", "#E50914"),
    "유튜브 프리미엄": ("youtube-premium", "#FF0000"),
    "디즈니+": ("disney-plus", "#113CCF"),
    "티빙": ("tving", "#FF153C"),
    "ChatGPT": ("chatgpt", "#10A37F"),
    "Claude": ("claude", "#D97757"),
    "쿠팡 와우": ("coupang-wow", "#346AFF"),
    "배민클럽": ("baemin-club", "#2AC1BC"),
    "멜론": ("melon", "#00CD3C"),
    "스포티파이": ("spotify", "#1DB954"),
}
LOGO_DIR = Path("app/static/logos")


def logo_items(logo_dir: Path = LOGO_DIR) -> list[dict]:
    """PRESETS 순서대로 로고 띠에 넣을 항목. 이미지 파일이 있으면 src, 없으면 None."""
    items = []
    for name, p in PRESETS.items():
        slug, color = LOGOS.get(name, (name, "#111111"))
        src = next((f"/static/logos/{slug}.{ext}" for ext in ("svg", "png")
                    if (logo_dir / f"{slug}.{ext}").exists()), None)
        items.append({"name": name, "category": p["category"], "slug": slug,
                      "color": color, "initial": name[0].upper(), "src": src})
    return items
