"""리포트 AI 요약 점검 (2026-12-04) — 저장된 요약이 프로젝트 규칙을 지키는지 셉니다.

    python -m tools.check_summaries 폴더/summaries.json

data 브랜치를 꺼낸 폴더의 summaries.json 을 읽어 아래를 적습니다 (통신 없음 · 파일을 고치지 않음).
  · 추천 · 목표주가 문장이 든 요약 — 0 이어야 합니다 (새로 저장되는 글은 entry 가 뺌.
    0 이 아니면 예전에 저장된 글 — 화면은 그릴 때 빼고, 리포트가 아직 목록에 있으면 다음 회차에 다시 요약)
  · 주가 방향 예측으로 보이는 줄 — 세기만 (지시문이 잘 듣는지 보는 숫자. 꼴이 다양해 정확하지 않음)
  · 쪽수 출처가 하나도 없는 요약 · '확인 불가' / '리포트에 언급 없음' 을 쓴 요약

끝 코드: 추천 · 목표주가 문장이 남아 있으면 1, 아니면 0.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import report_summary as rs  # noqa: E402


def report(items: dict, since: int = 0) -> dict:
    """{n, banned: [(이름, 규칙, 줄)], outlook: [(이름, 줄)], no_page: [이름], unknown: n, legacy_none: n}
    since: 이 시각(epoch) 뒤에 저장된 요약만 (새 지시문의 효과만 볼 때)."""
    pick = {k: v for k, v in items.items() if int(v.get("at") or 0) >= since}
    banned = [(k, name, line) for k, v in pick.items() for name, line in rs.violations(v["summary"])]
    outlook = [(k, line) for k, v in pick.items() for line in rs.outlook_lines(v["summary"])]
    return {
        "n": len(pick), "banned": banned, "outlook": outlook,
        "no_page": [k for k, v in pick.items() if "쪽" not in v["summary"]],
        "unknown": sum(1 for v in pick.values() if "확인 불가" in v["summary"]),
        "legacy_none": sum(1 for v in pick.values() if "리포트에 언급 없음" in v["summary"]),
    }


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    with open(argv[0], encoding="utf-8") as fh:
        items = rs.parse(fh.read())
    since = int(argv[1]) if len(argv) > 1 else 0
    r = report(items, since)
    print(f"요약 {r['n']}건" + (f" (저장 시각 {since} 이후)" if since else ""))
    print(f"  추천 · 목표주가 문장: {len(r['banned'])}줄 / {len({k for k, _n, _l in r['banned']})}건"
          + ("" if r["banned"] else " ✓"))
    for k, name, line in r["banned"]:
        print(f"    ✗ {k} [{name}] {line[:90]}")
    print(f"  주가 방향 예측으로 보이는 줄(참고): {len(r['outlook'])}줄 / {len({k for k, _l in r['outlook']})}건")
    for k, line in r["outlook"][:20]:
        print(f"    · {k} {line[:90]}")
    print(f"  쪽수 출처가 없는 요약: {len(r['no_page'])}건 {r['no_page'][:5]}")
    print(f"  '확인 불가' 를 쓴 요약: {r['unknown']}건 · 예전 문구 '리포트에 언급 없음': {r['legacy_none']}건")
    return 1 if r["banned"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
