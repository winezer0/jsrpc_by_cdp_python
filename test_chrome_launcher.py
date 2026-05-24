"""Chrome 启动工具单元测试"""

import unittest

from chrome_launcher import build_chrome_command


class ChromeLauncherTest(unittest.TestCase):
    """Chrome 启动工具测试用例"""

    def test_build_chrome_command_contains_cdp_arguments(self) -> None:
        """验证Chrome启动命令包含CDP参数"""
        command = build_chrome_command("chrome.exe", 9222, r"C:\chrome-profile")

        self.assertEqual(command[0], "chrome.exe")
        self.assertIn("--remote-debugging-port=9222", command)
        self.assertIn("--no-first-run", command)
        self.assertIn("--no-default-browser-check", command)
        self.assertIn(r"--user-data-dir=C:\chrome-profile", command)

    def test_build_chrome_command_supports_headless(self) -> None:
        """验证Chrome启动命令支持无头模式"""
        command = build_chrome_command("chrome.exe", 9222, r"C:\chrome-profile", headless=True)

        self.assertIn("--headless=new", command)


if __name__ == "__main__":
    unittest.main()
