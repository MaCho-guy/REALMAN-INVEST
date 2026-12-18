"""
MU 역DCF — 현재 주가가 요구하는 FCF 성장률 역산 (공시 원문 기준, 2026-11-25 재작성 · 2026-12-18 FY2027 1분기 반영).

모델: 10년간 성장률 g + 이후 영구성장 2.5%. 이분법(bisection)으로 g 를 찾는다.

    EV = Σ(t=1..10) FCF×(1+g)^t / (1+W)^t
         + [FCF×(1+g)^10×(1+tg) / (W−tg)] / (1+W)^10
    EV = 시가총액 + 순부채   (순부채가 음수면 순현금이므로 EV < 시가총액)

입력값은 주가 하나만 문서 밖(시세)이고, 나머지는 전부 10-K / 8-K 원문이다.
2026-12-18: 주가 · 주식수 · 차입금 · 현금 · 예치금을 FY2027 1분기(2026-12-03 종료) 8-K 실적
보도자료 값으로 바꾸고, 기준 현금흐름에 "최근 4분기(FQ2-26~FQ1-27)" 를 더했다. 연간(FY) 기준
시나리오와 과거 성장률은 10-K 값 그대로다(FY2027 1분기 10-Q 는 아직 제출 전).
추정값 없음. 2026-11-05 판에 있던 FY2017~2019 FCF(웹 집계)와 컨센서스 EPS 는
업로드 문서에 없어 삭제했다.
"""

from __future__ import annotations

import json

# ── 입력값 (단위: 백만 USD, 주식수는 백만주) ─────────────────────────────────
PRICE = 859.81           # 2026-12-17 종가 (실적 발표 전 정규장 종가)
DILUTED_SHARES = 1_146   # FQ1-27 GAAP 희석 가중평균주식수
TOTAL_DEBT = 4_744       # FQ1-27 말: 유동 356 + 비유동 4,388
CASH_AND_INV = 119_133   # FQ1-27 말: 현금 62,493 + 단기투자 8,911 + 장기 유가증권 47,729
CUSTOMER_DEPOSITS = 26_551   # FQ1-27 말 비유동 고객 계약부채 (FY26 말 12,895)
TAX_PAYABLE_INCREASE = 9_820 - 648   # 비유동 미지급법인세 증가분 (Pillar Two)
TERMINAL_GROWTH = 0.025
EPS_FY26_GAAP = 74.33
EPS_FQ2_27_GUIDE = 43.50     # 비GAAP, ±1.00 (FQ1-27 실제 39.93)

# 최근 4분기(FQ2-26~FQ1-27) = FY2026 − FQ1-26 + FQ1-27
OCF_FQ1 = {2026: 8_411, 2027: 48_248}      # 1분기 영업활동현금흐름
CAPEX_FQ1 = {2026: 5_389, 2027: 13_210}    # 1분기 유형자산 취득지출

# 영업활동현금흐름, 유형자산 취득지출
OCF = {2020: 8_306, 2021: 12_468, 2022: 15_181, 2023: 1_559,
       2024: 8_507, 2025: 17_525, 2026: 89_675}
CAPEX = {2020: 8_223, 2021: 10_030, 2022: 12_067, 2023: 7_676,
         2024: 8_386, 2025: 15_857, 2026: 30_712}
REVENUE = {2020: 21_435, 2021: 27_705, 2022: 30_758, 2023: 15_540,
           2024: 25_111, 2025: 37_378, 2026: 133_188}
FCF_HISTORY = {y: OCF[y] - CAPEX[y] for y in OCF}

SOURCES = {
    "PRICE": "stockanalysis.com 일별 시세, 2026-12-17 종가 (문서 밖 입력값). 실적 발표 뒤 시간외 $802.90",
    "DILUTED_SHARES": "8-K Ex.99.1 FQ1-27 실적 보도자료(2026-12-17) — GAAP 희석 가중평균주식수 (1분기)",
    "TOTAL_DEBT": "8-K Ex.99.1 FQ1-27 재무상태표",
    "CASH_AND_INV": "8-K Ex.99.1 FQ1-27 재무상태표 (본문: 제한 현금 포함 $119.15B)",
    "CUSTOMER_DEPOSITS": "8-K Ex.99.1 FQ1-27 재무상태표 (FY26 말 값은 10-K FY2026 p.68, p.88 Note 16)",
    "OCF_CAPEX_FQ1": "8-K Ex.99.1 FQ1-27 현금흐름표 (당기 · 전년 동기 열)",
    "TAX_PAYABLE_INCREASE": "10-K FY2026 p.90 Note 18",
    "OCF_CAPEX_2024_2026": "10-K FY2026 p.70",
    "OCF_CAPEX_2022_2023": "10-K FY2024 p.63",
    "OCF_CAPEX_2020_2021": "10-K FY2022 p.58",
    "REVENUE": "10-K FY2022 p.54, FY2024 p.59, FY2026 p.67",
}

MARKET_CAP = PRICE * DILUTED_SHARES
NET_DEBT = TOTAL_DEBT - CASH_AND_INV          # 음수 = 순현금
ENTERPRISE_VALUE = MARKET_CAP + NET_DEBT


def pv_of_fcf(fcf0: float, g: float, wacc: float, years: int = 10,
              tg: float = TERMINAL_GROWTH) -> float:
    if wacc <= tg:
        raise ValueError("WACC 가 영구성장률보다 커야 합니다.")
    total = 0.0
    for t in range(1, years + 1):
        total += fcf0 * (1 + g) ** t / (1 + wacc) ** t
    terminal = fcf0 * (1 + g) ** years * (1 + tg) / (wacc - tg)
    return total + terminal / (1 + wacc) ** years


def solve_growth(target_ev: float, fcf0: float, wacc: float,
                 lo: float = -0.60, hi: float = 2.00, tol: float = 1e-9):
    if fcf0 <= 0:
        return None
    if pv_of_fcf(fcf0, lo, wacc) - target_ev > 0:
        return None
    if pv_of_fcf(fcf0, hi, wacc) - target_ev < 0:
        return None
    for _ in range(300):
        mid = (lo + hi) / 2
        val = pv_of_fcf(fcf0, mid, wacc) - target_ev
        if abs(val) < tol:
            return mid
        if val < 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def cagr(start: float, end: float, years: int):
    if start <= 0 or end <= 0 or years <= 0:
        return None
    return (end / start) ** (1 / years) - 1


latest = FCF_HISTORY[2026]
latest_ex_tax = latest - TAX_PAYABLE_INCREASE
avg3 = sum(FCF_HISTORY[y] for y in (2024, 2025, 2026)) / 3
avg5 = sum(FCF_HISTORY[y] for y in (2022, 2023, 2024, 2025, 2026)) / 5
ttm = (OCF[2026] - OCF_FQ1[2026] + OCF_FQ1[2027]) - (CAPEX[2026] - CAPEX_FQ1[2026] + CAPEX_FQ1[2027])
q1x4 = (OCF_FQ1[2027] - CAPEX_FQ1[2027]) * 4

SCENARIOS = (
    ("최근 4분기 (FQ2-26~FQ1-27)", ttm),
    ("FY2026 실적 그대로", latest),
    ("FY2026, 미납 세금 증가분 제외", latest_ex_tax),
    ("3년 평균 (FY24~26)", avg3),
    ("5년 평균 (FY22~26)", avg5),
)
WACCS = (0.08, 0.10, 0.12)


def main() -> dict:
    results = {}
    for label, fcf0 in SCENARIOS:
        results[label] = {str(int(w * 100)): solve_growth(ENTERPRISE_VALUE, fcf0, w) for w in WACCS}
    # 예치금을 부채처럼 볼 때 (순현금에서 예치금 차감)
    ev_dep = MARKET_CAP + NET_DEBT + CUSTOMER_DEPOSITS
    results_dep = {label: {str(int(w * 100)): solve_growth(ev_dep, fcf0, w) for w in WACCS}
                   for label, fcf0 in SCENARIOS}
    past = {
        "FCF FY21→26 (5년)": cagr(FCF_HISTORY[2021], FCF_HISTORY[2026], 5),
        "FCF FY21→25 (4년, FY26 제외)": cagr(FCF_HISTORY[2021], FCF_HISTORY[2025], 4),
        "FCF FY20→26 (6년)": cagr(FCF_HISTORY[2020], FCF_HISTORY[2026], 6),
        "매출 FY21→26 (5년)": cagr(REVENUE[2021], REVENUE[2026], 5),
        "매출 FY21→25 (4년, FY26 제외)": cagr(REVENUE[2021], REVENUE[2025], 4),
        "매출 FY20→26 (6년)": cagr(REVENUE[2020], REVENUE[2026], 6),
    }
    payload = {
        "price": PRICE, "shares_m": DILUTED_SHARES,
        "market_cap_m": round(MARKET_CAP), "net_debt_m": NET_DEBT,
        "ev_m": round(ENTERPRISE_VALUE), "ev_dep_m": round(ev_dep),
        "fcf_history": FCF_HISTORY,
        "fcf": {"ttm": ttm, "q1x4": q1x4, "latest": latest, "latest_ex_tax": latest_ex_tax,
                "avg3": round(avg3, 1), "avg5": round(avg5, 1)},
        "deviation_pct": round((latest / avg3 - 1) * 100, 1),
        "required_growth": results, "required_growth_dep": results_dep,
        "past_cagr": past,
        "multiples": {
            "ev_fcf26": ENTERPRISE_VALUE / latest,
            "ev_fcf26_ex_tax": ENTERPRISE_VALUE / latest_ex_tax,
            "ev_fcf_avg3": ENTERPRISE_VALUE / avg3,
            "ev_fcf_avg5": ENTERPRISE_VALUE / avg5,
            "pe_fy26": PRICE / EPS_FY26_GAAP,
            "ev_fcf_ttm": ENTERPRISE_VALUE / ttm,
            "pe_fq2_27_guide_x4": PRICE / (EPS_FQ2_27_GUIDE * 4),
            "q1x4_required_10": solve_growth(ENTERPRISE_VALUE, q1x4, 0.10),
            "shares_1120_ttm_10": solve_growth(PRICE * 1_120 + NET_DEBT, ttm, 0.10),
        },
        "sources": SOURCES,
    }
    return payload


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=2))
