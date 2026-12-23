"""언론 게재현황에 붙은 기사가 정말 그 보도자료를 다룬 기사인지 AI로 확인한다.

게재현황은 제목 낱말 일치로 기사를 붙여서, '지역'·'예산'처럼 흔한 말이 겹친
다른 기관 기사(시장·도의원·다른 교육청 등)가 섞인다. 낱말 기준을 조이면 멀쩡한
기사까지 '미게재'로 떨어져 부서 불만이 커지므로, 기준은 그대로 두고 AI가 한 번 더 본다.

- 보도자료 한 건마다, 아직 확인하지 않은 기사 제목들을 한 번에 묻는다(호출 1회).
- '확실히 다른 사안'이라고 답한 기사만 뺀다. 애매하면 남긴다.
- 뺀 기사는 지우지 않고 rejected에 옮겨 둔다(되돌릴 수 있게, 다시 붙지 않게).
- 확인한 기사 주소는 verifiedUrls에 적어 다음 실행에서 다시 묻지 않는다.

AI는 보고서와 같은 OpenRouter 부서 예산 키(OPENROUTER_API_KEY)로 gemini-3.8-flash를 쓴다.
검색이 필요 없어 Gemini 무료 검색 혜택과 상관없고, 3.8-flash가 OpenRouter에서 쓸 수 있는 것이
확인돼 있다(2026-12-23). 구글 검색이 필요한 보완 검색만 Gemini 유료 키로 직접 호출한다.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from collect_coverage import summarize_departments  # noqa: E402

API_URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL = "google/gemini-3.8-flash"
CALL_INTERVAL = 1.0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="게재현황 기사 AI 확인")
    parser.add_argument("--coverage", default="public/coverage.json")
    parser.add_argument("--max-calls", type=int, default=80, help="한 번 실행에서 확인할 보도자료 수")
    parser.add_argument("--dry-run", action="store_true", help="저장하지 않고 판정만 출력")
    return parser.parse_args()


def build_prompt(entry: dict[str, Any], articles: list[dict[str, Any]]) -> str:
    lines = [
        f"{i}. [{a.get('publishedAt') or '날짜 모름'}] {a.get('publisher') or ''} | {a.get('title') or ''}"
        for i, a in enumerate(articles, 1)
    ]
    subtitle = entry.get("subtitle") or ""
    return (
        "전북특별자치도교육청이 아래 보도자료를 배포했습니다.\n"
        f"제목: {entry.get('title')}\n"
        + (f"부제: {subtitle}\n" if subtitle else "")
        + f"배포일: {entry.get('date')}\n\n"
        "아래 기사들은 이 보도자료를 다뤘을 것으로 자동 수집한 기사입니다. "
        "각 기사가 이 보도자료와 같은 사안(같은 행사·사업·발표·통계·인사)을 다뤘는지 판단하세요.\n"
        "- 언론사가 제목을 새로 뽑았어도 같은 사안이면 '같음'입니다.\n"
        "- 시·군, 도의회 의원, 다른 교육청, 대학, 다른 기관의 소식이거나, "
        "같은 낱말만 겹치고 내용이 다른 사안이면 '다름'입니다.\n"
        "- 확실하지 않으면 '같음'으로 두세요.\n\n"
        + "\n".join(lines)
        + "\n\n'다름'으로 판단한 기사 번호만 JSON으로 답하세요. 예: {\"different\": [2, 5]} "
        "없으면 {\"different\": []}"
    )


def ask(api_key: str, prompt: str) -> list[int] | None:
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.0,
        # 추론 토큰도 출력 한도에 들어가므로 넉넉히 두고 추론은 짧게.
        "max_tokens": 2048,
        "reasoning": {"effort": "low"},
        "response_format": {"type": "json_object"},
    }
    try:
        response = requests.post(
            API_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://github.com/kain9012-bit/edu-news-alert",
                "X-Title": "edu-news-alert coverage verify",
            },
            json=payload,
            timeout=90,
        )
    except requests.RequestException as exc:
        print(f"   호출 실패: {exc}", file=sys.stderr)
        return None
    if not response.ok:
        print(f"   호출 실패({response.status_code}): {response.text[:180]}", file=sys.stderr)
        return None
    try:
        text = response.json()["choices"][0]["message"]["content"] or ""
        match = re.search(r"\{.*\}", text, re.S)
        result = json.loads(match.group(0) if match else text)
        return [int(x) for x in result.get("different", [])]
    except (KeyError, IndexError, ValueError, TypeError, AttributeError) as exc:
        print(f"   응답 해석 실패: {exc}", file=sys.stderr)
        return None


def main() -> int:
    args = parse_args()
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        print("OPENROUTER_API_KEY가 없어 AI 확인을 건너뜁니다.", file=sys.stderr)
        return 0

    path = Path(args.coverage)
    payload = json.loads(path.read_text(encoding="utf-8"))
    items = payload.get("items", [])

    def pending(entry: dict[str, Any]) -> list[dict[str, Any]]:
        done = set(entry.get("verifiedUrls") or [])
        return [a for a in entry.get("articles", []) or [] if a.get("url") not in done]

    # 최신 자료부터 확인한다.
    targets = [e for e in items if pending(e)]
    targets.sort(key=lambda e: e.get("date", ""), reverse=True)
    remaining = max(0, len(targets) - args.max_calls)
    targets = targets[: args.max_calls]
    if not targets:
        print("AI 확인이 필요한 자료가 없습니다.")
        return 0
    print(f"대상 {len(targets)}건 확인 (남은 자료 {remaining}건은 다음 실행에서)")

    removed_total = 0
    for index, entry in enumerate(targets, 1):
        articles = pending(entry)
        print(f"[{index}/{len(targets)}] {entry.get('date')} {str(entry.get('title'))[:40]} (기사 {len(articles)}건)")
        # 한 번에 너무 많으면 나눠 묻는다.
        different: set[str] = set()
        ok = True
        for start in range(0, len(articles), 40):
            chunk = articles[start : start + 40]
            answer = ask(api_key, build_prompt(entry, chunk))
            if answer is None:
                ok = False
                break
            for number in answer:
                if 1 <= number <= len(chunk):
                    different.add(chunk[number - 1]["url"])
            time.sleep(CALL_INTERVAL)
        if not ok:
            break  # 한도 문제일 수 있으므로 멈추고 다음 실행에 맡긴다.

        verified = list(dict.fromkeys((entry.get("verifiedUrls") or []) + [a["url"] for a in articles]))
        dropped = [a for a in entry.get("articles", []) if a.get("url") in different]
        for article in dropped:
            print(f"      - {article.get('publisher')} | {str(article.get('title'))[:50]}")
        if args.dry_run:
            continue
        entry["verifiedUrls"] = verified
        if dropped:
            entry["rejected"] = (entry.get("rejected") or []) + [dict(a, rejectedBy="ai") for a in dropped]
            entry["articles"] = [a for a in entry["articles"] if a.get("url") not in different]
            entry["articleCount"] = len(entry["articles"])
            removed_total += len(dropped)

    if args.dry_run:
        print("\n(시험 실행) 저장하지 않음")
        return 0

    payload["coveredCount"] = sum(1 for e in items if e.get("articleCount"))
    payload["articleCount"] = sum(int(e.get("articleCount") or 0) for e in items)
    publishers: dict[str, int] = {}
    for entry in items:
        for article in entry.get("articles", []) or []:
            name = article.get("publisher", "미상")
            publishers[name] = publishers.get(name, 0) + 1
    payload["publishers"] = [
        {"name": name, "count": count}
        for name, count in sorted(publishers.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    payload["departments"] = summarize_departments(items)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\n저장 완료: 다른 사안 기사 {removed_total}건 제외 · 남은 기사 {payload['articleCount']}건")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
