"""보유 종목 논거 · 팔 조건 (2026-12-08) — 내가 정한 '무엇이 틀리면 판다' 를 매번 대조합니다.

사용자 12/08 "주식하는데 있어서 어떤걸 추가해야 더 도움이 될까" → 제안 1순위 → "제안대로 진행해줘".

**개념 — 투자 논거(thesis)와 무효화 조건.** 살 때 '왜 샀나' 와 '무엇이 틀리면 판다' 를 숫자로
적어 두면, 주가가 흔들릴 때 감정이 아니라 미리 정한 기준으로 판단할 수 있습니다. 모의 매수
실험(paper.py)이 이미 이 구조(근거가 깨지면 판다)인데, 그동안 실제 보유 종목에는 모두에게 같은
규칙(integrate.assess — 선행 EPS −5% · 실적 추세)만 걸려 있었습니다.

**어디에 적나 — 저장소가 아니라 Secrets** (보유 수량 PORTFOLIO 와 같은 곳, 공개 저장소 · data
브랜치 · 수집 로그에는 남지 않습니다). TOML 표로, **Secrets 맨 아래에** — TOML 에서는 [표] 머리
아래 줄이 모두 그 표에 들어가므로, 위에 두면 그 뒤의 PORTFOLIO · API 키 줄이 THESIS 안으로
빨려 들어가 앱에서 빠집니다(12/08 검수에서 찾음 — parse 가 그런 칸을 보면 알림):

    [THESIS."MU"]
    why = "HBM 점유율 확대 · 2027 물량 선판매"
    sell = ["선행EPS90 <= -5", "재고 점등", "D램 국면 >= 3"]
    review = "2027-03-08"

    [THESIS."005930"]
    why = "…"
    sell = ["실적 추세 악화", "직접: 파운드리 적자 확대"]

  - why: 산 이유 한 줄 · sell: 팔 조건 목록 · review: 다시 볼 날(YYYY-MM-DD, 없어도 됨)
  - 종목 이름은 따옴표 안에(미국 BRK.B 처럼 점이 있어도 됨). 한국은 6자리 코드
  - 관심 종목(보유 아님)에도 적을 수 있습니다

**팔 조건 메뉴 — 대시보드가 이미 계산하는 값만** (CONDITIONS). 메뉴 이름이 아닌 글은
'직접 확인' 으로 두고(다음 재검토 때 사람이 봄), 비교 기호(<= 등)가 있는데 이름을 모르면
'읽지 못함' 으로 화면에 그 줄을 알려 줍니다 — 이름이 메뉴와 비슷하면 경고도 붙입니다.

**판정은 매도 지시가 아닙니다.** 사용자가 적은 조건이 지금 데이터로 켜졌는지만 보여 줍니다.

순수 파이썬 — 스트림릿 · 네트워크 없음. 사실(facts)은 화면(app._thesis_facts)이 모아 넘깁니다.
"""
from __future__ import annotations

import datetime as dt
import re
from collections.abc import Mapping
from dataclasses import dataclass, field

#: 조건 종류 → (화면 이름, 숫자 비교인가, 단위, 예시, 데이터 출처)
CONDITIONS: dict[str, tuple[str, bool, str, str, str]] = {
    "eps90": ("선행 EPS 90일 변화", True, "%", "선행EPS90 <= -5",
              "야후 애널리스트 평균 · 수집기"),
    "quality": ("품질 미달", False, "", "품질 미달", "버핏식 9개 기준 — SEC · DART · 수집기"),
    "price": ("가격 부담 높음", False, "", "가격 부담 높음", "역DCF — 수집기"),
    "trend": ("실적 추세 악화", False, "", "실적 추세 악화",
              "매출 · 영업이익 3년 연속 감소 — 수집기"),
    "phase": ("사이클 국면", True, "", "D램 국면 >= 3",
              "사이클 판정 기록(손으로 갱신) — 트랙: D램 · 낸드 · HBM · 레거시"),
    "lit": ("사이클 체크리스트 점등 수", True, "개", "체크리스트 >= 6", "사이클 판정 기록"),
    "inventory": ("재고 점등", False, "", "재고 점등",
                  "체크리스트 ③·④ 동시 또는 ⑤ — 사이클 판정 기록"),
    "drawdown": ("52주 고점 대비", True, "%", "고점 대비 <= -30", "시세(네이버 · 야후)"),
    "dividend": ("1년치 배당 — 그 전 1년 대비", True, "%", "배당 <= -10",
                 "배당 기록(야후) — 지급 횟수로 1년치를 셈"),
}
#: 화면 메뉴 순서
MENU = ("eps90", "quality", "price", "trend", "phase", "lit", "inventory", "dividend", "drawdown")

def _squash(text: str) -> str:
    """이름 비교용 — 공백 · 가운뎃점 · 밑줄 · 붙임표를 빼고 소문자."""
    return re.sub(r"[\s·_\-]", "", str(text or "")).lower()


_ALIASES: dict[str, str] = {}
for _k, _names in {
    "eps90": ("선행eps90", "선행eps90일", "선행eps", "eps90", "eps"),
    "quality": ("품질미달", "품질통과상실", "quality", "quality_fail"),
    "price": ("가격부담높음", "가격부담", "price", "price_heavy"),
    "trend": ("실적추세악화", "실적추세", "trend", "trend_bad"),
    "lit": ("체크리스트", "체크리스트점등", "점등", "checklist", "lit"),
    "inventory": ("재고점등", "재고", "inventory"),
    "drawdown": ("고점대비", "52주고점대비", "drawdown", "dd"),
    "dividend": ("배당", "12개월배당", "배당변화", "dividend"),
}.items():
    for _n in _names:
        _ALIASES[_squash(_n)] = _k
#: 사이클 국면 — 이름 → 트랙 key ("" = 체크리스트 기준 트랙)
PHASE_TRACKS = {"국면": "", "사이클국면": "", "phase": "",
                "d램국면": "dram", "디램국면": "dram", "dram국면": "dram", "d램": "dram", "dram": "dram",
                "낸드국면": "nand", "nand국면": "nand", "낸드": "nand", "nand": "nand",
                "hbm국면": "hbm", "hbm": "hbm",
                "레거시국면": "legacy", "레거시": "legacy", "legacy": "legacy"}
PHASE_TRACKS = {_squash(k): v for k, v in PHASE_TRACKS.items()}
TRACK_NAMES = {"dram": "D램", "nand": "낸드", "hbm": "HBM", "legacy": "레거시"}
#: 메뉴 이름과 비슷한데 정확히 같지 않은 글 → 경고 (자동 판정이 안 된다는 것을 알리려고)
_NEAR = ("품질", "가격", "추세", "재고", "eps", "국면", "배당", "고점", "체크", "점등")
_OPS = {"<=": "<=", ">=": ">=", "≤": "<=", "≥": ">=", "<": "<", ">": ">"}
_COND_RE = re.compile(r"^(.*?)\s*(<=|>=|≤|≥|<|>)\s*([+\-−]?\d+(?:\.\d+)?)\s*(%|개|단계)?\s*$")
#: 다시 볼 날이 이 일수 안이면 '곧'
REVIEW_SOON_DAYS = 7
#: 선행 EPS 90일 변화가 이 값(비율)을 넘으면 추정 이상값으로 보고 판정하지 않음 (integrate.EPS_OUTLIER 와 같음)
EPS_OUTLIER = 1.0

ON, OFF, NA, MANUAL, BAD = "on", "off", "na", "manual", "bad"
STATE_WORD = {ON: "켜짐", OFF: "꺼짐", NA: "판정 불가", MANUAL: "직접 확인", BAD: "읽지 못함"}
_CIRCLED = {1: "①", 2: "②", 3: "③", 4: "④"}


@dataclass
class Cond:
    raw: str
    kind: str                        # CONDITIONS 키 · "manual" · "bad"
    op: str = ""
    value: float | None = None
    track: str = ""                  # phase 일 때 트랙 ("" = 기준 트랙)
    warn: str = ""                   # 읽기는 했지만 알릴 것 (메뉴와 비슷한 이름 등)


@dataclass
class Thesis:
    symbol: str
    why: str = ""
    conds: list[Cond] = field(default_factory=list)
    review: dt.date | None = None
    problems: list[str] = field(default_factory=list)


@dataclass
class Result:
    cond: Cond
    state: str
    detail: str
    src: str = ""


def norm(symbol) -> str:
    """종목 표기 맞추기 — 미국은 대문자 · BRK-B → BRK.B, 한국 코드는 그대로."""
    s = str(symbol or "").strip().strip('"').strip("'")
    return s if s.isdigit() else s.upper().replace("-", ".")


def market_of(symbol: str) -> str:
    s = norm(symbol)
    return "kr" if s.isdigit() and len(s) == 6 else "us"


def parse_cond(raw) -> Cond:
    """조건 글 하나 → Cond. 비교 기호가 있으면 숫자 조건, 없으면 이름표 또는 '직접 확인'."""
    text = str(raw or "").strip()
    if not text:
        return Cond(raw="", kind=BAD, warn="빈 조건")
    if text.startswith(("직접:", "직접 :", "manual:")):
        return Cond(raw=text, kind=MANUAL)
    m = _COND_RE.match(text)
    if m:
        name, op, num, _unit = m.groups()
        key = _squash(name)
        value = float(num.replace("−", "-"))
        if key in PHASE_TRACKS:
            if not 1 <= value <= 4:
                return Cond(raw=text, kind=BAD, warn="국면은 1~4 (①~④)")
            return Cond(raw=text, kind="phase", op=_OPS[op], value=value, track=PHASE_TRACKS[key])
        kind = _ALIASES.get(key)
        if kind is None or not CONDITIONS[kind][1]:
            return Cond(raw=text, kind=BAD,
                        warn="비교 기호가 있는데 모르는 이름 — 숫자 조건 메뉴: "
                             + " · ".join(CONDITIONS[k][3] for k in MENU if CONDITIONS[k][1]))
        return Cond(raw=text, kind=kind, op=_OPS[op], value=value)
    key = _squash(text)
    kind = _ALIASES.get(key)
    if kind is not None and not CONDITIONS[kind][1]:
        return Cond(raw=text, kind=kind)
    if kind is not None:                       # 숫자 조건 이름인데 기준이 없음
        return Cond(raw=text, kind=BAD, warn=f"기준 숫자가 없음 — 예: {CONDITIONS[kind][3]}")
    warn = ""
    if any(w in key for w in _NEAR):
        warn = "자동 판정 이름과 비슷하지만 같지 않아 '직접 확인' 으로 둠 — 자동으로 보려면 메뉴 이름 그대로"
    return Cond(raw=text, kind=MANUAL, warn=warn)


def _date(v) -> dt.date | None:
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    try:
        return dt.date.fromisoformat(str(v).strip()[:10])
    except (TypeError, ValueError):
        return None


_FIELDS = {"why": "why", "이유": "why", "산이유": "why",
           "sell": "sell", "팔조건": "sell", "조건": "sell",
           "review": "review", "재검토": "review", "다시볼날": "review"}


# [THESIS."X"] 표 안에 이런 칸이 있으면 — Secrets 에서 THESIS 를 위에 두어 그 뒤의 설정 줄이 표로
# 빨려 들어간 것. 값은 비밀일 수 있어 이름만 알립니다.
_ROOT_LIKE = re.compile(r"^[A-Z][A-Z0-9_]{2,}$")
_SECRET_WORDS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "PORTFOLIO")


def _looks_swallowed(field) -> bool:
    s = str(field)
    return bool(_ROOT_LIKE.match(s)) or any(w in s.upper() for w in _SECRET_WORDS)


def parse(src) -> tuple[dict[str, Thesis], list[str]]:
    """Secrets 의 THESIS (매핑 또는 TOML 글) → ({종목: Thesis}, [파일 전체 문제]).

    틀린 곳이 있어도 던지지 않습니다 — 읽을 수 있는 종목은 읽고, 문제는 글로 돌려줍니다."""
    if src is None or (isinstance(src, str) and not src.strip()):
        return {}, []
    problems: list[str] = []
    if isinstance(src, str):
        try:
            import tomllib  # noqa: PLC0415 - 파이썬 3.11+
            got = tomllib.loads(src)
        except ImportError:
            return {}, ["THESIS 를 글로 적으면 이 서버에서 읽지 못합니다 — [THESIS.\"종목\"] 표로 적어 주세요"]
        except Exception as exc:  # noqa: BLE001 - TOML 오류
            return {}, [f"THESIS 의 TOML 형식 오류 — {str(exc)[:120]}"]
        src = got.get("THESIS", got)
    if not isinstance(src, Mapping):
        return {}, ["THESIS 는 종목마다 표여야 합니다 — [THESIS.\"MU\"] 아래 why · sell · review"]
    out: dict[str, Thesis] = {}
    for key, body in src.items():
        sym = norm(key)
        if not sym:
            continue
        if not isinstance(body, Mapping):
            problems.append(f"{sym}: 표 형식이 아님 — [THESIS.\"{sym}\"] 아래에 why · sell · review 를 적어 주세요")
            continue
        th = Thesis(symbol=sym)
        for fk, fv in body.items():
            name = _FIELDS.get(_squash(fk))
            if name is None and _looks_swallowed(fk):
                problems.append(f"[THESIS.\"{sym}\"] 표 안에 '{fk}' 가 있습니다 — THESIS 가 Secrets 위쪽에 있어 그 아래 "
                                f"'{fk}' 줄이 표로 들어가 앱에서 빠졌을 수 있습니다. THESIS 표들을 Secrets 맨 아래로 옮겨 주세요")
            elif name is None:
                th.problems.append(f"모르는 칸 '{fk}' — 무시함 (쓸 수 있는 칸: why · sell · review)")
            elif name == "why":
                th.why = str(fv or "").strip()
            elif name == "sell":
                items = fv if isinstance(fv, (list, tuple)) else re.split(r"[\n;]", str(fv or ""))
                th.conds = [parse_cond(x) for x in items if str(x or "").strip()]
            elif name == "review":
                th.review = _date(fv)
                if th.review is None and str(fv or "").strip():
                    th.problems.append(f"다시 볼 날 '{fv}' 을 읽지 못함 — YYYY-MM-DD")
        if sym in out:
            problems.append(f"{sym}: 두 번 적혀 있어 뒤의 것을 씀")
        out[sym] = th
    return out, problems


def _cmp(x: float, op: str, v: float) -> bool:
    return {"<=": x <= v, ">=": x >= v, "<": x < v, ">": x > v}[op]


def _pct(x: float) -> str:
    return f"{x:+.1f}%".replace("-", "−")


def _thr(c: Cond, unit: str = "%") -> str:
    sym = {"<=": "≤", ">=": "≥", "<": "<", ">": ">"}[c.op]
    if c.kind == "phase":
        return f"{sym} {_CIRCLED.get(int(c.value), int(c.value))}"
    num = f"{c.value:g}".replace("-", "−")
    return f"{sym} {num}{unit}"


def evaluate(th: Thesis, facts: dict) -> list[Result]:
    """조건마다 켜짐 · 꺼짐 · 판정 불가 · 직접 확인 · 읽지 못함 + 근거 글 · 출처.

    facts (화면이 모아 넘김 — 없는 값은 None):
      eps90 (비율) · eps_note · eps_src / quality (통과 True · 미달 False) · quality_note /
      price_state (heavy · light · edge · na) · price_note / td (True · False) /
      quality_src (품질 · 실적 추세) · price_src (가격) — 없으면 fund_src /
      phases {트랙: (번호, 글)} · main_track · lit · inventory · cycle_src /
      off_high (비율, 음수) · high_src / div_change (비율) · div_note · div_src
    """
    out: list[Result] = []
    for c in th.conds:
        k = c.kind
        if k == BAD:
            out.append(Result(c, BAD, c.warn or "읽지 못함"))
            continue
        if k == MANUAL:
            out.append(Result(c, MANUAL, "직접 확인 — 다시 볼 날에 사람이 봄"
                              + (f" · {c.warn}" if c.warn else "")))
            continue
        if k == "eps90":
            v = facts.get("eps90")
            src = facts.get("eps_src", "")
            if v is None:
                out.append(Result(c, NA, facts.get("eps_note") or "선행 EPS 추정 없음", src))
            elif abs(v) > EPS_OUTLIER:
                out.append(Result(c, NA, f"추정 이상값 ({_pct(v * 100)}) — 판정하지 않음", src))
            else:
                note = facts.get("eps_note") or ""
                out.append(Result(c, ON if _cmp(v * 100, c.op, c.value) else OFF,
                                  f"선행 EPS 90일 {_pct(v * 100)} (기준 {_thr(c)})"
                                  + (f" · {note}" if note else ""), src))
        elif k == "quality":
            q = facts.get("quality")
            note = facts.get("quality_note") or ""
            if q is None:
                out.append(Result(c, NA, note or "품질 심사 대상 아님 (지수 밖 · ETF)",
                                  facts.get("quality_src") or facts.get("fund_src", "")))
            else:
                out.append(Result(c, OFF if q else ON, ("통과 · " if q else "미달 · ") + note,
                                  facts.get("quality_src") or facts.get("fund_src", "")))
        elif k == "price":
            ps = facts.get("price_state")
            note = facts.get("price_note") or ""
            if ps in (None, "na"):
                out.append(Result(c, NA, note or "가격 판정 안 함 (금융업 · 사이클 왜곡 · 계산 대상 아님)",
                                  facts.get("price_src") or facts.get("fund_src", "")))
            else:
                word = {"heavy": "높음", "light": "낮음", "edge": "경계"}.get(ps, ps)
                # 화면 카드 글(integrate._price)이 이미 '가격 부담 …' 으로 시작하면 그대로 (두 번 쓰지 않게)
                text = note if note.startswith("가격 부담") else f"가격 부담 {word}" + (f" · {note}" if note else "")
                out.append(Result(c, ON if ps == "heavy" else OFF, text,
                                  facts.get("price_src") or facts.get("fund_src", "")))
        elif k == "trend":
            td = facts.get("td")
            if td is None:
                out.append(Result(c, NA, "성장 지표 없음 (심사 대상 아님)",
                                  facts.get("quality_src") or facts.get("fund_src", "")))
            else:
                out.append(Result(c, ON if td else OFF,
                                  "매출 · 영업이익 3년 연속 감소" if td else "3년 연속 감소 아님",
                                  facts.get("quality_src") or facts.get("fund_src", "")))
        elif k == "phase":
            phases = facts.get("phases") or {}
            tk = c.track or facts.get("main_track") or "dram"
            got = phases.get(tk)
            if not got:
                out.append(Result(c, NA, f"{TRACK_NAMES.get(tk, tk)} 국면 기록 없음", facts.get("cycle_src", "")))
            else:
                n, short = got
                out.append(Result(c, ON if _cmp(n, c.op, c.value) else OFF,
                                  f"{TRACK_NAMES.get(tk, tk)} {short} (기준 {_thr(c)})", facts.get("cycle_src", "")))
        elif k == "lit":
            lit = facts.get("lit")
            if lit is None:
                out.append(Result(c, NA, "사이클 판정 기록 없음", facts.get("cycle_src", "")))
            else:
                out.append(Result(c, ON if _cmp(lit, c.op, c.value) else OFF,
                                  f"점등 {lit}/10 (기준 {_thr(c, '개')})", facts.get("cycle_src", "")))
        elif k == "inventory":
            inv = facts.get("inventory")
            if inv is None:
                out.append(Result(c, NA, "사이클 판정 기록 없음", facts.get("cycle_src", "")))
            else:
                out.append(Result(c, ON if inv else OFF,
                                  "재고 점등 (③·④ 동시 또는 ⑤)" if inv else "재고 미점등 (③·④ 동시 · ⑤ 아님)",
                                  facts.get("cycle_src", "")))
        elif k == "drawdown":
            v = facts.get("off_high")
            if v is None:
                out.append(Result(c, NA, "52주 고점 없음 (시세)", facts.get("high_src", "")))
            else:
                out.append(Result(c, ON if _cmp(v * 100, c.op, c.value) else OFF,
                                  f"52주 고점 대비 {_pct(v * 100)} (기준 {_thr(c)})", facts.get("high_src", "")))
        elif k == "dividend":
            v = facts.get("div_change")
            if v is None:
                out.append(Result(c, NA, facts.get("div_note") or "배당 기록 없음", facts.get("div_src", "")))
            else:
                note = facts.get("div_note") or ""
                out.append(Result(c, ON if _cmp(v * 100, c.op, c.value) else OFF,
                                  f"1년치 배당 그 전 대비 {_pct(v * 100)} (기준 {_thr(c)})"
                                  + (f" · {note}" if note else ""), facts.get("div_src", "")))
    return out


def dividend_change(history, today: dt.date) -> tuple[float | None, str]:
    """최근 1년치 배당(지급 횟수 N회) 합 ÷ 그 전 N회 합 − 1. 배당 기록 [(YYYY-MM-DD, 금액)].

    달력 365일로 자르면 분기 배당의 배당락일이 경계를 넘나들 때 3회 · 5회로 잡혀 ±30%
    가짜 변화가 생기므로, 횟수로 자릅니다(N = 간격으로 추정 — 월 12 · 분기 4 · 반기 2 · 연 1).
    마지막 배당이 평소 간격의 2배 넘게 지났으면 '배당이 끊김' 으로 −100%."""
    import statistics  # noqa: PLC0415

    hist = sorted((day, float(a)) for d, a in (history or []) if (day := _date(d)) and a)
    if len(hist) < 2:
        return None, "배당 기록이 모자람"
    gaps = [(b[0] - a[0]).days for a, b in zip(hist, hist[1:])][-8:]
    gap = statistics.median(gaps)
    n = 12 if gap <= 40 else 4 if gap <= 120 else 2 if gap <= 220 else 1
    since = (today - hist[-1][0]).days
    if since > 2 * max(gap, 25):
        return -1.0, f"마지막 배당 {hist[-1][0].isoformat()} 뒤로 없음 (평소 간격 {gap:.0f}일)"
    if len(hist) < 2 * n:
        return None, f"비교할 배당 기록이 모자람 ({len(hist)}회 — {2 * n}회 필요)"
    now = sum(a for _d, a in hist[-n:])
    prev = sum(a for _d, a in hist[-2 * n:-n])
    if prev <= 0:
        return None, "그 전 배당 합이 0"
    return now / prev - 1, f"최근 {n}회 합 vs 그 전 {n}회 합"


def review_state(th: Thesis, today: dt.date) -> tuple[str, str]:
    """('late' 지남 · 'soon' 7일 안 · 'ok' · '' 날짜 없음, 글)."""
    if th.review is None:
        return "", ""
    days = (th.review - today).days
    when = th.review.strftime("%m/%d")
    if days < 0:
        return "late", f"다시 볼 날 {when} · {-days}일 지남"
    if days <= REVIEW_SOON_DAYS:
        return "soon", f"다시 볼 날 {when} · D-{days}" if days else f"다시 볼 날 {when} · 오늘"
    return "ok", f"다시 볼 날 {when} · D-{days}"


#: 데모 모드용 — 지어낸 예시입니다 (portfolio.DEMO 종목)
DEMO = {
    "MU": {"why": "(데모) HBM 비중 확대 · 장기 공급 계약", "review": "2026-12-18",
           "sell": ["선행EPS90 <= -5", "재고 점등", "D램 국면 >= 3", "직접: HBM 점유율 1위 상실"]},
    "MSFT": {"why": "(데모) 클라우드 · AI 매출 성장", "sell": ["선행EPS90 <= -5", "실적 추세 악화", "품질 미달"]},
    "005930": {"why": "(데모) 메모리 업황 회복", "sell": ["선행EPS90 <= -5", "D램 국면 >= 3", "체크리스트 >= 6"]},
}


#: 초안 — 종류별 기본 조건 (사용자가 고쳐 쓰는 출발점일 뿐, 권유가 아님)
DRAFT_CONDS = {
    "memory": ("선행EPS90 <= -5", "재고 점등", "D램 국면 >= 3"),
    # 메모리 노출이지만 수집기가 선행 EPS 를 받지 않는 종목(지주사 등) — 사이클 조건만
    "memory_only": ("재고 점등", "D램 국면 >= 3"),
    "screened": ("선행EPS90 <= -5", "실적 추세 악화", "품질 미달"),
    "other": ("직접: 이 종목(ETF)을 산 이유가 바뀌면",),
}


def draft(items, today: dt.date, *, days: int = 90) -> str:
    """보유 종목 → Secrets 에 붙여 넣을 THESIS 초안 (TOML). items = [(종목, 이름, 종류)],
    종류 = memory(사이클 노출 · 선행 EPS 있음) · memory_only(사이클 노출 · EPS 없음) ·
    screened(품질 심사 대상) · other(ETF · 지수 밖)."""
    review = (today + dt.timedelta(days=days)).isoformat()
    lines = ["# 초안 — 산 이유(why)와 팔 조건(sell)을 직접 고친 뒤, Streamlit Cloud → 앱 설정 → Secrets 의",
             "# 맨 아래에 붙여 넣으세요. [표] 아래 줄은 모두 그 표에 들어가므로 다른 '이름 = 값' 줄",
             "# (PORTFOLIO · API 키)보다 뒤에 둡니다. 조건 이름은 '조건 메뉴' 그대로 써야 자동으로 판정됩니다.",
             "# 아래 조건은 대시보드가 자동 판정할 수 있는 예시일 뿐 — 무엇을 팔 조건으로 둘지는 직접 정합니다."]
    for sym, name, kind in items:
        conds = DRAFT_CONDS.get(kind, DRAFT_CONDS["other"])
        lines += ["", f'[THESIS."{norm(sym)}"]' + (f"  # {name}" if name and name != sym else ""),
                  'why = "(산 이유 한 줄)"',
                  "sell = [" + ", ".join(f'"{c}"' for c in conds) + "]",
                  f'review = "{review}"']
    return "\n".join(lines) + "\n"


def summary(cards: list[tuple[Thesis, list[Result]]], today: dt.date) -> dict:
    """{on: 켜진 조건이 있는 종목 수, late: 다시 볼 날 지난 종목 수, bad: 읽지 못한 조건 수}."""
    return {"on": sum(1 for _t, rs in cards if any(r.state == ON for r in rs)),
            "late": sum(1 for t, _rs in cards if review_state(t, today)[0] == "late"),
            "bad": sum(1 for _t, rs in cards for r in rs if r.state == BAD)}


def order(cards: list[tuple[Thesis, list[Result]]], today: dt.date) -> list[tuple[Thesis, list[Result]]]:
    """켜진 조건 많은 순 → 다시 볼 날 지남 → 읽지 못함 → 나머지 (같으면 종목 이름순)."""
    def key(item):
        t, rs = item
        return (-sum(1 for r in rs if r.state == ON), review_state(t, today)[0] != "late",
                -sum(1 for r in rs if r.state == BAD), t.symbol)
    return sorted(cards, key=key)
