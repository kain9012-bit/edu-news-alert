from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from harness.reporting.orchestrator import DailyReportHarness
from harness.reporting.renderers import render_html, source_short_label, write_hwpx


class FakeReportLLM:
    provider = "fake"
    usage = {
        "requests": 0,
        "promptTokenCount": 0,
        "candidatesTokenCount": 0,
        "thoughtsTokenCount": 0,
        "totalTokenCount": 0,
    }

    def __init__(self, model: str, responses: list[dict[str, Any]]) -> None:
        self.model = model
        self.responses = list(responses)
        self.prompts: list[str] = []
        self.schemas: list[dict[str, Any] | None] = []

    def generate_json(self, prompt: str, schema: dict[str, Any] | None = None) -> dict[str, Any]:
        self.prompts.append(prompt)
        self.schemas.append(schema)
        if not self.responses:
            raise AssertionError("예상보다 많은 LLM 호출이 발생했습니다.")
        return self.responses.pop(0)


def report_config() -> dict[str, Any]:
    return {
        "batchSize": 4,
        "maxBodyChars": 6000,
        "minBodyChars": 120,
        "ownOfficeSourceIds": ["jeonbuk"],
        "ownOfficeNames": ["전북특별자치도교육청"],
        "pricingPerMillionTokensUsd": {
            "fake-lite": {"input": 0.25, "output": 1.5},
            "fake-flash": {"input": 1.5, "output": 9.0},
        },
    }


def inputs(include_own_source: bool = False) -> tuple[dict[str, Any], dict[str, Any]]:
    metadata = {
        "runId": "selection-run",
        "validationStatus": "PASS",
        "windowStart": "2026-07-16T08:00:00+09:00",
        "windowEnd": "2026-07-17T08:00:00+09:00",
        "windowHours": 24,
    }
    selected = [
        {
            "newsId": "policy-1",
            "sourceId": "seoul",
            "source": "서울특별시교육청",
            "title": "기초학력 지원 체계 확대",
            "date": "2026-07-16",
            "url": "https://example.com/policy-1",
            "category": "학생지원·복지",
            "importance": 4,
            "selectionReason": "여러 학교에 적용되는 정책이다.",
        },
        {
            "newsId": "support-1",
            "sourceId": "ulsan",
            "source": "울산광역시교육청",
            "title": "강남교육지원청, 학습지원 사업 운영",
            "date": "2026-07-16",
            "url": "https://example.com/support-1",
            "category": "학생지원·복지",
            "importance": 2,
            "selectionReason": "지역 사업이다.",
        },
    ]
    body = (
        "서울특별시교육청은 모든 초등학교의 기초학력 지원을 강화한다고 밝혔다. "
        "학교별 진단 결과를 바탕으로 맞춤형 학습 지원을 제공하고 교원 연수를 함께 운영한다. "
        "지원 과정은 학생 성장 기록과 연계하며 학교 현장의 의견을 반영해 단계적으로 보완한다. "
    )
    own_body = (
        "전북특별자치도교육청은 도내 모든 초등학교를 대상으로 기초학력 지원을 강화한다고 밝혔다. "
        "학교별 진단 결과를 바탕으로 맞춤형 학습 지원을 제공하고 교원 연수를 함께 운영한다. "
        "지원 과정은 학생 성장 기록과 연계하며 학교 현장의 의견을 반영해 단계적으로 보완한다. "
    )
    source_items = [
        {"id": "policy-1", "sourceId": "seoul", "summary": body},
        {"id": "support-1", "sourceId": "ulsan", "summary": body},
    ]
    if include_own_source:
        source_items.append(
            {
                "id": "own-1",
                "sourceId": "jeonbuk",
                "source": "전북특별자치도교육청",
                "title": "전북 기초학력 지원",
                "date": "2026-07-16",
                "url": "https://example.com/own-1",
                "summary": own_body,
            }
        )
    source = {
        "windowStart": metadata["windowStart"],
        "windowEnd": metadata["windowEnd"],
        "items": source_items,
    }
    return {"metadata": metadata, "selectedItems": selected}, source


class DailyReportHarnessTest(unittest.TestCase):
    @staticmethod
    def _candidates() -> list[dict[str, Any]]:
        def c(news_id: str, source: str, title: str, importance: int) -> dict[str, Any]:
            return {"newsId": news_id, "source": source, "title": title, "importance": importance, "body": title * 5}

        return [
            c("g1", "경남교육청", "교부금법 개정에 깊은 유감", 3),
            c("g2", "제주교육청", "지방교육재정교부금 개편 법안 통과에 유감", 4),
            c("g3", "대전교육청", "교부금 개편 바로 알리기", 2),
            c("a1", "강원교육청", "AI·에듀테크 활용 가이드라인 배포", 3),
            c("a2", "경기도교육청", "AI 시대 학생 건강 중심 학교급식 방향", 3),
        ]

    def test_same_topic_keeps_one_representative_with_related_sources(self) -> None:
        grouping = FakeReportLLM("fake-flash", [
            {"groups": [{"newsIds": ["g1", "g2", "g3"], "topic": "교부금 개편 입장"}]}
        ])
        harness = DailyReportHarness(None, None, None, report_config(), grouping_llm=grouping)
        omitted: list[dict[str, Any]] = []
        kept, _ = harness._merge_same_topic(self._candidates(), omitted)
        ids = [item["newsId"] for item in kept]
        # 묶음은 통째로 빼지 않고 중요도가 가장 높은 제주 자료 1건을 남긴다.
        self.assertEqual(ids, ["g2", "a1", "a2"])
        self.assertEqual(kept[0]["relatedSources"], ["경남교육청", "대전교육청"])
        self.assertEqual({o["newsId"] for o in omitted}, {"g1", "g3"})
        self.assertTrue(all(o["code"] == "SAME_TOPIC" for o in omitted))

    def test_same_topic_invalid_result_drops_nothing(self) -> None:
        # 입력에 없는 id를 내거나 한 자료를 두 묶음에 넣으면 두 번 다 거부하고 아무것도 빼지 않는다.
        bad = {"groups": [{"newsIds": ["g1", "zz"], "topic": "x"}, {"newsIds": ["g1", "g2"], "topic": "y"}]}
        grouping = FakeReportLLM("fake-flash", [bad, bad])
        harness = DailyReportHarness(None, None, None, report_config(), grouping_llm=grouping)
        omitted: list[dict[str, Any]] = []
        kept, result = harness._merge_same_topic(self._candidates(), omitted)
        self.assertEqual(len(kept), 5)
        self.assertEqual(omitted, [])
        self.assertTrue(result["errors"])

    def test_same_topic_skipped_without_grouping_llm(self) -> None:
        harness = DailyReportHarness(None, None, None, report_config())
        omitted: list[dict[str, Any]] = []
        kept, _ = harness._merge_same_topic(self._candidates(), omitted)
        self.assertEqual(len(kept), 5)
        self.assertEqual(omitted, [])

    def test_source_short_labels_cover_ministry_and_regions(self) -> None:
        self.assertEqual(source_short_label({"sourceId": "moe"}), "교육부")
        self.assertEqual(source_short_label({"sourceId": "daejeon"}), "대전")
        self.assertEqual(source_short_label({"sourceId": "jngj_s1n1"}), "전남광주")

    def test_includes_all_own_office_sources_without_importance_or_selection(self) -> None:
        fact = FakeReportLLM("fake-lite", [
            {
                "items": [{
                    "newsId": "policy-1",
                    "summaryPoints": ["모든 초등학교의 기초학력 지원을 강화한다."],
                    "sourceFacts": ["학교별 진단 결과를 바탕으로 맞춤형 학습 지원을 제공한다."],
                    "confidence": 0.95,
                }]
            },
            {
                "items": [{
                    "newsId": "own-1",
                    "summaryPoints": [
                        "도내 모든 초등학교의 기초학력 지원을 강화한다.",
                        "학교별 진단 결과에 따라 맞춤형 학습 지원과 교원 연수를 운영한다.",
                    ],
                    "confidence": 0.94,
                }]
            },
        ])
        analysis = FakeReportLLM("fake-flash", [{
            "items": [{
                "newsId": "policy-1",
                "analysisPoints": ["진단과 지원을 연결하는 체계 강화 흐름으로 볼 수 있다."],
                "applicationReviewPoints": ["전북의 기존 지원 체계와 운영 방식을 비교해 볼 수 있다."],
                "confidence": 0.9,
            }]
        }])
        verifier = FakeReportLLM("fake-lite", [{
            "items": [
                {"newsId": "policy-1", "status": "PASS", "issues": [], "confidence": 0.93},
                {"newsId": "own-1", "status": "PASS", "issues": [], "confidence": 0.92},
            ]
        }])
        selection, source = inputs(include_own_source=True)

        report = DailyReportHarness(fact, analysis, verifier, report_config()).run(selection, source)

        self.assertFalse(any(item.get("newsId") == "own-1" for item in selection["selectedItems"]))
        self.assertEqual(report["metadata"]["publishedCount"], 1)
        self.assertEqual(report["metadata"]["ownOfficeEligibleCount"], 1)
        self.assertEqual(report["metadata"]["ownOfficePublishedCount"], 1)
        self.assertEqual({item["code"] for item in report["omittedItems"]}, {"SUPPORT_OFFICE"})
        self.assertNotIn("전북 기초학력 지원", fact.prompts[0])
        self.assertIn("전북 기초학력 지원", fact.prompts[1])
        self.assertNotIn("전북 기초학력 지원", analysis.prompts[0])
        self.assertNotIn("강남교육지원청", fact.prompts[0])
        self.assertIn('"newsId": "own-1"', verifier.prompts[0])
        self.assertIn('"analysisPoints": []', verifier.prompts[0])
        own_item = report["ownOfficeItems"][0]
        self.assertEqual(own_item["validation"]["status"], "PASS")
        self.assertLessEqual(len(own_item["summaryPoints"]), 2)
        self.assertNotIn("importance", own_item)
        self.assertNotIn("category", own_item)
        self.assertNotIn("analysisPoints", own_item)
        self.assertNotIn("applicationReviewPoints", own_item)
        rendered = render_html(report)
        self.assertNotIn("배포본에서 제외되었습니다", rendered)
        self.assertNotIn('class="omission-note"', rendered)
        own_html = rendered.split('id="own-item-1"', 1)[1].split("</article>", 1)[0]
        self.assertIn('<div class="article-number">01</div>', own_html)
        self.assertNotIn('<div class="article-number">전북 ', rendered)
        self.assertIn("전북 기초학력 지원", own_html)
        self.assertIn("https://example.com/own-1", own_html)
        self.assertNotIn('class="stars"', own_html)
        grouped_report = {
            **report,
            "ownOfficeItems": [
                {**own_item, "newsId": f"own-{index}", "title": f"전북 보도자료 {index}"}
                for index in range(1, 6)
            ],
        }
        grouped_html = render_html(grouped_report)
        self.assertEqual(grouped_html.count('<div class="own-office-page">'), 3)
        self.assertIn(
            ".own-office-page + .own-office-page { break-before:page; page-break-before:always; }",
            grouped_html,
        )

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "report-with-own-office.hwpx"
            write_hwpx(report, output)
            from hwpx import HwpxDocument
            text = HwpxDocument.open(output).export_text()
            self.assertIn("https://example.com/own-1", text)
            self.assertGreater(
                text.rfind("전북 기초학력 지원"), text.rfind("전북교육청 보도자료")
            )

        base_item = report["items"][0]
        compact_report = {
            **report,
            "items": [
                {**base_item, "newsId": f"compact-{index}", "title": f"교육동향 {index}"}
                for index in range(1, 13)
            ],
        }
        compact_html = render_html(compact_report)
        self.assertIn('<nav id="report-toc" class="toc-compact"', compact_html)
        tight_report = {
            **report,
            "items": [
                {**base_item, "newsId": f"tight-{index}", "title": f"교육동향 {index}"}
                for index in range(1, 24)
            ],
        }
        tight_html = render_html(tight_report)
        self.assertIn('<nav id="report-toc" class="toc-compact toc-tight"', tight_html)
        self.assertIn(
            "nav.toc-tight li { margin-bottom:5px; font-size:12px; line-height:1.35; }",
            tight_html,
        )
        self.assertEqual(
            [step["step"] for step in report["trace"]],
            ["extract_facts", "summarize_own_office", "analyze_trends", "verify_report"],
        )

    def test_keeps_own_office_source_when_ai_summary_fails(self) -> None:
        fact = FakeReportLLM("fake-lite", [
            {
                "items": [{
                    "newsId": "policy-1",
                    "summaryPoints": ["모든 초등학교의 기초학력 지원을 강화한다."],
                    "sourceFacts": ["학교별 진단 결과를 바탕으로 맞춤형 학습 지원을 제공한다."],
                    "confidence": 0.95,
                }]
            },
            {"items": []},
            {"items": []},
        ])
        analysis = FakeReportLLM("fake-flash", [{
            "items": [{
                "newsId": "policy-1",
                "analysisPoints": ["진단과 지원을 연결하는 체계 강화 흐름이다."],
                "applicationReviewPoints": [],
                "confidence": 0.9,
            }]
        }])
        verifier = FakeReportLLM("fake-lite", [{
            "items": [
                {"newsId": "policy-1", "status": "PASS", "issues": [], "confidence": 0.9},
                {"newsId": "own-1", "status": "PASS", "issues": [], "confidence": 0.9},
            ]
        }])
        selection, source = inputs(include_own_source=True)

        report = DailyReportHarness(fact, analysis, verifier, report_config()).run(selection, source)

        self.assertEqual(report["metadata"]["ownOfficePublishedCount"], 1)
        own_item = report["ownOfficeItems"][0]
        self.assertEqual(own_item["newsId"], "own-1")
        self.assertEqual(own_item["validation"]["status"], "REVIEW")
        self.assertTrue(own_item["reviewRequired"])
        self.assertGreaterEqual(len(own_item["summaryPoints"]), 1)
        self.assertLessEqual(len(own_item["summaryPoints"]), 2)
        self.assertIn("https://example.com/own-1", render_html(report))

    def test_local_validator_repairs_department_assignment(self) -> None:
        fact = FakeReportLLM("fake-lite", [{
            "items": [{
                "newsId": "policy-1",
                "summaryPoints": ["모든 초등학교의 기초학력 지원을 강화한다."],
                "sourceFacts": ["학교별 진단 결과를 바탕으로 맞춤형 학습 지원을 제공한다."],
                "confidence": 0.95,
            }]
        }])
        analysis = FakeReportLLM("fake-flash", [
            {
                "items": [{
                    "newsId": "policy-1",
                    "analysisPoints": ["진단과 지원을 연결하는 체계 강화 흐름이다."],
                    "applicationReviewPoints": ["관련 부서에서 즉시 도입해야 한다."],
                    "confidence": 0.8,
                }]
            },
            {
                "items": [{
                    "newsId": "policy-1",
                    "summaryPoints": ["모든 초등학교의 기초학력 지원을 강화한다."],
                    "analysisPoints": ["학교별 진단과 맞춤형 지원을 연결하는 흐름으로 볼 수 있다."],
                    "applicationReviewPoints": ["기존 지원 체계와 운영 방식을 비교해 볼 수 있다."],
                    "confidence": 0.9,
                }]
            },
        ])
        verifier = FakeReportLLM("fake-lite", [
            {"items": [{"newsId": "policy-1", "status": "PASS", "issues": [], "confidence": 0.8}]},
            {"items": [{"newsId": "policy-1", "status": "PASS", "issues": [], "confidence": 0.95}]},
        ])
        selection, source = inputs()
        selection["selectedItems"][0]["importance"] = 2

        report = DailyReportHarness(fact, analysis, verifier, report_config()).run(selection, source)

        self.assertEqual(report["metadata"]["publishedCount"], 1)
        self.assertEqual(report["metadata"]["summaryOnlyCount"], 0)
        item = report["items"][0]
        self.assertEqual(item["validation"]["status"], "PASS")
        self.assertNotIn("관련 부서", " ".join(item["applicationReviewPoints"]))
        self.assertEqual(
            [step["step"] for step in report["trace"]][-2:],
            ["repair_report_1", "verify_repair_1"],
        )

    def test_repeated_repair_failure_becomes_unmarked_summary_only_item(self) -> None:
        fact = FakeReportLLM("fake-lite", [{
            "items": [{
                "newsId": "policy-1",
                "summaryPoints": ["모든 초등학교의 기초학력 지원을 강화한다."],
                "sourceFacts": ["학교별 진단 결과를 바탕으로 맞춤형 학습 지원을 제공한다."],
                "confidence": 0.95,
            }]
        }])
        analysis = FakeReportLLM("fake-flash", [{
            "items": [{
                "newsId": "policy-1",
                "analysisPoints": ["체계 강화 흐름이다."],
                "applicationReviewPoints": ["관련 부서에서 즉시 도입해야 한다."],
                "confidence": 0.8,
            }]
        }])
        verifier = FakeReportLLM("fake-lite", [{
            "items": [{"newsId": "policy-1", "status": "REVISE", "issues": [{"message": "부서 지정 표현"}], "confidence": 0.4}]
        }])
        selection, source = inputs()  # policy-1 중요도 4

        report = DailyReportHarness(fact, analysis, verifier, report_config()).run(selection, source)

        self.assertEqual(report["metadata"]["publishedCount"], 1)
        self.assertEqual(report["metadata"]["summaryOnlyCount"], 1)
        item = report["items"][0]
        self.assertTrue(item["summaryOnly"])
        self.assertEqual(item["validation"]["status"], "SUMMARY_ONLY")
        self.assertEqual(item["analysisPoints"], [])
        self.assertEqual(item["applicationReviewPoints"], [])
        rendered = render_html(report)
        self.assertNotIn("AI 분석 보류", rendered)
        self.assertNotIn("검토 필요", rendered)

    def test_html_and_hwpx_are_rendered_from_same_report(self) -> None:
        fact = FakeReportLLM("fake-lite", [{
            "items": [{
                "newsId": "policy-1",
                "summaryPoints": ["모든 초등학교의 기초학력 지원을 강화한다."],
                "sourceFacts": ["학교별 진단 결과를 바탕으로 맞춤형 학습 지원을 제공한다."],
                "confidence": 0.95,
            }]
        }])
        analysis = FakeReportLLM("fake-flash", [{
            "items": [{
                "newsId": "policy-1",
                "analysisPoints": ["진단과 지원을 연결하는 체계 강화 흐름으로 볼 수 있다."],
                "applicationReviewPoints": [],
                "confidence": 0.9,
            }]
        }])
        verifier = FakeReportLLM("fake-lite", [{
            "items": [{"newsId": "policy-1", "status": "PASS", "issues": [], "confidence": 0.93}]
        }])
        selection, source = inputs()
        report = DailyReportHarness(fact, analysis, verifier, report_config()).run(selection, source)

        rendered = render_html(report)
        self.assertIn("오늘의 교육동향", rendered)
        self.assertIn("nav { break-after:page; page-break-after:always; }", rendered)
        self.assertIn('<strong class="toc-region">(서울)</strong>', rendered)
        self.assertIn('class="toc-controller"', rendered)
        self.assertIn('data-report-target="item-1"', rendered)
        self.assertIn('href="#report-toc"', rendered)
        self.assertNotIn('<span class="controller-number">전북 ', rendered)
        self.assertNotIn('<strong class="toc-region">(전북)</strong>', rendered)
        self.assertIn("width:324px", rendered)
        self.assertIn("직접 적용 검토사항 없음", rendered)
        self.assertNotIn("관련 부서", rendered)
        self.assertIn("전북교육청 보도자료", rendered)

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "report.hwpx"
            validation = write_hwpx(report, output)
            self.assertTrue(output.exists())
            self.assertTrue(validation["validate_package"]["ok"])
            self.assertTrue(validation["reopened"]["ok"])
            from hwpx import HwpxDocument
            text = HwpxDocument.open(output).export_text()
            self.assertIn("오늘의 교육동향", text)
            self.assertIn("기초학력 지원 체계 확대", text)
            self.assertIn("전북교육청 보도자료", text)
            self.assertNotIn("(전북) 전북교육청", text)
            self.assertIn("(서울) 기초학력 지원 체계 확대", text)


if __name__ == "__main__":
    unittest.main()