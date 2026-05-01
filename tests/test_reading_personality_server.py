import json
import sys
import unittest
from urllib.error import HTTPError

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import serve_reading_personality as server


VALID_CARD = {
    "type_code": "LUMEN",
    "type_name": "灯塔式阅读者",
    "tagline": "在文字深处点一盏安静的灯。",
    "summary": "这位分享者通过温和的叙述，把自我经验与书中主题连接起来。",
    "dominant_themes": ["自我寻找", "时间", "孤独"],
    "expression_style": "缓慢、克制，带着回望式的梳理。",
    "emotional_texture": "柔软而清醒。",
    "book_connection": "他把这本书当作一面安静的镜子。",
    "dimensions": {
        "理解深度": 82,
        "情感共鸣": 91,
        "结构感": 64,
        "想象力": 77,
        "自我映照": 88,
        "公共表达": 72,
    },
    "avatar": {
        "name": "抱灯的书页旅人",
        "archetype": "夜航记录者",
        "visual_description": "一枚温暖的纸灯漂浮在翻开的书页上。",
        "symbolic_items": ["纸灯", "书页", "河流"],
    },
    "literary_comment": "他不是在复述一本书，而是在借书确认自己仍然向光。",
    "gentle_notes": ["这是一张画像，不是评价。", "请把它当作一次被看见的纪念。"],
}


class FakeResponse:
    status = 200

    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self):
        return json.dumps(self.payload, ensure_ascii=False).encode("utf-8")


class CaptureOpener:
    def __init__(self, content):
        self.content = content
        self.requests = []

    def __call__(self, request, timeout=45):
        self.requests.append((request, timeout))
        return FakeResponse({"choices": [{"message": {"content": self.content}}]})


class ReadingPersonalityServerTests(unittest.TestCase):
    def payload(self, transcript="这是一段足够长的分享文字稿，讲述分享者如何从一本书里看见时间、孤独、自我选择和重新出发的勇气。"):
        return {
            "speaker": "林晓",
            "group": "产品体验组",
            "book_title": "悉达多",
            "author": "赫尔曼·黑塞",
            "transcript": transcript,
        }

    def test_missing_deepseek_api_key_returns_clear_error(self):
        status, result = server.analyze_payload(self.payload(), environ={})

        self.assertEqual(status, 503)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "MISSING_DEEPSEEK_API_KEY")
        self.assertIn("DEEPSEEK_API_KEY", result["error"]["message"])

    def test_empty_transcript_is_rejected_before_network_call(self):
        called = False

        def opener(request, timeout=45):
            nonlocal called
            called = True
            return FakeResponse({})

        status, result = server.analyze_payload(self.payload(transcript=""), environ={"DEEPSEEK_API_KEY": "secret"}, opener=opener)

        self.assertEqual(status, 400)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "MISSING_TRANSCRIPT")
        self.assertFalse(called)

    def test_success_uses_json_output_and_does_not_leak_secret(self):
        opener = CaptureOpener(json.dumps(VALID_CARD, ensure_ascii=False))

        status, result = server.analyze_payload(
            self.payload(),
            environ={"DEEPSEEK_API_KEY": "super-secret", "DEEPSEEK_BASE_URL": "https://example.deepseek", "DEEPSEEK_MODEL": "deepseek-v4-pro"},
            opener=opener,
        )

        self.assertEqual(status, 200, result)
        self.assertTrue(result["ok"])
        self.assertNotIn("super-secret", json.dumps(result, ensure_ascii=False))
        request, timeout = opener.requests[0]
        body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(body["model"], "deepseek-v4-pro")
        self.assertEqual(body["response_format"], {"type": "json_object"})
        self.assertEqual(request.full_url, "https://example.deepseek/chat/completions")
        self.assertIn("Bearer super-secret", str(request.header_items()))

    def test_non_json_card_fails_without_fake_result(self):
        opener = CaptureOpener("我没有返回 JSON")

        status, result = server.analyze_payload(self.payload(), environ={"DEEPSEEK_API_KEY": "secret"}, opener=opener)

        self.assertEqual(status, 502)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "DEEPSEEK_NON_JSON_CARD")
        self.assertNotIn("card", result)

    def test_http_error_returns_failure_without_secret(self):
        def opener(request, timeout=45):
            raise HTTPError(request.full_url, 401, "Unauthorized", hdrs=None, fp=None)

        status, result = server.analyze_payload(self.payload(), environ={"DEEPSEEK_API_KEY": "hidden-secret"}, opener=opener)

        self.assertEqual(status, 502)
        self.assertFalse(result["ok"])
        self.assertNotIn("hidden-secret", json.dumps(result, ensure_ascii=False))

    def test_system_prompt_forbids_evaluation_language(self):
        self.assertIn("不是打分", server.SYSTEM_PROMPT)
        self.assertIn("不是排名", server.SYSTEM_PROMPT)
        self.assertIn("不是评价优劣", server.SYSTEM_PROMPT)
        self.assertIn("只输出一个 JSON 对象", server.SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main()
