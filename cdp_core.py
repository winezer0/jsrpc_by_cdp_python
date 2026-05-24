"""CDP 基础连接与通用命令工具"""

import asyncio
import json
import time
from collections import defaultdict
from typing import Any, Dict, List, Optional

import websockets


_command_id = 0


def get_command_id() -> int:
    """获取唯一的命令ID"""
    global _command_id
    _command_id += 1
    return _command_id


class CdpClient:
    """维护CDP命令响应分发与事件缓存"""

    def __init__(self, ws) -> None:
        self.ws = ws
        self.pending_commands: Dict[int, asyncio.Future] = {}
        self.event_cache: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.event_waiters: Dict[str, List[asyncio.Future]] = defaultdict(list)
        self.receiver_task: Optional[asyncio.Task] = None

    async def start(self) -> None:
        """启动后台消息接收任务"""
        self.receiver_task = asyncio.create_task(self._receive_loop())

    async def close(self) -> None:
        """关闭后台消息接收任务"""
        if not self.receiver_task:
            return
        self.receiver_task.cancel()
        try:
            await self.receiver_task
        except asyncio.CancelledError:
            pass

    async def send_command(self, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """发送CDP命令并等待响应"""
        command_id = get_command_id()
        loop = asyncio.get_running_loop()
        future = loop.create_future()
        self.pending_commands[command_id] = future
        payload = {
            "id": command_id,
            "method": method,
            "params": params or {}
        }
        await self.ws.send(json.dumps(payload))
        data = await future
        if "error" in data:
            raise Exception(f"CDP命令执行失败: {data['error']}")
        return data.get("result", {})

    async def wait_event(self, method: str, timeout: float = 30) -> Dict[str, Any]:
        """等待指定CDP事件"""
        loop = asyncio.get_running_loop()
        future = loop.create_future()
        self.event_waiters[method].append(future)
        return await asyncio.wait_for(future, timeout=timeout)

    def get_events(self, method: str) -> List[Dict[str, Any]]:
        """获取指定方法名的事件缓存"""
        return list(self.event_cache.get(method, []))

    async def _receive_loop(self) -> None:
        """循环读取WebSocket消息并分发"""
        while True:
            response = await self.ws.recv()
            data = json.loads(response)
            command_id = data.get("id")
            if command_id in self.pending_commands:
                future = self.pending_commands.pop(command_id)
                if not future.done():
                    future.set_result(data)
                continue
            method = data.get("method")
            if not method:
                continue
            self.event_cache[method].append(data)
            waiters = self.event_waiters.get(method, [])
            if waiters:
                future = waiters.pop(0)
                if not future.done():
                    future.set_result(data)


async def send_cdp_command(ws, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """发送CDP命令并等待对应响应"""
    if isinstance(ws, CdpClient):
        return await ws.send_command(method, params)

    command_id = get_command_id()
    payload = {
        "id": command_id,
        "method": method,
        "params": params or {}
    }
    await ws.send(json.dumps(payload))

    while True:
        response = await ws.recv()
        data = json.loads(response)
        if data.get("id") != command_id:
            continue
        if "error" in data:
            raise Exception(f"CDP命令执行失败: {data['error']}")
        return data.get("result", {})


async def get_browser_debugger_url(port: int) -> str:
    """获取浏览器级别的调试地址"""
    import urllib.request
    with urllib.request.urlopen(f"http://localhost:{port}/json/version") as response:
        data = json.loads(response.read().decode("utf-8"))
        return data["webSocketDebuggerUrl"]


async def list_targets(port: int) -> List[Dict[str, Any]]:
    """获取全部调试目标"""
    import urllib.request
    with urllib.request.urlopen(f"http://localhost:{port}/json/list") as response:
        return json.loads(response.read().decode("utf-8"))


async def get_or_create_page_ws_url(port: int, target_url: str) -> str:
    """获取可用的页面级别WebSocket地址"""
    targets = await list_targets(port)
    for target in targets:
        if target.get("type") == "page" and target.get("url") == target_url:
            return target["webSocketDebuggerUrl"]

    browser_ws_url = await get_browser_debugger_url(port)
    async with websockets.connect(browser_ws_url) as browser_ws:
        result = await send_cdp_command(browser_ws, "Target.createTarget", {"url": "about:blank"})
        target_id = result["targetId"]

    targets = await list_targets(port)
    for target in targets:
        if target.get("id") == target_id and target.get("type") == "page":
            return target["webSocketDebuggerUrl"]
    raise RuntimeError("无法创建页面调试目标")


async def enable_cdp_domains(ws) -> None:
    """启用页面、运行时与调试器域"""
    await send_cdp_command(ws, "Page.enable")
    await send_cdp_command(ws, "Runtime.enable")
    await send_cdp_command(ws, "Debugger.enable")
    await send_cdp_command(ws, "Network.enable")
    print("[INFO] 已启用 Page、Runtime、Debugger、Network 域")


async def navigate_to_url(ws, url: str, timeout: int = 30) -> None:
    """导航到目标页面并等待加载完成"""
    print(f"[INFO] 正在打开页面: {url}")
    await send_cdp_command(ws, "Page.navigate", {"url": url})
    await wait_for_page_load(ws, timeout=timeout)
    print("[SUCCESS] 页面加载完成")


async def wait_for_page_load(ws, timeout: int = 30) -> None:
    """等待页面加载完成"""
    start_time = time.time()
    while time.time() - start_time < timeout:
        try:
            result = await send_cdp_command(ws, "Runtime.evaluate", {
                "expression": "document.readyState",
                "returnByValue": True
            })
            if result.get("result", {}).get("value") == "complete":
                return
        except Exception:
            pass
        await asyncio.sleep(0.5)
    raise TimeoutError("页面加载超时")


async def set_precise_breakpoint(ws, script_url: str, line_number: int, column_number: int) -> Dict[str, Any]:
    """按脚本URL与行列号设置精确断点"""
    result = await send_cdp_command(ws, "Debugger.setBreakpointByUrl", {
        "lineNumber": line_number,
        "columnNumber": column_number,
        "url": script_url
    })
    print(f"[SUCCESS] 断点设置成功: {result.get('breakpointId')}")
    return result


async def wait_for_debug_pause(ws, timeout: int = 30) -> Dict[str, Any]:
    """等待断点触发暂停"""
    print(f"[INFO] 等待调试器暂停，超时 {timeout} 秒")
    if isinstance(ws, CdpClient):
        return await ws.wait_event("Debugger.paused", timeout=timeout)

    start_time = time.time()
    while time.time() - start_time < timeout:
        try:
            response = await asyncio.wait_for(ws.recv(), timeout=1.0)
        except asyncio.TimeoutError:
            continue
        data = json.loads(response)
        if data.get("method") == "Debugger.paused":
            return data
    raise TimeoutError("等待调试器暂停超时")


async def evaluate_expression(ws, expression: str, call_frame_id: Optional[str] = None) -> Dict[str, Any]:
    """在页面或暂停上下文中执行表达式"""
    if call_frame_id:
        return await send_cdp_command(ws, "Debugger.evaluateOnCallFrame", {
            "callFrameId": call_frame_id,
            "expression": expression,
            "returnByValue": True,
            "silent": False
        })

    return await send_cdp_command(ws, "Runtime.evaluate", {
        "expression": expression,
        "returnByValue": True,
        "includeCommandLineAPI": True
    })


async def resume_execution(ws) -> None:
    """恢复浏览器执行"""
    await send_cdp_command(ws, "Debugger.resume")
    print("[SUCCESS] 已发送 Debugger.resume")


async def keep_browser_alive(seconds: int = 10) -> None:
    """保持浏览器运行以便观察结果"""
    print(f"[INFO] 保持连接 {seconds} 秒以观察浏览器状态")
    await asyncio.sleep(seconds)
