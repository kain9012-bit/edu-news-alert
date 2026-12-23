"""게재현황 AI 보완 검색용 Gemini 직접 호출(구글 검색 연동).

결제가 등록된 GEMINI_API_KEY를 쓴다. 구글 검색 연동이 월 5,000회까지 무료라
OpenRouter를 거칠 때보다 싸고, 같은 모델·같은 검색이라 성능 차이는 없다(2026-12-23 결정).

먼저 gemini-3.8-flash를 쓰고, 그 이름을 API가 모르면(404 등) 기존에 쓰던
gemini-3.1-flash-lite로 자동으로 내려간다. 한 번 내려가면 그 실행 동안은 그대로 쓴다.
"""

from __future__ import annotations

import sys
from typing import Any

import requests

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
PRIMARY_MODEL = "gemini-3.8-flash"
FALLBACK_MODEL = "gemini-3.1-flash-lite"

_state = {"model": PRIMARY_MODEL}


def generate(api_key: str, prompt: str, *, google_search: bool = False, json_output: bool = False,
             max_output_tokens: int = 2048, timeout: int = 120) -> dict[str, Any] | None:
    """성공하면 응답 JSON, 실패하면 None. 모델이 없으면 대체 모델로 한 번 더 시도한다."""
    config: dict[str, Any] = {
        "temperature": 0.0,
        # 추론 토큰도 출력 한도에 들어가므로 한도는 넉넉히, 추론은 짧게.
        "maxOutputTokens": max_output_tokens,
    }
    if _state["model"] == PRIMARY_MODEL:
        config["thinkingConfig"] = {"thinkingLevel": "low"}
    if json_output:
        config["responseMimeType"] = "application/json"
    payload: dict[str, Any] = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": config}
    if google_search:
        payload["tools"] = [{"google_search": {}}]

    for _ in range(2):
        model = _state["model"]
        try:
            response = requests.post(
                API_URL.format(model=model),
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=payload,
                timeout=timeout,
            )
        except requests.RequestException as exc:
            print(f"   호출 실패: {exc}", file=sys.stderr)
            return None
        if response.ok:
            return response.json()
        text = response.text[:200]
        unknown_model = response.status_code == 404 or (
            response.status_code == 400 and ("not found" in text.lower() or "thinking" in text.lower())
        )
        if unknown_model and model != FALLBACK_MODEL:
            print(f"   {model} 사용 불가({response.status_code}) — {FALLBACK_MODEL}로 전환", file=sys.stderr)
            _state["model"] = FALLBACK_MODEL
            # 예전 모델은 thinkingLevel을 모를 수 있어 뺀다.
            config.pop("thinkingConfig", None)
            continue
        print(f"   호출 실패({response.status_code}): {text}", file=sys.stderr)
        return None
    return None


def current_model() -> str:
    return _state["model"]
