"""가입일과 결제 주기로 다음 결제일을 계산한다."""
from calendar import monthrange
from datetime import date


def add_months(d: date, n: int) -> date:
    """n개월 뒤 같은 날. 그 달에 그 날짜가 없으면 말일 (1/31 + 1개월 → 2/28)."""
    y, m = divmod(d.month - 1 + n, 12)
    y += d.year
    m += 1
    return date(y, m, min(d.day, monthrange(y, m)[1]))


def next_billing(start: date, cycle: str, today: date | None = None) -> date:
    """가입일에 첫 결제, 이후 매월(또는 매년) 같은 날 결제된다고 보고 오늘 이후 첫 결제일을 구한다.
    - 가입일이 미래면 그날이 첫 결제일
    - 오늘이 결제일이면 오늘 (단, 오늘 가입했다면 다음 주기)
    """
    today = today or date.today()
    if start > today:
        return start
    step = 12 if cycle == "year" else 1
    # 대략 몇 번째 주기인지 바로 계산한 뒤 한두 번만 보정
    k = max(1, ((today.year - start.year) * 12 + today.month - start.month) // step)
    nxt = add_months(start, k * step)
    while nxt < today:
        k += 1
        nxt = add_months(start, k * step)
    return nxt
