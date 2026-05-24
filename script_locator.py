"""页面脚本定位与断点坐标计算工具"""

import asyncio
import fnmatch
import json
import time
from typing import Any, Dict, List, Tuple

import httpx

from cdp_core import CdpClient, send_cdp_command, wait_for_page_load


def find_breakpoint_location(script_source: str, search_pattern: str) -> Tuple[int, int]:
    """从脚本源码中定位断点行列号"""
    pattern_index = script_source.find(search_pattern)
    if pattern_index < 0:
        raise ValueError(f"未找到目标代码: {search_pattern}")

    line_number = script_source.count("\n", 0, pattern_index)
    last_newline = script_source.rfind("\n", 0, pattern_index)
    column_number = pattern_index if last_newline < 0 else pattern_index - last_newline - 1
    return line_number, column_number


async def collect_parsed_scripts(ws, timeout: int = 5) -> Dict[str, str]:
    """收集已解析脚本的 URL 与 scriptId 映射"""
    await send_cdp_command(ws, "Runtime.evaluate", {
        "expression": "window.location.href",
        "returnByValue": True
    })
    if isinstance(ws, CdpClient):
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                await ws.wait_event("Debugger.scriptParsed", timeout=0.2)
            except asyncio.TimeoutError:
                continue
        return build_script_map_from_events(ws.get_events("Debugger.scriptParsed"))

    start_time = time.time()
    parsed_scripts: Dict[str, str] = {}

    while time.time() - start_time < timeout:
        try:
            response = await asyncio.wait_for(ws.recv(), timeout=0.2)
        except asyncio.TimeoutError:
            continue
        data = json.loads(response)
        if data.get("method") != "Debugger.scriptParsed":
            continue
        params = data.get("params", {})
        script_id = params.get("scriptId")
        script_url = params.get("url")
        if script_id and script_url:
            parsed_scripts[script_url] = script_id
    return parsed_scripts


def build_script_map_from_events(events: List[Dict[str, Any]]) -> Dict[str, str]:
    """从 scriptParsed 事件列表构建 URL 与 scriptId 映射"""
    parsed_scripts: Dict[str, str] = {}
    for event in events:
        params = event.get("params", {})
        script_id = params.get("scriptId")
        script_url = params.get("url")
        if script_id and script_url:
            parsed_scripts[script_url] = script_id
    return parsed_scripts


def print_script_debug_info(title: str, script_items: List[str]) -> None:
    """输出脚本调试信息"""
    print(f"[INFO] {title} 数量: {len(script_items)}")
    for item in script_items:
        print(f"[INFO]   {item}")


async def get_script_source_from_debugger(ws, script_id: str) -> str:
    """通过 CDP Debugger.getScriptSource 获取脚本源码"""
    result = await send_cdp_command(ws, "Debugger.getScriptSource", {"scriptId": script_id})
    script_source = result.get("scriptSource", "")
    if not script_source:
        raise RuntimeError(f"未获取到脚本源码: {script_id}")
    return script_source


async def fetch_script_source_via_httpx(script_url: str) -> str:
    """通过 httpx 兜底获取脚本源码"""
    async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as client:
        response = await client.get(script_url)
        response.raise_for_status()
        return response.text


async def collect_script_urls(ws) -> List[str]:
    """提取页面中的脚本地址列表"""
    result = await send_cdp_command(ws, "Runtime.evaluate", {
        "expression": """
            Array.from(document.getElementsByTagName('script'))
                .map(item => item.src)
                .filter(Boolean)
        """,
        "returnByValue": True
    })
    return result.get("result", {}).get("value", [])


def match_script_url(script_url: str, script_pattern: str) -> bool:
    """判断脚本地址是否匹配目标模式"""
    normalized_url = script_url.lower()
    normalized_pattern = script_pattern.lower()
    return fnmatch.fnmatch(normalized_url, f"*{normalized_pattern}*")


async def prepare_precise_breakpoint(ws, url_pattern: str, search_pattern: str) -> Tuple[str, int, int]:
    """查找目标脚本并计算精确断点位置"""
    for attempt in range(2):
        if attempt == 1:
            print("[WARN] 首次未拿到 scriptId，自动刷新页面后重试")
            await send_cdp_command(ws, "Page.reload", {"ignoreCache": False})
            await wait_for_page_load(ws)
            await asyncio.sleep(2)

        parsed_scripts = await collect_parsed_scripts(ws)
        script_urls = await collect_script_urls(ws)
        parsed_script_urls = list(parsed_scripts.keys())

        print_script_debug_info("页面 script 标签中的 JS", script_urls)
        print_script_debug_info("Debugger.scriptParsed 捕获的 JS", parsed_script_urls)

        for script_url in script_urls:
            if match_script_url(script_url, url_pattern):
                print(f"[SUCCESS] 找到目标脚本: {script_url}")
                script_id = parsed_scripts.get(script_url)
                if not script_id:
                    print(f"[WARN] 未匹配到 scriptId，目标脚本: {script_url}")
                    print("[WARN] 回退使用 httpx 获取脚本源码")
                    script_source = await fetch_script_source_via_httpx(script_url)
                    print("[INFO] 本次使用的是 httpx 源码")
                else:
                    script_source = await get_script_source_from_debugger(ws, script_id)
                    print("[INFO] 本次使用的是 CDP 源码")
                line_number, column_number = find_breakpoint_location(script_source, search_pattern)
                print(f"[INFO] 断点位置: line={line_number}, column={column_number}")
                return script_url, line_number, column_number
    raise RuntimeError(f"未找到目标脚本: {url_pattern}")
