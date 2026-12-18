"""
AAPL 역DCF — 현재 주가가 요구하는 FCF 성장률 역산 (공시 원문 기준, 2026-12-18 작성).

모델: 10년간 성장률 g + 이후 영구성장 2.5%. 이분법(bisection)으로 g 를 찾는다.

    EV = Σ(t=1..10) FCF×(1+g)^t / (1+W)^t + [FCF×(1+g)^10×(1+tg) / (W−tg)] / (1+W)^10
    EV = 시가총액 + 순부채   (순부채가 음수면 순현금)

입력값은 주가 하나만 문서 밖(시세)이고, 나머지는 10-K / 8-K 원문이다.
FY2016~FY2021 현금흐름은 SEC XBRL 집계(data.sec.gov companyfacts, 각 연도 10-K 태그 값)다.
"""
from __future__ import annotations
import json

PRICE = 328.73            # 2026-12-17 종가 (stockanalysis.com 일별 시세, 문서 밖 입력값)
DILUTED_SHARES = 14_630.318   # FQ4-26 희석 가중평균주식수 (백만 주) — 8-K Ex.99.1 FQ4-26
CASH = 36_305; MS_CUR = 20_417; MS_NC = 80_213      # 10-K FY2026 p.34
CP = 1_997; LTD_CUR = 9_906; LTD_NC = 68_208        # 10-K FY2026 p.34
TERMINAL_GROWTH = 0.025
SBC_2026 = 13_789          # 10-K FY2026 p.36
EPS_FY26 = 8.98

OCF = {2016: 66_231, 2017: 64_225, 2018: 77_434, 2019: 69_391, 2020: 80_674, 2021: 104_038,
       2022: 122_151, 2023: 110_543, 2024: 118_254, 2025: 111_482, 2026: 145_097}
CAPEX = {2016: 12_734, 2017: 12_451, 2018: 13_313, 2019: 10_495, 2020: 7_309, 2021: 11_085,
         2022: 10_708, 2023: 10_959, 2024: 9_447, 2025: 12_715, 2026: 9_041}
REVENUE = {2016: 215_639, 2021: 365_817, 2022: 394_328, 2023: 383_285, 2024: 391_035,
           2025: 416_161, 2026: 478_834}
DIL = {2016: 5_500.281 * 4, 2021: 16_864.919, 2026: 14_720.306}   # 2016 은 2020년 4:1 분할 전 → ×4 로 맞춤
FCF = {y: OCF[y] - CAPEX[y] for y in OCF}

SOURCES = {
    "PRICE": "stockanalysis.com 일별 시세 2026-12-17 종가 (문서 밖)",
    "DILUTED_SHARES": "8-K Ex.99.1 FQ4-26 보도자료 — 4분기 희석 가중평균",
    "BALANCE": "10-K FY2026 p.34 재무상태표",
    "OCF_CAPEX_2024_2026": "10-K FY2026 p.36", "OCF_CAPEX_2022_2023": "10-K FY2024 p.33",
    "OCF_CAPEX_2016_2021": "SEC XBRL companyfacts (각 연도 10-K 값)",
}

TOTAL_DEBT = CP + LTD_CUR + LTD_NC
CASH_AND_INV = CASH + MS_CUR + MS_NC
NET_DEBT = TOTAL_DEBT - CASH_AND_INV
MARKET_CAP = PRICE * DILUTED_SHARES
EV = MARKET_CAP + NET_DEBT


def pv(fcf0, g, w, years=10, tg=TERMINAL_GROWTH):
    s = sum(fcf0 * (1 + g) ** t / (1 + w) ** t for t in range(1, years + 1))
    return s + fcf0 * (1 + g) ** years * (1 + tg) / (w - tg) / (1 + w) ** years


def solve(target, fcf0, w, lo=-0.6, hi=2.0):
    if fcf0 <= 0 or pv(fcf0, lo, w) > target or pv(fcf0, hi, w) < target:
        return None
    for _ in range(300):
        mid = (lo + hi) / 2
        if pv(fcf0, mid, w) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def cagr(a, b, n):
    return (b / a) ** (1 / n) - 1


avg3 = sum(FCF[y] for y in (2024, 2025, 2026)) / 3
SCEN = (("FY2026 그대로", FCF[2026]), ("FY2026 − 주식보상비", FCF[2026] - SBC_2026),
        ("3년 평균 (FY24~26)", avg3))
WACCS = (0.08, 0.09, 0.10, 0.12)


def main():
    req = {k: {str(int(w * 100)): solve(EV, f, w) for w in WACCS} for k, f in SCEN}
    past = {
        "FCF 5년 (FY21→26)": cagr(FCF[2021], FCF[2026], 5),
        "FCF 10년 (FY16→26)": cagr(FCF[2016], FCF[2026], 10),
        "주당 FCF 5년": cagr(FCF[2021] / DIL[2021], FCF[2026] / DIL[2026], 5),
        "주당 FCF 10년": cagr(FCF[2016] / DIL[2016], FCF[2026] / DIL[2026], 10),
        "매출 5년 (FY21→26)": cagr(REVENUE[2021], REVENUE[2026], 5),
        "매출 10년 (FY16→26)": cagr(REVENUE[2016], REVENUE[2026], 10),
    }
    return {"price": PRICE, "shares_m": DILUTED_SHARES, "market_cap_m": round(MARKET_CAP),
            "net_debt_m": NET_DEBT, "ev_m": round(EV), "fcf": FCF, "avg3": round(avg3),
            "dev_pct": round((FCF[2026] / avg3 - 1) * 100, 1), "required": req, "past": past,
            "multiples": {"ev_fcf26": EV / FCF[2026], "pe_fy26": PRICE / EPS_FY26,
                          "fcf_yield": FCF[2026] / MARKET_CAP}, "sources": SOURCES}


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=1))
