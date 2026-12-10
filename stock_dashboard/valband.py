"""자기 과거 범위 대비 밸류에이션 위치 (2026-12-09, 사용자 승인 "제안대로 진행해줘" → 진행 ·
후보 + 관심종목 · 단순 방식 먼저).

질문: 지금 PBR · PER 이 **그 종목 자신의** 지난 몇 년 범위에서 어디쯤인가. 역DCF(가격 등)는
"요구 성장률이 과거 성장률보다 낮은가" 를 보는데, 사이클 왜곡 · 금융업은 판정을 못 합니다 —
그 자리를 보완하는 참고 줄입니다. **판정 · 등 · 관문 · 순서 · 모의 매수에는 쓰지 않습니다.**

계산 (단순 방식 — 사용자 선택)
  · 달마다(월말 종가) 그 달에 알 수 있던 최근 회계연도 재무로 배수를 냅니다. 회계연도 말에서
    LAG_DAYS(90일) 지난 달부터 그 해 재무를 씁니다 (사업보고서 · 10-K 가 나온 뒤).
  · 과거 시가총액 = 지금 시가총액 × (그 달 종가 ÷ 지금 주가). **지금 주식 수가 과거에도
    같았다고 보는 것**이라, 자사주를 많이 사들인 회사는 과거 시가총액 · 배수가 실제보다 낮게
    잡혀 지금 위치가 실제보다 높게(비싸게) 나오고, 증자가 많았던 회사는 반대입니다.
  · **미국은 주식 수 보정** (12/09 저녁, 사용자 "제안대로 해줘"): SEC 의 회계연도별 희석 가중평균
    주식 수(없으면 기본)로 위 값에 (그 해 주식 수 ÷ 지금 배수에 쓴 해의 주식 수)를 곱합니다.
    SEC 값은 '보고 당시' 숫자라 분할 전 보고분은 분할 뒤 기준으로 맞춥니다 — 그 값을 실은
    보고서의 **제출일 뒤**에 일어난 분할 비율을 전부 곱함(분할 뒤에 낸 보고서는 비교란까지
    이미 고쳐 적혀 있음 — 12/09 NVDA 실제 응답으로 확인: 2021년 4:1 · 2024년 10:1 을 거쳐도
    8개 회계연도가 245~253억 주로 이어짐). 분할 날짜는 월봉에서 얻어 달 단위까지만 압니다.
    다음이면 보정하지 않고 지금 주식 수 기준으로 둡니다(v 에 adj 없음): 분할 이력을 모름 ·
    제출과 분할이 같은 달 · 쓰는 해(가운데 · 최근)의 주식 수가 빔 · 이웃한 해의 주식 수가
    SHARE_STEP(1.45배) 넘게 뜀(분할을 놓쳤거나 큰 합병). 주식 수가 최근 해만 있으면(GOOGL 은
    2022 회계연도부터 — 그 전에는 주식 종류별로만 보고) 앞 해는 가장 이른 값으로 두는 부분
    보정(adj = 2). 한국은 연도별 주식 수를 받는 곳이 없어 보정하지 않습니다.
    실제 값으로 본 크기(12/09 SEC): AAPL 희석 주식 수 2017 회계연도 210억 → 2026 회계연도 147억
    (−30%) — 보정 전에는 2017~2018년 배수가 그만큼 낮게 잡혔습니다.
  · PBR = 시가총액 ÷ 자본(미국 StockholdersEquity · 한국 자본총계), PER = 시가총액 ÷ 최근
    회계연도 순이익(최근 12개월 합이 아님 — 연간 재무만 받습니다). 순이익이 0 이하인 달은
    PER 에서 빼고 '적자 달' 로 셉니다. **과거 선행 PER 은 무료 출처에 없어 만들지 않습니다.**
  · 위치(q) = 지난 달들 가운데 지금 배수보다 **낮았던** 달의 비율 (0 = 가장 쌈 · 1 = 가장 비쌈).
  · 월봉은 분할이 반영된 종가(야후 Close · 네이버 수정주가). 그래도 달 사이 종가가 JUMP(3배)
    넘게 뛰거나 꺼지면 분할이 빠진 것으로 보고 그 뒤 달만 씁니다 (지수 구성 종목에서 한 달
    3배 · 3분의 1 은 사실상 분할 · 병합뿐 — 2배 안쪽의 무상증자는 못 걸러냅니다).

데이터 흐름
  심사 때(미국 하루 1회 · 한국 주 1회) screens[].v = inputs() — 연도별 [회계연도 말, 순이익, 자본]
  수집 끝에 tools/collect.build_valband: 10년 월봉(야후 · 네이버)을 valpx.json 에 이어 두고
  (PX_MAX_AGE_DAYS 마다 다시 받음) → position() → 깔때기 파일의 rows[].v · watch[].v 에 실음.
"""
from __future__ import annotations

import datetime as dt

#: screens[].v 의 금액 단위 (백만 — 달러 · 원 모두)
UNIT = 1_000_000
#: 회계연도 말에서 이만큼 지난 달부터 그 해 재무를 씀 (보고서가 나온 뒤)
LAG_DAYS = 90
#: 배수를 낸 달이 이보다 적으면 위치를 내지 않음
MIN_MONTHS = 36
#: 가장 길게 보는 달 수 (10년)
MAX_MONTHS = 120
#: 달 사이 종가가 이 배수 넘게 뛰거나 꺼지면 분할 미반영으로 보고 그 앞 달은 버림
JUMP = 3.0
#: 이어 둔 마지막 달 종가와 지금 주가가 이 배수 넘게 다르면(분할 직후 등) 위치를 내지 않고 다시 받음
NOW_GAP = 2.0
#: 월봉을 다시 받는 주기(일) · 한 회차에 시장마다 새로 받는 종목 수 상한
PX_MAX_AGE_DAYS = 6.5
PX_MAX_FETCH = 130
#: 연도 줄을 최대 몇 해 싣나
MAX_YEARS = 12
#: 주식 수 단위 (천 주) · 이웃한 해의 주식 수가 이 배수 넘게 뛰면 보정을 믿지 않음
SHARE_UNIT = 1_000
SHARE_STEP = 1.45


# ── 심사 때: 연도별 재무 추리기 ────────────────────────────────────────────────

#: 깔때기 밖 관심 종목의 시가총액 — 받은 주식 수(시가총액 ÷ 그때 주가)를 valpx.json 의 sh 에 두고
#: 7일 안이면 다시 묻지 않고, 야후가 막힌 회차에는 90일까지 '주식 수 × 지금 주가' 로 이어 씀(12/10)
SH_FRESH_DAYS = 7
SH_MAX_DAYS = 90


def cap_from_shares(entry, price: float | None, now: float, max_days: float = SH_MAX_DAYS):
    """이어 둔 [주식 수, 받은 시각, 그때 주가] 로 지금 시가총액. 너무 오래됐거나 그 뒤 주가가 2배
    넘게 달라졌으면(분할 의심 — NOW_GAP) None."""
    try:
        shares, at, p0 = float(entry[0]), float(entry[1]), float(entry[2])
    except (TypeError, ValueError, IndexError):
        return None
    if not price or shares <= 0 or p0 <= 0 or now - at > max_days * 86400:
        return None
    if max(price / p0, p0 / price) > NOW_GAP:
        return None
    return shares * float(price)


def share_rows(facts) -> list:
    """SEC companyfacts → 회계연도별 주식 수 [[회계연도 말, 주식 수, 제출일], …] (12/09 저녁).

    희석 가중평균(없는 해는 기본) · 연간 구간만 · 같은 기간은 가장 늦게 낸 값(sources.edgar_xbrl
    .dedupe) — 그 제출일이 분할 보정의 기준입니다. 못 읽으면 빈 목록.
    """
    from sources.edgar_facts import SHARE_TAGS  # noqa: PLC0415

    try:
        got = facts.annual_merged(SHARE_TAGS)
    except Exception:  # noqa: BLE001
        return []
    return [[f.end, f.val, f.filed] for f in got
            if _day(f.end) and _day(f.filed) and isinstance(f.val, (int, float)) and f.val > 0]


def inputs(screen, shares=None) -> dict | None:
    """심사 직후(연도별 숫자가 메모리에 있을 때) {"u": 단위, "r": [[회계연도 말, 순이익, 자본], …]}.

    금액은 UNIT(백만) 단위 정수, 없는 값은 None. 쓸 줄이 없으면 None.
    shares = share_rows() 결과를 주면 "s": [[회계연도 말, 주식 수(천 주), 제출일], …] 도 실음(미국).
    """
    rows = []
    for y in getattr(screen, "years", None) or []:
        end = str(getattr(y, "end", "") or "")[:10]
        ni, eq = getattr(y, "net_income", None), getattr(y, "equity", None)
        if _day(end) is None or (ni is None and eq is None):
            continue
        rows.append([end, None if ni is None else round(ni / UNIT),
                     None if eq is None else round(eq / UNIT)])
    rows.sort(key=lambda r: r[0])
    if not rows:
        return None
    out = {"u": UNIT, "r": rows[-MAX_YEARS:]}
    first = out["r"][0][0]
    sh = sorted([str(e)[:10], round(float(n) / SHARE_UNIT), str(f)[:10]] for e, n, f in shares or []
                if str(e)[:10] >= first)
    if sh:
        out["s"] = sh[-MAX_YEARS:]
    return out


# ── 월봉 묶기 ─────────────────────────────────────────────────────────────────

def _day(text) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(text)[:10])
    except (TypeError, ValueError):
        return None


def _ym_index(ym: str) -> int | None:
    try:
        y, m = int(str(ym)[:4]), int(str(ym)[5:7])
    except (TypeError, ValueError):
        return None
    return y * 12 + (m - 1) if 1 <= m <= 12 and str(ym)[4:5] == "-" else None


def _ym_of(index: int) -> str:
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def month_end(ym: str) -> dt.date | None:
    i = _ym_index(ym)
    if i is None:
        return None
    nxt = i + 1
    return dt.date(nxt // 12, nxt % 12 + 1, 1) - dt.timedelta(days=1)


def monthly(pairs) -> list[tuple[str, float]]:
    """[(날짜 또는 'YYYY-MM', 종가), …] → 달마다 **마지막** 값 하나, 오래된 것부터.

    일봉을 넣어도 됩니다(같은 달의 뒤 날짜가 앞 값을 덮음). 0 이하 · 숫자가 아닌 값은 버림.
    """
    by: dict[int, tuple[str, float]] = {}
    for item in pairs or []:
        try:
            raw, close = str(item[0]), float(item[1])
        except (TypeError, ValueError, IndexError):
            continue
        i = _ym_index(raw[:7])
        if i is None or not close > 0:
            continue
        key = raw[:10]
        if i not in by or key >= by[i][0]:
            by[i] = (key, close)
    return [(_ym_of(i), by[i][1]) for i in sorted(by)]


def pack(months, at: float, src: str = "", splits=None) -> dict | None:
    """[(YYYY-MM, 종가)] → 이어 둘 모양 {"at", "m0", "c": [빈 달은 None], "src", "sp"?}.

    splits = [[날짜, 비율], …] 를 주면(빈 목록 = '분할 없음' 도) "sp": [[YYYY-MM, 비율], …] 로 실음.
    None 이면 '모름' — 키를 넣지 않습니다."""
    ms = monthly(months)
    if not ms:
        return None
    i0, i1 = _ym_index(ms[0][0]), _ym_index(ms[-1][0])
    by = {_ym_index(ym): c for ym, c in ms}
    out = {"at": int(at), "m0": ms[0][0],
           "c": [None if by.get(i) is None else round(by[i], 4) for i in range(i0, i1 + 1)]}
    if src:
        out["src"] = src
    if splits is not None:
        out["sp"] = [[str(d)[:7], round(float(r), 6)] for d, r in splits
                     if _ym_index(str(d)[:7]) is not None and isinstance(r, (int, float)) and r > 0]
    return out


def unpack(px: dict | None) -> list[tuple[str, float]]:
    i0 = _ym_index((px or {}).get("m0", ""))
    if i0 is None:
        return []
    return [(_ym_of(i0 + k), float(c)) for k, c in enumerate((px or {}).get("c") or [])
            if isinstance(c, (int, float)) and c > 0]


def needs_fetch(px: dict | None, now: float, price: float | None = None) -> bool:
    """월봉을 새로 받아야 하나 — 없음 · 오래됨(PX_MAX_AGE_DAYS) · 마지막 달 종가가 지금 주가와
    NOW_GAP 배 넘게 다름(분할 직후)."""
    ms = unpack(px)
    if not ms:
        return True
    if now - float((px or {}).get("at") or 0) > PX_MAX_AGE_DAYS * 86_400:
        return True
    return bool(price and price > 0 and not (1 / NOW_GAP <= ms[-1][1] / price <= NOW_GAP))


def fetch_order(targets: list, px_by: dict, now: float, prices: dict | None = None,
                first: set = frozenset(), limit: int = PX_MAX_FETCH) -> list:
    """이번 회차에 월봉을 받을 종목 — 없는 것 → 오래된 순, first(관심 종목)는 그 안에서 앞.

    한 회차에 limit 개까지만 (야후 · 네이버에 한꺼번에 몰아 묻지 않게 — 남은 것은 다음 회차).
    """
    need = [t for t in dict.fromkeys(targets)
            if needs_fetch(px_by.get(t), now, (prices or {}).get(t))]
    need.sort(key=lambda t: (t not in first, bool(unpack(px_by.get(t))),
                             float((px_by.get(t) or {}).get("at") or 0)))
    return need[:max(0, int(limit))]


# ── 위치 계산 ─────────────────────────────────────────────────────────────────

def _fy_rows(v: dict | None) -> list[tuple[dt.date, float | None, float | None]]:
    u = float((v or {}).get("u") or UNIT)
    out = []
    for r in (v or {}).get("r") or []:
        if not isinstance(r, (list, tuple)) or len(r) < 3:
            continue
        end = _day(r[0])
        if end is None:
            continue
        ni = float(r[1]) * u if isinstance(r[1], (int, float)) else None
        eq = float(r[2]) * u if isinstance(r[2], (int, float)) else None
        out.append((end, ni, eq))
    return sorted(out, key=lambda x: x[0])


def _row_at(rows, day: dt.date):
    """그날 알 수 있던 최근 회계연도 줄 (회계연도 말 + LAG_DAYS ≤ 그날). 없으면 None."""
    got = None
    for r in rows:
        if r[0] + dt.timedelta(days=LAG_DAYS) <= day:
            got = r
        else:
            break
    return got


def _stat(vals: list, now: float | None, digits: int, base: list | None = None) -> dict | None:
    """base = 보정 전(지금 주식 수 기준) 값들 — 주면 q0(보정 전 위치)를 같이 적어 차이를 잴 수 있게."""
    if now is None or len(vals) < MIN_MONTHS:
        return None
    s = sorted(vals)
    out = {"x": round(now, digits), "q": round(sum(1 for v in s if v < now) / len(s), 3),
           "lo": round(s[0], digits), "hi": round(s[-1], digits),
           "med": round(s[len(s) // 2], digits), "n": len(s)}
    if base:
        out["q0"] = round(sum(1 for v in base if v < now) / len(base), 3)
    return out


def adj_shares(v: dict | None, splits) -> dict | None:
    """{회계연도 말: 분할을 지금 기준으로 맞춘 주식 수} — 믿을 수 없으면 None (머리말 참고).

    splits = [[YYYY-MM 또는 날짜, 비율], …] (빈 목록 = 분할 없음 · None = 모름).
    """
    if splits is None or not isinstance((v or {}).get("s"), list):
        return None
    sp = []
    for item in splits:
        try:
            i, r = _ym_index(str(item[0])[:7]), float(item[1])
        except (TypeError, ValueError, IndexError):
            return None
        if i is None or not r > 0:
            return None
        sp.append((i, r))
    out: dict = {}
    for row in v["s"]:
        try:
            end, n, filed = _day(row[0]), float(row[1]) * SHARE_UNIT, _ym_index(str(row[2])[:7])
        except (TypeError, ValueError, IndexError):
            continue
        if end is None or filed is None or not n > 0:
            continue
        k = 1.0
        for i, r in sp:
            if i == filed:
                return None                           # 같은 달 — 제출이 분할 앞인지 뒤인지 모름
            if i > filed:
                k *= r
        out[end] = n * k
    ends = sorted(out)
    for a, b in zip(ends, ends[1:]):
        if not (1 / SHARE_STEP <= out[b] / out[a] <= SHARE_STEP):
            return None                               # 분할을 놓쳤거나 큰 합병 — 보정하지 않음
    return out or None


def _shares_at(adj: dict, end: dt.date) -> float | None:
    if end in adj:
        return adj[end]
    near = min(adj, key=lambda d: abs((d - end).days))
    return adj[near] if abs((near - end).days) <= 10 else None   # 52 · 53주 회계연도의 며칠 차이


def position(v: dict | None, months, cap: float | None, price: float | None,
             today: dt.date | None = None, splits=None) -> dict | None:
    """지금 PBR · PER 이 자기 과거 범위의 어디쯤인가.

    v = inputs() · months = [(YYYY-MM, 분할 반영 월말 종가)] · cap = 지금 시가총액 ·
    price = 지금 주가(월봉과 같은 기준) · splits = 그 기간의 분할(미국 — 주식 수 보정용, None = 모름).
    돌려줌 (낼 수 있는 것만 — 둘 다 못 내면 None):
      {"pbr": {x 지금 배수, q 지금보다 낮았던 달의 비율, lo, hi, med, n 달 수, q0?},
       "per": {…, "loss": 적자라 뺀 달 수}, "fy": 지금 배수에 쓴 회계연도 말,
       "m0": 배수를 낸 첫 달, "cut": 1(분할 미반영으로 앞 달을 버렸으면),
       "adj": 1(과거 주식 수를 SEC 값으로 보정했으면 — 그때 q0 = 보정 전 위치) · 2(부분 보정 —
              주식 수가 없는 앞 해는 가장 이른 값으로)}
    """
    rows = _fy_rows(v)
    ms = monthly(months)
    if not rows or not ms or not cap or not price or cap <= 0 or price <= 0:
        return None
    today = today or dt.date.today()
    this_ym = f"{today.year:04d}-{today.month:02d}"
    if not (1 / NOW_GAP <= ms[-1][1] / price <= NOW_GAP):
        return None                                   # 이어 둔 월봉과 지금 주가의 기준이 다름
    ms = [(ym, c) for ym, c in ms if ym < this_ym]    # 끝난 달만 (이번 달은 '지금' 이 대신)
    cut = 0
    for k in range(len(ms) - 1, 0, -1):               # 뒤에서부터 — 크게 튄 자리 앞은 버림
        ratio = ms[k][1] / ms[k - 1][1]
        if ratio > JUMP or ratio < 1 / JUMP:
            ms, cut = ms[k:], 1
            break
    ms = ms[-MAX_MONTHS:]
    cur = _row_at(rows, today)
    if cur is None:
        return None
    used = []                                         # (달, 그 달 종가 기준 시가총액, 재무 줄)
    for ym, close in ms:
        end = month_end(ym)
        row = _row_at(rows, end) if end else None
        if row is not None:
            used.append((ym, cap * close / price, row))
    # 주식 수 보정(미국) — 쓰는 해 전부와 '지금' 해의 주식 수가 있어야 함
    adj = adj_shares(v, splits)
    factor: dict = {}
    partial = False
    if adj:
        ref = _shares_at(adj, cur[0])
        first_known = min(adj)
        for end in {r[0] for _ym, _m, r in used}:
            n = _shares_at(adj, end)
            if n is None and end < first_known:
                # 주식 수가 최근 몇 해만 있는 회사(주식 종류별로만 보고하다 합쳐 보고하기 시작 — 12/09
                # GOOGL 실제 응답: 2022 회계연도부터) — 그 앞 해는 가장 이른 값으로 둠(부분 보정)
                n, partial = adj[first_known], True
            if not ref or not n:
                factor = {}
                break
            factor[end] = n / ref
    pbs, pes, pbs0, pes0, loss = [], [], [], [], 0
    for _ym, mcap, (end, ni, eq) in used:
        m_adj = mcap * factor[end] if factor else mcap
        if eq is not None and eq > 0:
            pbs.append(m_adj / eq)
            pbs0.append(mcap / eq)
        if ni is not None:
            if ni > 0:
                pes.append(m_adj / ni)
                pes0.append(mcap / ni)
            else:
                loss += 1
    _e, ni, eq = cur
    pb = _stat(pbs, cap / eq if eq is not None and eq > 0 else None, 2, pbs0 if factor else None)
    pe = _stat(pes, cap / ni if ni is not None and ni > 0 else None, 1, pes0 if factor else None)
    if pe is not None and loss:
        pe["loss"] = loss
    if pb is None and pe is None:
        return None
    out = {"fy": cur[0].isoformat(), "m0": used[0][0] if used else ""}
    if pb is not None:
        out["pbr"] = pb
    if pe is not None:
        out["per"] = pe
    elif ni is not None and ni <= 0:
        out["per_loss"] = 1                            # 지금 적자라 PER 을 안 냄
    if cut:
        out["cut"] = 1
    if factor:
        out["adj"] = 2 if partial else 1               # 2 = 부분 보정(앞 해는 가장 이른 주식 수로)
    return out


# ── 화면 글 ───────────────────────────────────────────────────────────────────

def _years(n: int) -> str:
    y = n / 12
    return f"{y:.0f}년" if abs(y - round(y)) < 0.25 else f"{y:.1f}년"


def _span(v: dict) -> int:
    return max(int((v.get(k) or {}).get("n") or 0) for k in ("pbr", "per")) if isinstance(v, dict) else 0


def line(v: dict | None) -> str:
    """카드 한 줄(짧게) — '과거 9.8년 · PBR 1.59배(아래 44%) · PER 20.7배(아래 43%)'.

    '아래 44%' = 지난 달들 가운데 지금보다 배수가 낮았던 달이 44% (0% 가장 쌈 · 100% 가장 비쌈).
    범위 · 가운데값 · 적자 달 · 보정 여부는 detail() 에 (12/09 저녁 — 폰에서 카드가 두 줄로 꺾여
    후보 화면이 18% 길어지던 것을 한 줄로). 낼 것이 없으면 빈 글.
    """
    if not isinstance(v, dict):
        return ""
    parts = []
    try:
        if isinstance(v.get("pbr"), dict):
            parts.append(f"PBR {v['pbr']['x']:.2f}배(아래 {float(v['pbr']['q']) * 100:.0f}%)")
        if isinstance(v.get("per"), dict):
            parts.append(f"PER {v['per']['x']:.1f}배(아래 {float(v['per']['q']) * 100:.0f}%)")
        elif v.get("per_loss"):
            parts.append("PER 지금 적자")
        n = _span(v)
    except (KeyError, TypeError, ValueError):
        return ""
    if not parts or not n:
        return ""
    return f"과거 {_years(n)} · " + " · ".join(parts)


def detail(v: dict | None, market: str = "") -> list[str]:
    """근거 탭에 펼쳐 보일 줄들 — 범위 · 가운데값 · 달 수 · 적자 달 · 재무 기준 · 주식 수 보정 여부."""
    if not line(v):
        return []
    out = []
    for key, name, digits in (("pbr", "PBR", 2), ("per", "PER", 1)):
        s = v.get(key)
        if not isinstance(s, dict):
            if key == "per" and v.get("per_loss"):
                out.append("<b>PER</b> — 최근 회계연도가 적자라 내지 않음")
            continue
        try:
            txt = (f"<b>{name} {s['x']:.{digits}f}배</b> — 지난 {_years(int(s['n']))}(월말 {int(s['n'])}개) 중 "
                   f"아래에서 <b>{float(s['q']) * 100:.0f}%</b> · 범위 {s['lo']:.{digits}f}~{s['hi']:.{digits}f}"
                   f" · 가운데 {s['med']:.{digits}f}")
        except (KeyError, TypeError, ValueError):
            continue
        if s.get("loss"):
            txt += f" · 적자 달 {int(s['loss'])}개 제외"
        if s.get("q0") is not None:
            txt += f" · 주식 수 보정 전에는 {float(s['q0']) * 100:.0f}%"
        out.append(txt)
    note = f"재무 기준 {v.get('fy', '?')} 회계연도 · 첫 달 {v.get('m0', '?')}"
    if v.get("adj") == 2:
        note += (" · 과거 주식 수 = SEC 희석 가중평균으로 부분 보정(주식 수가 최근 해만 있어 그 앞은 "
                 "가장 이른 값으로 둠)")
    elif v.get("adj"):
        note += " · 과거 주식 수 = SEC 희석 가중평균으로 보정(분할 반영)"
    elif market == "us":
        note += " · 과거 주식 수 보정 못 함(지금 주식 수 기준 — 자사주 매입이 많았으면 위치가 실제보다 높게 나옴)"
    else:
        note += " · 지금 주식 수 기준(한국은 연도별 주식 수를 받는 곳이 없음)"
    if v.get("cut"):
        note += " · 달 사이 종가가 3배 넘게 튄 자리 앞은 버림(분할 미반영 의심)"
    if v.get("ca"):
        import datetime as _dt  # noqa: PLC0415
        when = _dt.datetime.fromtimestamp(float(v["ca"]), _dt.timezone(_dt.timedelta(hours=9)))
        note += f" · 지금 시가총액 = {when:%m/%d} 에 받은 주식 수 × 지금 주가(이번 회차엔 시가총액을 다시 안 받음)"
    out.append(note)
    return out
