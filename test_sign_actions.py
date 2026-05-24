"""签名动作工具单元测试"""

import unittest

from sign_actions import (
    PROMOTE_FUNC_PATH,
    PROMOTE_FUNC_VERIFY_PATH,
    JS_ENV_VERIFY_PATH,
    REG_ACTION_VERIFY_PATH,
    REG_ACTION_CONTEXT_PATH,
    REG_ACTION_PATH,
    parse_json_result,
    read_js_source,
    read_js_source,
)


class SignActionsTest(unittest.TestCase):
    """签名动作工具测试用例"""

    def test_parse_json_result_returns_dict(self) -> None:
        """验证JSON字符串可以解析为字典"""
        result = parse_json_result('{"success": true}', "parse failed")

        self.assertEqual(result, {"success": True})

    def test_parse_json_result_rejects_empty_value(self) -> None:
        """验证空返回值会抛出运行时异常"""
        with self.assertRaises(RuntimeError):
            parse_json_result("", "parse failed")

    def test_parse_json_result_rejects_invalid_json(self) -> None:
        """验证非法JSON会抛出运行时异常"""
        with self.assertRaises(RuntimeError):
            parse_json_result("invalid", "parse failed")

    def test_read_js_source_rejects_empty_path(self) -> None:
        """验证空路径会被拒绝"""
        with self.assertRaises(RuntimeError):
            read_js_source("")


    def test_read_sign_action_source_returns_default_file(self) -> None:
        """验证默认 sign 动作源码来自独立JS文件"""
        result = read_js_source(REG_ACTION_PATH)

        self.assertIn("demo.regAction", result)
        self.assertIn("window.sign.getBaseHeader", result)

    def test_read_packaged_js_source_returns_promote_code(self) -> None:
        """验证提升 sign 的源码来自独立JS文件"""
        result = read_js_source(PROMOTE_FUNC_PATH)

        self.assertIn("window.sign", result)

    def test_packaged_verify_sources_are_available(self) -> None:
        """验证内置校验JS源码文件可读取"""
        sign_action_verify = read_js_source(REG_ACTION_VERIFY_PATH)
        js_env_verify = read_js_source(JS_ENV_VERIFY_PATH)
        global_function_test = read_js_source(PROMOTE_FUNC_VERIFY_PATH)
        reg_action_context = read_js_source(REG_ACTION_CONTEXT_PATH)

        self.assertIn("hasSignAction", sign_action_verify)
        self.assertIn("hasHlclient", js_env_verify)
        self.assertIn("getBaseHeader", global_function_test)
        self.assertIn("missingItems", reg_action_context)


if __name__ == "__main__":
    unittest.main()
