"""OpenRouter로 같은 모델을 부르는 클라이언트.

부서 예산으로 받은 OpenRouter 키를 쓰기 위한 것이다. 모델은 지금 쓰던 것을
그대로 두고(google/gemini-3.1-flash-lite, google/gemini-3.5-flash) 경유지만
바꾼다. 프롬프트·스키마가 그대로이므로 결과도 달라지지 않아야 한다.

GeminiClient와 같은 모양(provider, ensure_model, generate_json, usage)을 갖춰
호출하는 쪽을 고치지 않고 바꿔 끼울 수 있게 했다.

주의: 게재현황 AI 보완검색(crawler/ai_coverage_search.py)은 제미나이의 구글
검색 연동에 기대므로 여기로 옮기지 않는다. 그쪽은 무료 한도로 계속 쓴다.
"""

from __future__ import annotations

import json
import sys
import time
from typing import Any

import requests

from harness.llm_client import parse_json_response

API_BASE = "https://openrouter.ai/api/v1"


class OpenRouterError(RuntimeError):
    pass


class OpenRouterClient:
    provider = "openrouter"

    def __init__(
        self,
        api_key: str,
        model: str = "google/gemini-3.1-flash-lite",
        timeout_seconds: int = 240,
        max_output_tokens: int = 1536,
        referer: str = "https://github.com/kain9012-bit/edu-news-alert",
        title: str = "edu-news-alert",
    ) -> None:
        if not api_key.strip():
            raise OpenRouterError("OPENROUTER_API_KEY가 설정되지 않았습니다.")
        self.api_key = api_key.strip()
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_output_tokens = max(256, max_output_tokens)
        # OpenRouter가 사용처를 구분할 때 쓰는 값. 없어도 동작한다.
        self.referer = referer
        self.title = title
        # OpenRouter가 실제로 어느 모델로 처리했는지. 라우팅 확인용.
        self.served_model = ""
        self.last_finish_reason = ""
        # Gemini 쪽과 같은 이름으로 모아 두어 기존 집계·단가 계산을 그대로 쓴다.
        self.usage = {
            "requests": 0,
            "promptTokenCount": 0,
            "candidatesTokenCount": 0,
            "thoughtsTokenCount": 0,
            "totalTokenCount": 0,
        }

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": self.referer,
            "X-Title": self.title,
        }

    # 일시적인 네트워크 오류·과부하에 다시 시도하는 간격(초). 마지막 시도 뒤에는 쉬지 않는다.
    # 2026-12-09 06시대에 모델 목록 조회가 20초 동안 응답이 없어 선별 전체가 멈췄다.
    RETRY_DELAYS = (5, 20)
    RETRY_STATUS = {408, 429, 500, 502, 503, 504}

    def ensure_model(self) -> None:
        """모델 이름이 맞는지 미리 확인한다.

        사전 점검일 뿐이므로, 연결이 끝내 안 되면 경고만 남기고 넘어간다.
        진짜로 막힌 것이면 뒤이은 실제 호출에서 드러난다.
        키 오류(401 등)나 모델 이름 오류는 지금처럼 바로 멈춘다.
        """
        response = None
        for attempt, delay in enumerate((*self.RETRY_DELAYS, None), start=1):
            try:
                response = requests.get(f"{API_BASE}/models", headers=self._headers(), timeout=30)
            except requests.RequestException as exc:
                response = None
                print(f"OpenRouter 모델 목록 조회 {attempt}회 실패: {type(exc).__name__}", file=sys.stderr)
            else:
                if response.status_code not in self.RETRY_STATUS:
                    break
                print(f"OpenRouter 모델 목록 조회 {attempt}회 실패: {response.status_code}", file=sys.stderr)
            if delay is not None:
                time.sleep(delay)
        if response is None or response.status_code in self.RETRY_STATUS:
            print("OpenRouter 모델 확인을 건너뜁니다(연결 불안정). 본 호출에서 다시 시도합니다.", file=sys.stderr)
            return
        if not response.ok:
            raise OpenRouterError(
                f"OpenRouter 모델 목록 조회 실패 ({response.status_code}): {response.text[:300]}"
            )
        names = {str(m.get("id")) for m in (response.json().get("data") or [])}
        if names and self.model not in names:
            raise OpenRouterError(
                f"OpenRouter에 '{self.model}' 모델이 없습니다. 모델 이름을 확인하세요."
            )

    # 말머리를 붙이지 말라고 못 박는다. 스키마를 무시하는 모델이 있다
    # (gemini-3.5-flash가 "Here is the JSON requested:"를 붙여 보냈다).
    JSON_ONLY = (
        "\n\n반드시 JSON 값 하나만 출력하세요. 설명·머리말·코드펜스를 붙이지 마세요."
    )

    def _post(self, body: dict[str, Any]) -> requests.Response:
        """연결 끊김·시간 초과·과부하(429·5xx)는 잠시 쉬었다 다시 보낸다."""
        for attempt, delay in enumerate((*self.RETRY_DELAYS, None), start=1):
            try:
                response = requests.post(
                    f"{API_BASE}/chat/completions",
                    headers=self._headers(),
                    json=body,
                    timeout=self.timeout_seconds,
                )
            except requests.RequestException as exc:
                if delay is None:
                    raise
                print(f"OpenRouter 요청 {attempt}회 실패: {type(exc).__name__} — 다시 시도", file=sys.stderr)
            else:
                if response.status_code not in self.RETRY_STATUS or delay is None:
                    return response
                print(f"OpenRouter 요청 {attempt}회 실패: {response.status_code} — 다시 시도", file=sys.stderr)
            time.sleep(delay)
        raise AssertionError("unreachable")

    def _read(self, response: requests.Response) -> str:
        if not response.ok:
            raise OpenRouterError(
                f"OpenRouter 요청 실패 ({response.status_code}): {response.text[:500]}"
            )
        payload = response.json()
        if payload.get("error"):
            raise OpenRouterError(
                f"OpenRouter 오류: {json.dumps(payload['error'], ensure_ascii=False)[:300]}"
            )
        self.served_model = str(payload.get("model") or "")
        self._record_usage(payload.get("usage", {}))
        choices = payload.get("choices") or []
        if not choices:
            raise OpenRouterError(f"OpenRouter 응답 후보가 없습니다: {str(payload)[:300]}")
        self.last_finish_reason = str(choices[0].get("finish_reason") or "")
        text = str((choices[0].get("message") or {}).get("content") or "")
        if not text.strip():
            raise OpenRouterError(
                f"OpenRouter 응답에 텍스트가 없습니다 (finish_reason={self.last_finish_reason})."
            )
        return text

    # 잘렸을 때 한도를 늘려 다시 부를 상한. OpenRouter는 추론 토큰을 출력에
    # 합쳐 세므로, 제미나이 직접 호출 때와 같은 한도로는 JSON이 잘릴 수 있다
    # (2026-10-02·06 보고서에서 수정 단계 응답이 잘려 7건이 요약만으로 강등).
    MAX_TOKENS_CEILING = 32768

    def generate_json(self, prompt: str, schema: dict[str, Any] | None = None) -> Any:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.1,
            "max_tokens": self.max_output_tokens,
        }
        if schema:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "result", "strict": True, "schema": schema},
            }
        else:
            body["response_format"] = {"type": "json_object"}

        response = self._post(body)
        # 스키마를 아예 못 받는 모델만 HTTP 오류로 알려 준다. 이때만 스키마를 뺀다.
        if not response.ok and schema and response.status_code in (400, 404, 422):
            body["response_format"] = {"type": "json_object"}
            body["messages"] = [{"role": "user", "content": prompt + self.JSON_ONLY}]
            response = self._post(body)

        text = self._read(response)
        try:
            return parse_json_response(text)
        except Exception:
            pass

        # 해석 실패. 스키마는 그대로 두고 다시 부른다 — 스키마를 빼면 모델이
        # 형식을 제멋대로 바꿔 오류가 더 커진다("배열이 아닙니다" 등).
        # 잘려서 실패한 것이면 한도를 두 배로 늘린다.
        if self.last_finish_reason == "length":
            body["max_tokens"] = min(self.MAX_TOKENS_CEILING, int(body["max_tokens"]) * 2)
        body["messages"] = [{"role": "user", "content": prompt + self.JSON_ONLY}]
        return parse_json_response(self._read(self._post(body)))

    def _record_usage(self, usage: dict[str, Any]) -> None:
        """제미나이 직접 호출 때와 같은 칸으로 모은다.

        OpenRouter는 추론 토큰을 completion_tokens에 합쳐 주고, 따로
        completion_tokens_details.reasoning_tokens로도 알려 준다. 둘을 갈라
        담아야 '본문 출력'과 '추론'을 예전 기록과 나란히 비교할 수 있다.
        """
        self.usage["requests"] += 1
        prompt = int(usage.get("prompt_tokens", 0) or 0)
        completion = int(usage.get("completion_tokens", 0) or 0)
        details = usage.get("completion_tokens_details") or {}
        reasoning = int(details.get("reasoning_tokens", 0) or 0)
        total = int(usage.get("total_tokens", 0) or 0) or (prompt + completion)
        self.usage["promptTokenCount"] += prompt
        self.usage["candidatesTokenCount"] += max(0, completion - reasoning)
        self.usage["thoughtsTokenCount"] += reasoning
        self.usage["totalTokenCount"] += total
