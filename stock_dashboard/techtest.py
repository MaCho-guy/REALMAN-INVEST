"""차트 전략 백테스트 (2026-11-13) — 가격 · 거래량만 쓰므로 과거 1년 일봉으로 바로 돌려 봅니다.

사용자 아이디어(11/13 15:17): "거래량이 점차 커지는 종목인데 CCI 과매도 구간 탈출 시도 및
−DMI 30 아래로 진입 → 그쯤 매수해서 CCI 과매수 구간 및 −DMI 10 이하로 갈 때까지 보유 →
매도는 CCI 과매수 꺼지고 −DMI 다시 상승하려고 할 때". 거래량은 OBV 로(15:25).

규칙 (지표 정의는 chart_signals 와 같음 — CCI(13), DMI(14)):
  매수  ① CCI '과매도 탈출 시도'(−100 아래에서 전일보다 오름) 또는 '과매도 탈출'(최근 3봉
        안에 −100 위로, 아직 0 아래)  ② −DI 가 최근 3봉 안에 30 을 아래로 지남
        ③ 거래량: OBV 가 10일 평균 위 · 5일 전보다 높음 (변형 A_vol 은 5일 ÷ 20일 거래량
        ≥ 1.2배 · 5일 평균 3일 연속 증가)  — 셋 다 맞는 날 종가
  대기  보유 중 CCI ≥ +100 그리고 −DI ≤ ARM(10)
  매도  대기 뒤 CCI 가 +100 아래로 · −DI 가 전일보다 오름 — 그날 종가
  안전  손절 −8%(종가) · 매수 후 20봉 안에 대기 못 가면 정리 · 최대 40봉
  비용  왕복 0.25% 차감
변형:
  A      위 규칙 (OBV)
  A_vol  거래량을 OBV 대신 거래량 배수로 (비교용)
  A15    대기 조건 −DI ≤ 15 (10 은 드물 수 있어 비교)
  A5     대기 조건을 '같은 날' 대신 '최근 5봉 안에 CCI ≥ +100 · −DI ≤ 10 이 각각 한 번씩'으로
  B      A + ADX 꺾임(최근 3봉 전보다 낮음 — 하락 추세의 힘이 빠지는 중)
  S      A + 스토캐스틱 슬로우(12,5,5 — 화면과 같음) 확인: 최근 3봉 안에 %K 가 %D 를 위로
         지나고, 최근 5봉 안에 %K 가 30 이하였음 (11/13 17:02 사용자 "평균이 안 좋으면 슬로우
         스토캐스틱을 같이 쓰면?")
  S_vol  S 의 거래량 조건을 OBV 대신 거래량 배수로 (A_vol 이 한국에서 나았음)
  SX     S 로 사고, 청산도 스토캐스틱으로 — 보유 중 %K ≥ 80 이면 대기, 대기 뒤 %K 가 %D 를
         아래로 지나면 매도 (CCI · −DI 대기 · 매도 대신). 안전장치는 같음
  C      B + 펀더멘털 필터(품질 통과 · 보류, 선행 EPS 90일 −5% 초과) — **오늘의 재무로
         과거 신호를 거르므로 미리 보기 편향이 있음** (참고용)
비교  '시장' = 같은 날짜들의 후보 전체 동일 비중 평균(일별 수익률 평균을 누적) — 지수
      대신 후보 전체를 씀(같은 종목군 안에서 신호가 나은지 보려고).
한계  1년치 일봉(앞 30봉은 지표 준비) → 실제 검증 약 10개월 · 한 장세에 쏠릴 수 있음.

타이밍 꼬리표 단독 (timing(), 11/13 저녁 — '스크리너 기준 발전 방향' 1단계, 사용자 승인)
  후보 순서 2순위로 쓰는 '타이밍'(chart_signals.is_os_entry — CCI 나 스토캐스틱이 최근 3봉
  안에 기준선 아래로 + 종목의 쪽이 과매도)이 **처음 뜬 날** 종가에 사서 20 · 60봉 뒤 종가와
  비교. 손절 · 매도 규칙 없음. 기준 = 같은 종목군의 '아무 날이나 샀을 때' 20 · 60봉 평균
  (차이가 플러스여야 꼬리표가 순서에 쓸 근거가 됨). 판정은 화면과 같은 함수(zone_state ·
  ChartRow.side · is_os_entry)에 그날까지의 값만 넣어 다시 셉니다 — 지표가 최근 20봉
  남짓만 쓰므로 30봉부터 판정(화면은 일목 · 120일선 때문에 120봉을 요구하지만 꼬리표
  자체와는 무관). 같은 날 여러 종목이 몰리면(급락일) 사례 수보다 실제 표본이 적습니다 —
  사례가 나온 날 수를 같이 적습니다.

시장 전체 과매도 비율 (breadth(), 12/09 — 사용자 승인 "제안대로 진행해줘")
  질문: 지수 구성 종목 가운데 '과매도 쪽'(ChartRow.side == "os", 화면 차트 조건과 같은 판정)
  비율이 높았던 날 뒤에 시장이 더 올랐나. 지난 1년 날마다 비율을 다시 세고(그날까지의 값만),
  비율이 높은 날(상위 25%) · 보통 · 낮은 날(하위 25%)로 나눠 20 · 60거래일 뒤 지수 수익률을
  비교합니다. 지수 = 시장 지수 일봉(KODEX 200 · SPY)이 기간을 덮으면 그것, 아니면 후보 전체
  동일 비중 지수(_ew_index). 비율이 높은 날은 며칠씩 붙어 나오고 20 · 60일 창이 서로 겹치므로
  날 수와 함께 '겹치지 않는 창' 수(apart — 앞에서부터 N거래일 이상 떨어진 날만 셈)를 적습니다
  — 독립 표본은 그 수에 가깝습니다. 종목 판정 · 순서에는 쓰지 않습니다.

등락비율 ADR 20일 (adr(), 12/10 — 사용자 승인 "그렇게 해줄래")
  질문: 지금 시장 전체가 과매도(침체)인가 — 흔히 보는 ADR(오른 종목 수 ÷ 내린 종목 수, 20일 합)
  이 75% 이하면 과매도 · 120% 이상이면 과열이라는 선이 지난 1년에 맞았나. 위 과매도 비율과
  같은 방식(같은 지수 · 겹치지 않는 창)으로 그 뒤 20 · 60거래일 지수 수익률을 견줍니다.
  대상이 지수 구성 종목이라 거래소 전체 ADR 과 값이 다릅니다. 판정 · 순서에는 쓰지 않습니다.
"""
from __future__ import annotations

import chart_signals as cs

COST = 0.0025
STOP = 0.08
ARM_WAIT = 20
MAX_HOLD = 40
WARMUP = 30
VARIANTS = ("A", "A_vol", "A15", "A5", "B", "C", "S", "S_vol", "SX")
LABELS = {"A": "A · OBV (기본)", "A_vol": "A · 거래량 배수", "A15": "A · 대기 −DI 15", "A5": "A · 대기 5봉 창",
          "B": "B · A + ADX 꺾임", "C": "C · B + 펀더멘털(참고)",
          "S": "S · A + 스토캐스틱 슬로우", "S_vol": "S · 거래량 배수 + 스토캐스틱",
          "SX": "SX · S + 스토캐스틱 청산"}


def _obv(close, vol):
    out = [0.0]
    for i in range(1, len(close)):
        v = vol[i] or 0.0
        out.append(out[-1] + (v if close[i] > close[i - 1] else -v if close[i] < close[i - 1] else 0.0))
    return out


def indicators(bars: dict) -> dict | None:
    h, l, c = bars.get("high") or [], bars.get("low") or [], bars.get("close") or []
    v = bars.get("volume") or []
    n = len(c)
    if n < WARMUP + 10 or len(h) != n or len(l) != n:
        return None
    if any(x is None for x in c[-n:]) or any(x is None for x in h) or any(x is None for x in l):
        return None
    v = (list(v) + [0.0] * n)[:n]
    pdi, mdi, adx = cs.dmi(h, l, c)
    sk, sd = cs.stoch_slow(h, l, c)
    up, lo = cs.bollinger_series(c)
    pb = [None if u is None or u == d else (x - d) / (u - d) for x, u, d in zip(c, up, lo)]
    return {"c": c, "cci": cs.cci_series(h, l, c), "pdi": pdi, "mdi": mdi, "adx": adx,
            "sk": sk, "sd": sd, "pb": pb,
            "obv": _obv(c, v), "vol": [x or 0.0 for x in v],
            "date": (bars.get("date") or [""] * n)[:n], "n": n}


def _ok(*xs):
    return all(x is not None for x in xs)


def _cci_escape(cci, i):
    cur, prev = cci[i], cci[i - 1]
    if not _ok(cur, prev):
        return False
    if cur <= cs.CCI_OVERSOLD and cur > prev:
        return True                                   # 과매도 탈출 시도
    if cs.CCI_OVERSOLD < cur < 0:                     # 과매도 탈출 (최근 3봉 안에 −100 위로)
        for j in range(max(1, i - 2), i + 1):
            if _ok(cci[j], cci[j - 1]) and cci[j - 1] <= cs.CCI_OVERSOLD < cci[j]:
                return True
    return False


def _mdi_cross30(mdi, i):
    for j in range(max(1, i - 2), i + 1):
        if _ok(mdi[j], mdi[j - 1]) and mdi[j - 1] >= 30.0 > mdi[j]:
            return True
    return False


def _obv_up(ind, i):
    o = ind["obv"]
    if i < 10:
        return False
    return o[i] > sum(o[i - 9:i + 1]) / 10.0 and o[i] > o[i - 5]


def _vol_up(ind, i):
    v = ind["vol"]
    if i < 22:
        return False
    a5 = [sum(v[k - 4:k + 1]) / 5.0 for k in (i - 2, i - 1, i)]
    a20 = sum(v[i - 19:i + 1]) / 20.0
    return a20 > 0 and a5[-1] / a20 >= 1.2 and a5[0] < a5[1] < a5[2]


def _stoch_up(ind, i):
    """슬로우 스토캐스틱 — 최근 3봉 안에 %K 가 %D 를 위로 지남 · 최근 5봉 안에 %K ≤ 과매도(30)."""
    k, d = ind.get("sk") or [], ind.get("sd") or []
    if i < 5 or len(k) <= i:
        return False
    cross = any(_ok(k[j], d[j], k[j - 1], d[j - 1]) and k[j - 1] <= d[j - 1] and k[j] > d[j]
                for j in range(i - 2, i + 1))
    low = any(k[j] is not None and k[j] <= cs.STOCH_OVERSOLD for j in range(i - 4, i + 1))
    return cross and low


def entry(ind: dict, i: int, variant: str) -> bool:
    if not (_cci_escape(ind["cci"], i) and _mdi_cross30(ind["mdi"], i)):
        return False
    if not (_vol_up(ind, i) if variant in ("A_vol", "S_vol") else _obv_up(ind, i)):
        return False
    if variant in ("S", "S_vol", "SX") and not _stoch_up(ind, i):
        return False
    if variant in ("B", "C"):
        a = ind["adx"]
        if not (i >= 3 and _ok(a[i], a[i - 3]) and a[i] < a[i - 3]):
            return False
    return True


def _armed(cci, mdi, k, lvl, win):
    """대기 — 최근 win 봉 안에 CCI ≥ +100 한 번 · −DI ≤ lvl 한 번 (win=1 이면 같은 날)."""
    lo = max(0, k - win + 1)
    return (any(x is not None and x >= cs.CCI_OVERBOUGHT for x in cci[lo:k + 1])
            and any(x is not None and x <= lvl for x in mdi[lo:k + 1]))


def trades(ind: dict, variant: str) -> list[dict]:
    """한 종목의 거래 목록 — {i0, i1, p0, p1, why, open}."""
    arm_lvl = 15.0 if variant == "A15" else 10.0
    c, cci, mdi, n = ind["c"], ind["cci"], ind["mdi"], ind["n"]
    out, i = [], WARMUP
    while i < n:
        if not entry(ind, i, variant):
            i += 1
            continue
        p0, armed, k, why = c[i], False, i + 1, ""
        while k < n:
            if c[k] <= p0 * (1 - STOP):
                why = "손절 −8%"
                break
            if variant == "SX":                   # 스토캐스틱 청산
                sk_, sd_ = ind["sk"], ind["sd"]
                if not armed and sk_[k] is not None and sk_[k] >= cs.STOCH_OVERBOUGHT:
                    armed = True
                elif armed and _ok(sk_[k], sd_[k], sk_[k - 1], sd_[k - 1]) \
                        and sk_[k - 1] >= sd_[k - 1] and sk_[k] < sd_[k]:
                    why = "매도 신호"
                    break
            elif not armed and _armed(cci, mdi, k, arm_lvl, 5 if variant == "A5" else 1):
                armed = True
            elif armed and _ok(cci[k], mdi[k], mdi[k - 1]) and cci[k] < cs.CCI_OVERBOUGHT \
                    and mdi[k] > mdi[k - 1]:
                why = "매도 신호"
                break
            if not armed and k - i >= ARM_WAIT:
                why = "대기 못 감 (20봉)"
                break
            if k - i >= MAX_HOLD:
                why = "기간 만료 (40봉)"
                break
            k += 1
        if k >= n:
            out.append({"i0": i, "i1": n - 1, "p0": p0, "p1": c[-1], "why": "보유 중", "open": True})
            break
        out.append({"i0": i, "i1": k, "p0": p0, "p1": c[k], "why": why, "open": False})
        i = k + 1
    return out


def _ew_index(inds: dict) -> dict:
    """{날짜: 누적 지수} — 후보 전체 일별 수익률 평균을 누적 (동일 비중 시장)."""
    by_day: dict[str, list[float]] = {}
    for ind in inds.values():
        c, d = ind["c"], ind["date"]
        for i in range(1, ind["n"]):
            if d[i] and c[i - 1]:
                by_day.setdefault(d[i], []).append(c[i] / c[i - 1] - 1.0)
    idx, lvl = {}, 1.0
    for day in sorted(by_day):
        r = by_day[day]
        lvl *= 1.0 + sum(r) / len(r)
        idx[day] = lvl
    return idx


#: 타이밍 꼬리표 단독 — 몇 봉 뒤 종가와 비교하나
TIMING_H = (20, 60)


def _bb_state(p):
    """볼린저 %B → (상태, 쪽) — chart_signals.bollinger 와 같은 경계 (수축은 쪽이 없어 생략)."""
    if p is None:
        return "", ""
    if p < 0:
        return "하단 이탈", "os"
    if p > 1:
        return "상단 돌파", "ob"
    if p <= cs.BB_NEAR:
        return "하단 근접", "os"
    if p >= 1 - cs.BB_NEAR:
        return "상단 근접", "ob"
    return "", ""


def _se(ind: dict, i: int) -> tuple[str, bool]:
    """i 번째 봉의 (종목의 쪽, 과매도 진입 여부) — 화면과 같은 함수에 그날까지의 값만 넣음.

    타이밍(tag)과 과매도 비율(side_at)이 같은 봉을 두 번 세지 않게 ind 안에 기억합니다.
    """
    memo = ind.setdefault("_se", {})
    got = memo.get(i)
    if got is not None:
        return got
    lo = max(0, i - 5)                       # zone_state 는 마지막 4봉만 봄 (최근 3봉 교차)
    cc, sk = ind["cci"][lo:i + 1], ind["sk"][lo:i + 1]
    states, sides = {}, {}
    states["cci"], sides["cci"] = cs.zone_state(cc, cc, cs.CCI_OVERSOLD, cs.CCI_OVERBOUGHT,
                                                cs.CCI_NEAR, cs.CCI_MID, cs.CCI_NEAR_LOW)
    states["stoch"], sides["stoch"] = cs.zone_state(sk, sk, cs.STOCH_OVERSOLD,
                                                    cs.STOCH_OVERBOUGHT, cs.STOCH_NEAR,
                                                    cs.STOCH_MID, cs.STOCH_NEAR_LOW)
    states["bb"], sides["bb"] = _bb_state(ind["pb"][i])
    row = cs.ChartRow("", bars=cs.MIN_BARS, price=ind["c"][i], cci=ind["cci"][i],
                      stoch_k=ind["sk"][i], states=states, sides=sides)
    memo[i] = got = (row.side, cs.is_os_entry(row))
    return got


def tag(ind: dict, i: int) -> bool:
    """i 번째 봉에서 화면의 '타이밍' 꼬리표(과매도 진입)가 붙는가 — 그날까지의 값만 씀."""
    return _se(ind, i)[1]


def side_at(ind: dict, i: int) -> str:
    """i 번째 봉에서 종목의 쪽 — 'os' 과매도 / 'ob' 과매수 / 'mixed' / '' (화면 ChartRow.side)."""
    return _se(ind, i)[0]


def timing(inds: dict, allowed: set | None = None) -> dict:
    """타이밍 꼬리표 단독 — {"all" | "qual": {"20": {...}, "60": {...}}}.

    각 칸: n(사례) · days(사례가 나온 날 수) · win(오른 비율) · avg · med · base(같은 종목군
    아무 날이나 샀을 때 평균) · diff(avg − base). qual = 오늘 기준 품질 통과 · 보류 ·
    선행 EPS 90일 −5% 초과(변형 C 와 같은 집합 — 미리 보기 편향, 참고용).
    """
    groups = ("all", "qual")
    ev = {g: {h: [] for h in TIMING_H} for g in groups}
    evd = {g: {h: set() for h in TIMING_H} for g in groups}
    base = {g: {h: [0.0, 0] for h in TIMING_H} for g in groups}
    for s, ind in inds.items():
        c, n, dates = ind["c"], ind["n"], ind["date"]
        mine = ["all"] + (["qual"] if allowed is not None and s in allowed else [])
        prev = tag(ind, WARMUP - 1)
        for i in range(WARMUP, n):
            cur = tag(ind, i)
            fresh = cur and not prev
            prev = cur
            for h in TIMING_H:
                if i + h >= n or not c[i]:
                    continue
                r = c[i + h] / c[i] - 1.0
                for g in mine:
                    base[g][h][0] += r
                    base[g][h][1] += 1
                    if fresh:
                        ev[g][h].append(r)
                        evd[g][h].add(dates[i])
    out: dict = {}
    for g in groups:
        out[g] = {}
        for h in TIMING_H:
            rs = sorted(ev[g][h])
            b = base[g][h][0] / base[g][h][1] if base[g][h][1] else None
            avg = sum(rs) / len(rs) if rs else None
            out[g][str(h)] = {
                "n": len(rs), "days": len(evd[g][h]),
                "win": round(sum(1 for r in rs if r > 0) / len(rs), 3) if rs else None,
                "avg": None if avg is None else round(avg, 4),
                "med": round(rs[len(rs) // 2], 4) if rs else None,
                "base": None if b is None else round(b, 4),
                "diff": None if avg is None or b is None else round(avg - b, 4)}
    return out


#: 시장 전체 과매도 비율 — 몇 거래일 뒤 지수와 비교하나
BREADTH_H = (20, 60)
#: 그날 판정된 종목이 전체의 이 비율 이상일 때만 '그날의 비율' 로 침 (상장 초기 · 빠진 봉)
BREADTH_MIN_SHARE = 0.5
#: 높은 날 · 낮은 날 = 비율 분포의 위 · 아래 이만큼
BREADTH_Q = 0.25
#: 비율을 잰 날이 이보다 적으면 결과를 내지 않음
BREADTH_MIN_DAYS = 60
#: 시장 지수 일봉이 비율을 잰 날의 이만큼을 덮어야 지수로 씀 (모자라면 동일 비중 지수)
BREADTH_INDEX_COVER = 0.9


def _bucket_stats(rs: list, apart: int) -> dict:
    rs = sorted(rs)
    return {"n": len(rs), "apart": apart,
            "avg": round(sum(rs) / len(rs), 4) if rs else None,
            "med": round(rs[len(rs) // 2], 4) if rs else None,
            "win": round(sum(1 for r in rs if r > 0) / len(rs), 3) if rs else None}


def _index_series(inds: dict, days: list, market: dict | None, market_name: str) -> tuple[dict, str]:
    """비교할 지수 {날짜: 값} 과 이름 — 시장 지수 일봉이 days 의 BREADTH_INDEX_COVER 이상을
    덮으면 그것, 아니면 후보 전체 동일 비중("ew")."""
    if market and market.get("close") and market.get("date"):
        m = {d: c for d, c in zip(market["date"], market["close"]) if d and c}
        if sum(1 for d in days if d in m) >= BREADTH_INDEX_COVER * len(days):
            return m, (market_name or "index")
    return _ew_index(inds), "ew"


def _fwd_cells(days: list, bucket_of: dict, series: dict, horizons,
               keys: tuple = ("hi", "mid", "lo")) -> dict:
    """구간별 N거래일 뒤 지수 수익률 — {"20": {all · 구간: {n, apart, avg, med, win}}, …}.

    apart = 겹치지 않는 창 수(앞에서부터 N거래일 이상 떨어진 날만 셈). 과매도 비율(breadth)과
    등락비율(adr)이 같이 씁니다."""
    mdays = sorted(series)
    pos = {d: j for j, d in enumerate(mdays)}
    out = {}
    for h in horizons:
        got = {k: [] for k in ("all",) + tuple(keys)}
        apart = {k: 0 for k in got}
        seen: dict[str, int] = {}
        for d in days:
            j = pos.get(d)
            if j is None or j + h >= len(mdays) or not series[d]:
                continue
            r = series[mdays[j + h]] / series[d] - 1.0
            for k in ("all", bucket_of[d]):
                got[k].append(r)
                if k not in seen or j - seen[k] >= h:      # 앞 창과 안 겹치는 날만 셈
                    apart[k] += 1
                    seen[k] = j
        out[str(h)] = {k: _bucket_stats(got[k], apart[k]) for k in got}
    return out


def breadth(inds: dict, market: dict | None = None, market_name: str = "") -> dict:
    """시장 전체 과매도 쪽 비율과 그 뒤 지수 수익률 (12/09).

    market = 시장 지수 일봉 {"date": [...], "close": [...]} (종목 일봉과 같은 날짜 형식).
    반환: {n_syms, mkt, from, to, days, cuts: [낮은 날 ≤, 높은 날 ≥], dist: [천분율 오름차순],
           now: {d, os, n, r, above(이보다 높았던 날의 비율), b(hi|mid|lo)},
           h: {"20": {all, hi, mid, lo: {n, apart(겹치지 않는 창 수), avg, med, win},
                      diff(hi.avg − all.avg)}, "60": …}}
    비율을 잰 날이 BREADTH_MIN_DAYS 보다 적으면 {} (화면은 '다음 수집부터').
    """
    cnt: dict[str, list[int]] = {}
    for ind in inds.values():
        dates = ind["date"]
        for i in range(WARMUP, ind["n"]):
            d = dates[i]
            if not d:
                continue
            c = cnt.setdefault(d, [0, 0])
            c[0] += 1
            c[1] += side_at(ind, i) == "os"
    need = max(1.0, len(inds) * BREADTH_MIN_SHARE)
    days = sorted(d for d, (n, _o) in cnt.items() if n >= need)
    if len(days) < BREADTH_MIN_DAYS:
        return {}
    ratio = {d: cnt[d][1] / cnt[d][0] for d in days}
    series, name = _index_series(inds, days, market, market_name)
    vals = sorted(ratio.values())
    lo_cut = vals[int((len(vals) - 1) * BREADTH_Q)]
    hi_cut = vals[-1 - int((len(vals) - 1) * BREADTH_Q)]

    def bucket(r: float) -> str:
        if hi_cut > lo_cut and r >= hi_cut:
            return "hi"
        if hi_cut > lo_cut and r <= lo_cut:
            return "lo"
        return "mid"

    out_h = _fwd_cells(days, {d: bucket(ratio[d]) for d in days}, series, BREADTH_H)
    for cell in out_h.values():
        a, hi = cell["all"]["avg"], cell["hi"]["avg"]
        cell["diff"] = None if a is None or hi is None else round(hi - a, 4)
    end = days[-1]
    r_now = ratio[end]
    return {"n_syms": len(inds), "mkt": name, "from": days[0], "to": end, "days": len(days),
            "cuts": [round(lo_cut, 4), round(hi_cut, 4)],
            # 비율 분포(천분율 · 오름차순) — 화면이 자기가 센 비율의 위치를 같은 분포에서 읽게
            "dist": [round(v * 1000) for v in vals],
            "now": {"d": end, "os": cnt[end][1], "n": cnt[end][0], "r": round(r_now, 4),
                    "above": round(sum(1 for v in vals if v > r_now) / len(vals), 3),
                    "b": bucket(r_now)},
            "h": out_h}


#: 등락비율(ADR) — 며칠 치를 합치나 · 흔히 쓰는 과매도(침체) · 과열 선(%)
ADR_WIN = 20
ADR_LOW = 75.0
ADR_HIGH = 120.0


def adr(inds: dict, market: dict | None = None, market_name: str = "") -> dict:
    """등락비율 ADR(20일)과 그 뒤 지수 수익률 (12/10 — 사용자 승인 "그렇게 해줄래").

    ADR = 최근 ADR_WIN 거래일의 (오른 종목 수 합 ÷ 내린 종목 수 합) × 100. 오름 · 내림은 종목의
    바로 앞 봉 종가와 비교(보합은 어느 쪽에도 안 셈). **대상은 지수 구성 종목**(한국 350 · 미국
    516)이라 거래소 전체 종목으로 세는 ADR 과 값이 다릅니다. 흔히 ADR_LOW(75%) 이하를 과매도
    (침체), ADR_HIGH(120%) 이상을 과열로 보는데 — 그 선이 지난 1년에 맞았는지 20 · 60거래일 뒤
    지수 수익률로 견줍니다(지수 · 겹치지 않는 창은 breadth 와 같은 규칙). 판정 · 순서에는 안 씀.
    반환: {n_syms, mkt, win, cuts: [75, 120], from, to, days, stat: {min, med, max},
           now: {d, adr, up, dn(오늘 오른 · 내린 종목 수), n, below(이보다 낮았던 날의 비율), b(lo|mid|hi)},
           h: {"20": {all, lo, mid, hi: {n, apart, avg, med, win}, dlo(lo − all), dhi(hi − all)}, "60": …}}
    ADR 을 낸 날이 BREADTH_MIN_DAYS 보다 적으면 {}.
    """
    cnt: dict[str, list[int]] = {}
    for ind in inds.values():
        c, dates = ind["c"], ind["date"]
        for i in range(1, ind["n"]):
            d = dates[i]
            if not d or not c[i - 1] or c[i] is None:
                continue
            x = cnt.setdefault(d, [0, 0, 0])
            x[2] += 1
            if c[i] > c[i - 1]:
                x[0] += 1
            elif c[i] < c[i - 1]:
                x[1] += 1
    need = max(1.0, len(inds) * BREADTH_MIN_SHARE)
    all_days = sorted(d for d, x in cnt.items() if x[2] >= need)
    val: dict[str, float] = {}
    for k in range(ADR_WIN - 1, len(all_days)):
        w = all_days[k - ADR_WIN + 1:k + 1]
        up, dn = sum(cnt[d][0] for d in w), sum(cnt[d][1] for d in w)
        if dn > 0:
            val[all_days[k]] = 100.0 * up / dn
    days = sorted(val)
    if len(days) < BREADTH_MIN_DAYS:
        return {}

    def bucket(v: float) -> str:
        return "lo" if v <= ADR_LOW else ("hi" if v >= ADR_HIGH else "mid")

    series, name = _index_series(inds, days, market, market_name)
    out_h = _fwd_cells(days, {d: bucket(val[d]) for d in days}, series, BREADTH_H)
    for cell in out_h.values():
        a = cell["all"]["avg"]
        for key, k in (("dlo", "lo"), ("dhi", "hi")):
            b = cell[k]["avg"]
            cell[key] = None if a is None or b is None else round(b - a, 4)
    vals = sorted(val.values())
    end = days[-1]
    now = val[end]
    return {"n_syms": len(inds), "mkt": name, "win": ADR_WIN, "cuts": [ADR_LOW, ADR_HIGH],
            "from": days[0], "to": end, "days": len(days),
            "stat": {"min": round(vals[0], 1), "med": round(vals[len(vals) // 2], 1),
                     "max": round(vals[-1], 1)},
            "now": {"d": end, "adr": round(now, 1), "up": cnt[end][0], "dn": cnt[end][1],
                    "n": cnt[end][2],
                    "below": round(sum(1 for v in vals if v < now) / len(vals), 3),
                    "b": bucket(now)},
            "h": out_h}


def run(bars_by_sym: dict, names: dict | None = None, allowed: set | None = None, *,
        market: dict | None = None, market_name: str = "") -> dict:
    """시장 하나 — {variants: {이름: 요약}, signals: {A: [...], C: [...]}, window}."""
    names = names or {}
    inds = {s: x for s, x in ((s, indicators(b)) for s, b in bars_by_sym.items()) if x}
    idx = _ew_index(inds)
    out = {"n_syms": len(inds), "variants": {}, "signals": {}}
    days = sorted(idx)
    if days:
        out["window"] = {"from": days[min(WARMUP, len(days) - 1)], "to": days[-1]}
    for var in VARIANTS:
        rows = []
        for s, ind in inds.items():
            if var == "C" and (allowed is None or s not in allowed):
                continue
            for t in trades(ind, var):
                d0, d1 = ind["date"][t["i0"]], ind["date"][t["i1"]]
                r = t["p1"] / t["p0"] - 1.0 - (0.0 if t["open"] else COST)
                b = (idx[d1] / idx[d0] - 1.0) if d0 in idx and d1 in idx else None
                rows.append({"s": s, "n": names.get(s, s), "d0": d0, "d1": d1,
                             "p0": round(t["p0"], 4), "p1": round(t["p1"], 4), "r": round(r, 4),
                             "b": None if b is None else round(b, 4), "hold": t["i1"] - t["i0"],
                             "why": t["why"], "open": int(t["open"])})
        closed = [x for x in rows if not x["open"]]
        rs = sorted(x["r"] for x in closed)
        ex = [x["r"] - x["b"] for x in closed if x["b"] is not None]
        whys: dict[str, int] = {}
        for x in closed:
            whys[x["why"]] = whys.get(x["why"], 0) + 1
        out["variants"][var] = {
            "trades": len(closed), "open": len(rows) - len(closed),
            "win": round(sum(1 for r in rs if r > 0) / len(rs), 3) if rs else None,
            "avg": round(sum(rs) / len(rs), 4) if rs else None,
            "med": rs[len(rs) // 2] if rs else None,
            "best": rs[-1] if rs else None, "worst": rs[0] if rs else None,
            "excess": round(sum(ex) / len(ex), 4) if ex else None,
            "hold": round(sum(x["hold"] for x in closed) / len(closed), 1) if closed else None,
            "why": whys,
            "recent": sorted(rows, key=lambda x: x["d0"])[-15:],
        }
        if var in ("A", "C", "S"):
            sig = []
            for s, ind in inds.items():
                if var == "C" and (allowed is None or s not in allowed):
                    continue
                if entry(ind, ind["n"] - 1, var):
                    sig.append({"s": s, "n": names.get(s, s), "p": ind["c"][-1],
                                "d": ind["date"][-1]})
            out["signals"][var] = sig
    out["timing"] = timing(inds, allowed)
    try:
        out["breadth"] = breadth(inds, market, market_name)
    except Exception:  # noqa: BLE001 - 새 계산이 실패해도 백테스트 결과는 그대로
        out["breadth"] = {}
    try:
        out["adr"] = adr(inds, market, market_name)
    except Exception:  # noqa: BLE001
        out["adr"] = {}
    return out
