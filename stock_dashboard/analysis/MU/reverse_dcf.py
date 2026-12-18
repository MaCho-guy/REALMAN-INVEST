"""
MU 역DCF — 현재 주가가 요구하는 FCF 성장률 역산 (공시 원문 기준, 2026-11-25 재작성).

모델: 10년간 성장률 g + 이후 영구성장 2.5%. 이분법(bisection)으로 g 를 찾는다.

    EV = Σ(t=1..10) FCF×(1+g)^t / (1+W)^t
         + [FCF×(1+g)^10×(1+tg) / (W−tg)] / (1+W)^10
    EV = 시가총액 + 순부채   (순부채가 음수면 순현금이므로 EV < 시가총액)

입력값은 주가 하나만 문서 밖(시세)이고, 나머지는 전부 10-K / 8-K 원문이다.
추정값 없음. 2026-11-05 판에 있던 FY2017~2019 FCF(웹 집계)와 컨센서스 EPS 는
업로드 문서에 없어 삭제했다.
"""

from __future__ import annotations

import json

# ── 입력값 (단위: 백만 USD, 주식수는 백만주) ─────────────────────────────────
PRICE = 629.79           # 2026-11-24 종가
DILUTED_SHARES = 1_147   # FQ4-26 희석 가중평균주식수
TOTAL_DEBT = 5_179       # FY26 말: 유동 491 + 비유동 4,688
CASH_AND_INV = 73_453    # FY26 말: 현금 38,364 + 단기투자 5,070 + 장기 유가증권 30,019
CUSTOMER_DEPOSITS = 12_895   # 비유동 고객 계약부채 (2029~2031 반환 예정)
TAX_PAYABLE_INCREASE = 9_820 - 648   # 비유동 미지급법인세 증가분 (Pillar Two)
TERMINAL_GROWTH = 0.025
EPS_FY26_GAAP = 74.33
EPS_FQ1_27_GUIDE = 38.15     # 비GAAP, ±1.00

# 영업활동현금흐름, 유형자산 취득지출
OCF = {2020: 8_306, 2021: 12_468, 2022: 15_181, 2023: 1_559,
       2024: 8_507, 2025: 17_525, 2026: 89_675}
CAPEX = {2020: 8_223, 2021: 10_030, 2022: 12_067, 2023: 7_676,
         2024: 8_386, 2025: 15_857, 2026: 30_712}
REVENUE = {2020: 21_435, 2021: 27_705, 2022: 30_758, 2023: 15_540,
           2024: 25_111, 2025: 37_378, 2026: 133_188}
FCF_HISTORY = {y: OCF[y] - CAPEX[y] for y in OCF}

SOURCES = {
    "PRICE": "stockanalysis.com · Yahoo Finance, 2026-11-24 종가 (문서 밖 입력값)",
    "DILUTED_SHARES": "8-K Ex.99.1 FQ4-26 실적 보도자료 — GAAP 희석 가중평균주식수 (4분기)",
    "TOTAL_DEBT": "10-K FY2026 p.68, p.77 Note 9",
    "CASH_AND_INV": "10-K FY2026 p.68 (p.59: $73.45B)",
    "CUSTOMER_DEPOSITS": "10-K FY2026 p.68, p.88 Note 16",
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

SCENARIOS = (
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
        "fcf": {"latest": latest, "latest_ex_tax": latest_ex_tax,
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
            "pe_fq1_27_guide_x4": PRICE / (EPS_FQ1_27_GUIDE * 4),
        },
        "sources": SOURCES,
    }
    return payload


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=2))
