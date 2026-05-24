"""
Chrome DevTools Protocol (CDP) 浏览器操作脚本

功能说明:
1. 通过CDP连接浏览器页面目标
2. 打开指定网页
3. 在目标脚本中设置XHR断点并拦截脚本内容
4. 在脚本内容中查找目标代码并设置精确断点
5. 刷新页面触发断点后执行JS代码提升函数权限
6. 恢复浏览器执行
7. 保留浏览器继续运行

使用方法:
    python cdp_browser_ops.py --port 9222 --url https://xxx.com/
"""

import argparse
import asyncio

import websockets

from chrome_launcher import DEFAULT_CHROME_PATH, DEFAULT_USER_DATA_DIR, ensure_chrome_cdp_server
from cdp_core import (
    CdpClient,
    enable_cdp_domains,
    get_or_create_page_ws_url,
    keep_browser_alive,
    navigate_to_url,
    resume_execution,
    send_cdp_command,
    set_precise_breakpoint,
    wait_for_debug_pause,
)
from script_locator import prepare_precise_breakpoint
from sign_actions import inject_js_env, promote_sign_to_global, register_sign_action, test_global_function


async def main() -> None:
    """主执行流程"""
    parser = argparse.ArgumentParser(description="CDP浏览器操作脚本")
    parser.add_argument("--port", type=int, default=9222, help="CDP调试端口")
    parser.add_argument("--url", type=str, required=True, help="目标URL")
    parser.add_argument("--script", type=str, default="app.*.js", help="目标脚本匹配模式")
    parser.add_argument("--pattern", type=str, default='a=p["a"]', help="目标代码片段")
    parser.add_argument("--page-load-timeout", type=int, default=60, help="页面加载超时时间，单位秒")
    parser.add_argument("--chrome-path", type=str, default=DEFAULT_CHROME_PATH, help="Chrome浏览器可执行文件路径")
    parser.add_argument("--user-data-dir", type=str, default=DEFAULT_USER_DATA_DIR, help="Chrome用户数据目录")
    parser.add_argument("--chrome-startup-timeout", type=int, default=15, help="Chrome CDP服务启动超时时间，单位秒")
    parser.add_argument("--headless", action="store_true", help="以无头模式启动Chrome")
    args = parser.parse_args()

    print("=" * 60)
    print("Chrome CDP 浏览器操作脚本")
    print("=" * 60)

    try:
        print(f"\n[步骤0] 检测Chrome CDP服务 (端口: {args.port})")
        ensure_chrome_cdp_server(
            args.port,
            chrome_path=args.chrome_path,
            user_data_dir=args.user_data_dir,
            startup_timeout=args.chrome_startup_timeout,
            headless=args.headless
        )

        print(f"\n[步骤1] 连接Chrome CDP (端口: {args.port})")
        page_ws_url = await get_or_create_page_ws_url(args.port, args.url)
        print(f"[SUCCESS] 获取到页面级WebSocket URL: {page_ws_url}")

        async with websockets.connect(page_ws_url, max_size=None) as ws:
            print("[SUCCESS] 已连接到页面目标")
            cdp = CdpClient(ws)
            await cdp.start()

            try:
                print("\n[步骤2] 启用CDP域")
                await enable_cdp_domains(cdp)

                print("\n[步骤3] 打开目标网页")
                await navigate_to_url(cdp, args.url, timeout=args.page_load_timeout)
                await asyncio.sleep(3)

                print("\n[步骤4] 查找脚本并设置精确断点")
                script_url, line_number, column_number = await prepare_precise_breakpoint(
                    cdp,
                    args.script,
                    args.pattern
                )
                await set_precise_breakpoint(cdp, script_url, line_number, column_number)

                print("\n[步骤5] 刷新页面触发断点")
                await send_cdp_command(cdp, "Page.reload", {"ignoreCache": False})
                pause_data = await wait_for_debug_pause(cdp, timeout=30)
                print("[SUCCESS] 成功触发断点")

                print("\n[步骤6] 在断点处执行JS代码")
                await promote_sign_to_global(cdp, pause_data)
                await test_global_function(cdp)
                await inject_js_env(cdp)
                await register_sign_action(cdp)

                print("\n[步骤7] 恢复浏览器执行")
                await resume_execution(cdp)

                print("\n" + "=" * 60)
                print("[SUCCESS] 所有操作完成")
                print("[INFO] 浏览器将继续运行，不会被关闭")
                print("=" * 60)
                await keep_browser_alive(10)
            finally:
                await cdp.close()

    except Exception as exc:
        print(f"\n[ERROR] 执行过程中出错: {exc}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
