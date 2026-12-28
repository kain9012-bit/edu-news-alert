from __future__ import annotations

import os
import unittest
from datetime import datetime
from unittest.mock import patch

from crawler import collect

KST = collect.KST
SOURCE = {
    "id": "ulsan", "name": "울산광역시교육청", "baseUrl": "https://use.go.kr",
    "listUrl": "https://use.go.kr/news/user/bbs/BD_selectBbsList.do?q_bbsSn=1005",
    "include": ["BD_selectBbs.do", "q_bbsDocNo="], "exclude": [], "mirrorUrl": "https://example.invalid/ulsan.json",
}
START = datetime(2026, 12, 28, 6, tzinfo=KST)
END = datetime(2026, 12, 29, 6, tzinfo=KST)


def page(no: str) -> dict:
    return {"url": f"https://use.go.kr/news/user/bbs/BD_selectBbs.do?q_bbsSn=1005&q_bbsDocNo={no}",
            "html": f"<p>{no}</p>"}


def run(mirror: dict):
    detail = lambda source, link: {"id": link["url"][-17:], "title": "제목", "date": f"{link['url'][-17:-13]}-{link['url'][-13:-11]}-{link['url'][-11:-9]}", "url": link["url"]}
    with patch.object(collect, "load_mirror", return_value=mirror), patch.object(collect, "collect_detail", detail):
        return collect.collect_source(SOURCE, {}, START, END)


class PcMirrorTest(unittest.TestCase):
    def test_late_item_is_listed_but_never_enters_a_later_report(self) -> None:
        # PC가 꺼져 하루 늦게 받은 27일 글은 목록에만 채우고, 29일 보고서에는 28일 글만 싣는다.
        items, info = run({"savedAt": "2026-12-28T20:00:00+09:00", "items": [
            page("20261228170000000"), page("20261227170000000"),
        ]})
        self.assertEqual(info["status"], "success")
        self.assertEqual(len(items), 2)
        in_report = [i["id"] for i in items if collect.within_collection_window(i, START, END)]
        self.assertEqual(in_report, ["20261228170000000"])

    def test_pc_off_for_days_is_reported_as_failure(self) -> None:
        _, info = run({"savedAt": "2026-12-26T20:00:00+09:00", "items": [page("20261226170000000")]})
        self.assertEqual(info["status"], "failed")
        self.assertIn("오래", info["error"])

    def test_links_outside_the_board_are_ignored(self) -> None:
        bad = {"url": "https://evil.example/BD_selectBbs.do?q_bbsDocNo=1", "html": "x"}
        self.assertEqual(collect.mirror_links(SOURCE, {"items": [bad]}), [])

    def test_mirror_is_not_used_when_running_in_korea(self) -> None:
        with patch.dict(os.environ, {"BOARD_PROXY_URL": ""}):
            self.assertIsNone(collect.load_mirror(SOURCE))


if __name__ == "__main__":
    unittest.main()
