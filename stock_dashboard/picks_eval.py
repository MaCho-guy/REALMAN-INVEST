"""후보 성과 검증 (2026-12-08) — 후보 기록(picks_history)에 남은 종목이 그 뒤 시장보다 나았나.

사용자 12/08 "제안대로 진행해주고" — 11/13 '스크리너 기준 발전 방향' 3단계(증거로 문턱 조정)의
첫 측정. 후보 기록은 11/13 부터 날마다 쌓였는데(후보 · 관문에서 빠진 종목 · 품질 보류 · 성장
문턱 −1 · 품질 미달 표본) 한 번도 성과를 잰 적이 없었습니다.

**질문 두 개**
  1. 후보에 오른 종목이 그 뒤 시장(KODEX 200 · SPY)보다 나았나
  2. 관문에서 빠진 종목(가격 부담 높음 · 선행 EPS 하향 · 실적 추세 악화)보다 나았나 —
     관문이 제 몫을 했는지. 품질 미달 표본 · 보류와도 비교

**계산 (수집기 안에서 — 새로 받는 데이터 없음)**
  · 기록 하루 = 출발점 하나. 출발 가격 = 그 기록 시각의 종가 날짜(paper.close_date —
    한국 15:30 · 미국 06:00 KST 기준) 일봉 종가. 같은 종가 날짜로 가는 기록(주말 · 장 전)은
    마지막 것 하나만.
  · H 거래일 뒤(지수 일봉의 거래일로 셈) 종가까지의 수익률. 시장 대비 = 종목 − 같은 기간 지수.
  · 묶음 평균: 그날 묶음 안 종목을 똑같은 비중으로 평균 → 출발일들을 똑같은 비중으로 평균.
    (종목 수가 많은 날이 결과를 끌지 않게.)
  · 일봉이 없는 종목(상장 폐지 · 거래 정지)은 빼고 수를 셈(miss). 12/09 부터 수집기가 대상
    목록(지수)에서 빠진 종목의 일봉도 따로 받아 넣음(wanted) — 빠진 종목은 주가가 내려 빠진
    경우가 많아, 빼고 세면 후보가 실제보다 좋아 보임(생존 편향). 12/08 첫 결과 한국 성장형
    관측의 17% 가 이 때문에 빠져 있었음(4종목).
  · 일봉은 수집기의 조정 종가(한국 네이버 · 미국 야후) — 배당 · 분할 반영.

**읽을 때 주의 (화면에도 적음)**
  · 출발일이 하루씩 겹칩니다 — 20거래일 창 두 개가 19일을 같이 씀. 'n일' 은 독립 표본
    n개가 아니고, 실제로는 한두 구간짜리 측정에 가깝습니다.
  · 한 장세(11월 반도체 급락 · 12월 반등)만 담겼습니다. 결론이 아니라 첫 측정입니다.
  · 후보 · 빠짐은 '그날 기준' 판정이라 미리 보기 편향은 없지만, 대상 목록(지수 구성)은 그날
    목록이라 생존 편향이 조금 있습니다(목록에서 빠진 종목은 일봉이 없어 빠짐).

파일: data 브랜치 picks_eval.json (매 수집 다시 계산 — 이어받지 않음)
    {"version": 1, "made": epoch, "horizons": [5, 10, 20],
     "kr" | "us": {"bench": "069500.KS", "first": 첫 출발일, "last": 마지막 출발일,
                   "starts": 출발일 수, "bar": 지수 마지막 봉 날짜, "no_bench": 지수가 모자라 뺀 출발일 수,
                   "h": {"5": {"mature": 끝난 출발일 수, "need": 첫 결과까지 남은 거래일(0 = 있음),
                               "mkt": 시장 평균 수익률,
                               "g": {묶음: {"days", "obs", "tickers", "ret", "exc", "hit", "miss"}}}}}}
"""
from __future__ import annotations

import time

VERSION = 1
HORIZONS = (5, 10, 20)
#: 일봉에서 목표 날짜 이하 마지막 봉을 찾을 때 이만큼 넘게 떨어져 있으면 '없음' (거래 정지 등)
MAX_GAP_DAYS = 7

#: 묶음 — (키, 트랙, 화면 이름, 설명). 순서 = 화면 순서
GROUPS: tuple[tuple[str, str, str, str], ...] = (
    ("s", "stable", "후보 · 안정형", "그날 찾기 › 후보(안정형) 전부"),
    ("s3", "stable", "└ 등 3/3 충족", "안정형 후보 중 품질 · 가격 · 선행 EPS 셋 다 충족"),
    ("x", "stable", "관문에서 빠짐", "품질 통과인데 관문에 걸린 종목 전부"),
    ("x_p", "stable", "└ 가격 부담 높음", "걸린 관문에 '가격 높음' 이 있는 종목"),
    ("x_e", "stable", "└ 선행 EPS 하향", "걸린 관문에 '선행 EPS 90일 −5% 이하' 가 있는 종목"),
    ("x_t", "stable", "└ 실적 추세 악화", "걸린 관문에 '실적 추세 악화' 가 있는 종목"),
    ("qh", "stable", "품질 보류", "판정할 기준이 모자라 품질을 보류한 종목"),
    ("qs", "stable", "품질 미달 표본", "품질 미달 종목 중 늘 같은 표본(티커 crc32 % 12)"),
    ("g", "growth", "후보 · 성장형", "그날 찾기 › 후보(성장형) 전부"),
    ("gx", "growth", "성장형 관문에서 빠짐", "성장 품질 통과인데 PEG · 선행 EPS 관문에 걸린 종목"),
    ("gn", "growth", "성장 문턱 −1", "성장 품질이 문턱보다 하나 모자란 종목"),
)
NAMES = {k: name for k, _t, name, _d in GROUPS}
#: 화면 맨 위 한 줄에서 비교하는 짝 — (앞, 뒤, 글)
KEY_PAIRS = (("s", "x", "후보 − 관문에서 빠짐"), ("s", "qs", "후보 − 품질 미달 표본"),
             ("g", "gx", "성장형 후보 − 관문에서 빠짐"))


def _members(snap: dict) -> dict[str, list[str]]:
    """그날 기록(시장 하나) → {묶음 키: [티커…]}. 예전 줄(11/13 — x · qh 등 없음)도 읽힘."""
    s_rows = snap.get("s") or []
    g_rows = snap.get("g") or []
    out: dict[str, list[str]] = {
        "s": [r[0] for r in s_rows if r],
        "s3": [r[0] for r in s_rows if r and len(r) > 1 and r[1] == 3],
        "g": [r[0] for r in g_rows if r],
    }
    x = snap.get("x") or {}
    out["x"] = sorted({t for ts in x.values() for t in ts})
    for letter in ("p", "e", "t"):
        out[f"x_{letter}"] = sorted({t for why, ts in x.items() if letter in str(why) for t in ts})
    out["gx"] = sorted({t for ts in (snap.get("gx") or {}).values() for t in ts})
    for k in ("qh", "qs", "gn"):
        out[k] = list(snap.get(k) or [])
    return out


#: wanted 순서 — 후보부터 (수집기가 받는 수에 상한이 있어 중요한 묶음이 먼저)
WANT_ORDER = ("s", "g", "x", "gx", "qh", "gn", "qs")


def wanted(history: dict | None, market: str) -> list[str]:
    """후보 기록의 모든 출발일 · 묶음에 나온 티커(기록 표기, 중복 없음) — 후보 · 성장형 먼저.
    수집기가 이 중 이번 회차 일봉에 없는 종목(대상 목록에서 빠짐 등)만 따로 받습니다(12/09)."""
    seen: dict[str, None] = {}
    snaps = [snap for _cd, snap in starts(history, market)]
    for key in WANT_ORDER:
        for snap in snaps:
            for t in _members(snap).get(key) or []:
                if t and t not in seen:
                    seen[t] = None
    return list(seen)


def _at_or_before(bars: dict | None, day: str) -> tuple[int, float] | None:
    """일봉 {"date", "close"} 에서 day 이하 마지막 봉 (인덱스, 종가). MAX_GAP_DAYS 넘게 떨어지면 None."""
    if not bars or not bars.get("date") or not bars.get("close"):
        return None
    dates = [str(d)[:10] for d in bars["date"]]
    closes = list(bars["close"])
    lo, hi = 0, len(dates)
    while lo < hi:                       # dates 는 오름차순 — day 보다 큰 첫 자리
        mid = (lo + hi) // 2
        if dates[mid] <= day:
            lo = mid + 1
        else:
            hi = mid
    i = lo - 1
    while i >= 0 and not closes[i]:
        i -= 1
    if i < 0:
        return None
    import datetime as _dt  # noqa: PLC0415
    gap = (_dt.date.fromisoformat(day) - _dt.date.fromisoformat(dates[i])).days
    return (i, float(closes[i])) if gap <= MAX_GAP_DAYS else None


def starts(history: dict | None, market: str) -> list[tuple[str, dict]]:
    """[(출발 종가 날짜, 그날 기록)] — 같은 종가 날짜는 마지막 기록 하나만, 날짜순."""
    import datetime as _dt  # noqa: PLC0415

    import paper  # noqa: PLC0415

    by: dict[str, tuple[float, dict]] = {}
    for d in (history or {}).get("days") or []:
        snap = d.get(market) if isinstance(d, dict) else None
        if not isinstance(snap, dict):
            continue
        t = float(d.get("t") or 0)
        if t > 0:
            stamp = _dt.datetime.fromtimestamp(t, _dt.timezone(_dt.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")
        else:
            stamp = f"{d.get('d')} 16:00"
        cd = paper.close_date(stamp, market)
        if cd not in by or t >= by[cd][0]:
            by[cd] = (t, snap)
    return [(cd, by[cd][1]) for cd in sorted(by)]


def evaluate(history: dict | None, market: str, bars: dict, bench: dict | None,
             horizons=HORIZONS) -> dict:
    """한 시장의 결과 (파일의 "kr" · "us" 칸). bars = {티커(일봉 표기): {"date", "close"}},
    bench = 지수 일봉. 미국 티커는 기록이 BRK.B, 일봉이 BRK-B — 여기서 맞춤."""
    to_bar = (lambda t: t) if market == "kr" else (lambda t: str(t).replace(".", "-"))
    st_list = starts(history, market)
    out: dict = {"first": st_list[0][0] if st_list else "", "last": st_list[-1][0] if st_list else "",
                 "starts": len(st_list), "bar": "", "no_bench": 0, "h": {}}
    if not bench or not bench.get("date") or not bench.get("close"):
        out["skipped"] = "지수 일봉 없음"
        return out
    bdates = [str(d)[:10] for d in bench["date"]]
    bclose = [float(c) if c else 0.0 for c in bench["close"]]
    out["bar"] = bdates[-1]
    anchors = []                                 # (출발일, 지수 인덱스, 묶음)
    for cd, snap in st_list:
        got = _at_or_before(bench, cd)
        if got is None:
            out["no_bench"] += 1
            continue
        anchors.append((cd, got[0], _members(snap)))
    for h in horizons:
        groups: dict[str, dict] = {}
        mature = [(cd, i0, mem) for cd, i0, mem in anchors if i0 + h < len(bdates) and bclose[i0] and bclose[i0 + h]]
        mkt = [bclose[i0 + h] / bclose[i0] - 1 for _cd, i0, _m in mature]
        for key, _track, _name, _desc in GROUPS:
            day_ret, day_exc, hits, obs, miss, seen = [], [], 0, 0, 0, set()
            for _cd, i0, mem in mature:
                b_r = bclose[i0 + h] / bclose[i0] - 1
                rs = []
                for t in mem.get(key) or []:
                    tb = bars.get(to_bar(t))
                    a = _at_or_before(tb, bdates[i0])
                    z = _at_or_before(tb, bdates[i0 + h])
                    if a is None or z is None or z[0] <= a[0] or a[1] <= 0:
                        miss += 1
                        continue
                    rs.append(z[1] / a[1] - 1)
                    seen.add(t)
                if not rs:
                    continue
                obs += len(rs)
                hits += sum(1 for r in rs if r - b_r > 0)
                day_ret.append(sum(rs) / len(rs))
                day_exc.append(sum(rs) / len(rs) - b_r)
            if day_ret:
                groups[key] = {"days": len(day_ret), "obs": obs, "tickers": len(seen),
                               "ret": round(sum(day_ret) / len(day_ret), 5),
                               "exc": round(sum(day_exc) / len(day_exc), 5),
                               "hit": round(hits / obs, 4), "miss": miss}
        need = 0
        if not mature and anchors:
            need = max(1, anchors[0][1] + h - (len(bdates) - 1))
        out["h"][str(h)] = {"mature": len(mature), "need": need,
                            "mkt": round(sum(mkt) / len(mkt), 5) if mkt else None, "g": groups}
    return out


def build(history: dict | None, bars: dict, bench_raw: dict, *, now: float | None = None,
          markets=("kr", "us")) -> dict:
    """파일 전체. bars = {"kr": {코드: 일봉}, "us": {심볼: 일봉}}, bench_raw = {"069500.KS": 일봉, "SPY": 일봉}."""
    import paper  # noqa: PLC0415

    res = {"version": VERSION, "made": int(now if now is not None else time.time()),
           "horizons": list(HORIZONS)}
    for m in markets:
        sym = paper.BENCH.get(m)
        r = evaluate(history, m, (bars or {}).get(m) or {}, (bench_raw or {}).get(sym))
        r["bench"] = sym
        res[m] = r
    return res


def best_horizon(res_m: dict) -> str:
    """결과가 있는 가장 긴 기간 (없으면 가장 짧은 것)."""
    hs = res_m.get("h") or {}
    have = [k for k in hs if (hs[k] or {}).get("mature")]
    if have:
        return max(have, key=int)
    return min(hs, key=int) if hs else ""


def pair_gap(res_h: dict, a: str, b: str) -> float | None:
    """두 묶음의 시장 대비 차이(%p 소수) — 둘 다 있을 때만."""
    g = (res_h or {}).get("g") or {}
    if a in g and b in g:
        return g[a]["exc"] - g[b]["exc"]
    return None
