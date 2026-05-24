"""脚本定位工具单元测试"""

import unittest

from script_locator import build_script_map_from_events, find_breakpoint_location, match_script_url


class ScriptLocatorTest(unittest.TestCase):
    """脚本定位工具测试用例"""

    def test_find_breakpoint_location_uses_search_pattern(self) -> None:
        """验证断点位置直接使用传入的搜索片段"""
        source = 'const first = 1;\nconst marker = "ok";\nconst tail = 3;'

        line_number, column_number = find_breakpoint_location(source, 'marker = "ok"')

        self.assertEqual(line_number, 1)
        self.assertEqual(column_number, 6)

    def test_find_breakpoint_location_raises_when_pattern_missing(self) -> None:
        """验证搜索片段不存在时抛出异常"""
        with self.assertRaises(ValueError):
            find_breakpoint_location("const value = 1;", "missing")

    def test_match_script_url_ignores_case(self) -> None:
        """验证脚本匹配忽略大小写"""
        matched = match_script_url("https://example.com/static/App.123.JS", "app.*.js")

        self.assertTrue(matched)

    def test_build_script_map_from_events_extracts_script_id(self) -> None:
        """验证可从事件缓存中提取脚本ID映射"""
        events = [
            {"method": "Debugger.scriptParsed", "params": {"scriptId": "1", "url": "https://example.com/app.js"}},
            {"method": "Debugger.scriptParsed", "params": {"scriptId": "2", "url": ""}},
            {"method": "Debugger.scriptParsed", "params": {"url": "https://example.com/missing.js"}}
        ]

        result = build_script_map_from_events(events)

        self.assertEqual(result, {"https://example.com/app.js": "1"})


if __name__ == "__main__":
    unittest.main()
