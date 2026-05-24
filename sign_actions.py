"""签名函数提升、注入和动作注册工具"""

import json
from pathlib import Path
from typing import Any, Dict

from cdp_core import evaluate_expression


JS_ENV_PATH = Path(__file__).resolve().parent / "js_env.js"
JS_ENV_VERIFY_PATH = Path(__file__).resolve().parent / "js_env_verify.js"

REG_ACTION_PATH = Path(__file__).resolve().parent / "reg_action.js"
REG_ACTION_VERIFY_PATH = Path(__file__).resolve().parent / "reg_action_verify.js"
REG_ACTION_CONTEXT_PATH = Path(__file__).resolve().parent / "reg_action_context.js"

PROMOTE_FUNC_PATH = Path(__file__).resolve().parent / "promote_func.js"
PROMOTE_FUNC_VERIFY_PATH = Path(__file__).resolve().parent / "promote_func_verify.js"


def read_js_source(js_path: str | None) -> str:
    """读取可选的外部JS源码"""
    if not js_path:
        return ""
    return Path(js_path).read_text(encoding="utf-8")


def parse_json_result(value: str, error_message: str) -> Dict[str, Any]:
    """解析页面返回的JSON字符串"""
    if not value:
        raise RuntimeError(f"{error_message}: empty result")
    try:
        return json.loads(value)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{error_message}: {value}") from exc


async def inspect_sign_register_context(ws) -> list[str]:
    """检查注册 sign 动作需要的页面上下文 允许为空"""
    validate_code = read_js_source(REG_ACTION_CONTEXT_PATH)
    if validate_code:
        result = await evaluate_expression(ws, validate_code)
        value = result.get("result", {}).get("value", "")
        context = parse_json_result(value, "sign 动作注册前置校验失败")
        print(f"[INFO] sign 动作注册前置校验结果: {value}")
        return context.get("missingItems", [])
    else:
        return []

async def register_sign_action(ws) -> None:
    """在页面上下文中注册 sign 动作"""
    missing_items = await inspect_sign_register_context(ws)
    if "demo" in missing_items or "demo.regAction" in missing_items:
        print("[WARN] demo 环境不存在，重新注入 js_env.js 后继续注册")
        await inject_js_env(ws)
        missing_items = await inspect_sign_register_context(ws)
    if missing_items:
        raise RuntimeError(f"sign 动作注册前置条件缺失: {', '.join(missing_items)}")
    register_code = read_js_source(REG_ACTION_PATH)
    result = await evaluate_expression(ws, register_code)
    value = result.get("result", {}).get("value", "")
    print(f"[INFO] sign 动作注册结果: {value}")
    await verify_sign_action(ws)


async def verify_sign_action(ws) -> None:
    """校验 sign 动作是否已成功注册"""
    verify_code = read_js_source(REG_ACTION_VERIFY_PATH)
    verify_result = await evaluate_expression(ws, verify_code)
    verify_value = verify_result.get("result", {}).get("value", "")
    print(f"[INFO] sign 动作校验结果: {verify_value}")
    verify_data = parse_json_result(verify_value, "sign 动作校验失败")
    if not verify_data.get("hasSignAction"):
        raise RuntimeError(f"sign 动作注册失败: {verify_value}")
    print("[SUCCESS] demo.regAction(\"sign\") 注册成功")


async def test_global_function(ws) -> None:
    """验证全局函数是否提升成功"""
    test_code = read_js_source(PROMOTE_FUNC_VERIFY_PATH)
    result = await evaluate_expression(ws, test_code)
    value = result.get("result", {}).get("value", "")
    print(f"[INFO] 测试结果: {value}")
    parsed = parse_json_result(value, "全局函数验证失败")
    if not parsed.get("success"):
        raise RuntimeError(f"全局函数验证失败: {parsed.get('message')}")
    print(f"[SUCCESS] sign.getBaseHeader(e).signatureStr = {parsed.get('signatureStr', '')}")


async def inject_js_env(ws) -> None:
    """向页面注入本地JS环境脚本并校验结果"""
    js_source = read_js_source(JS_ENV_PATH)
    await evaluate_expression(ws, js_source)
    verify_code = read_js_source(JS_ENV_VERIFY_PATH)
    result = await evaluate_expression(ws, verify_code)
    value = result.get("result", {}).get("value", "")
    print(f"[INFO] js_env.js 注入结果: {value}")
    parsed = parse_json_result(value, "js_env.js 注入失败")
    if not parsed.get("success"):
        raise RuntimeError(f"js_env.js 注入失败: {parsed.get('message', value)}")
    print("[SUCCESS] js_env.js 注入成功")


async def promote_sign_to_global(ws, pause_data: Dict[str, Any]) -> None:
    """在断点暂停上下文中将 sign 提升到全局"""
    call_frames = pause_data.get("params", {}).get("callFrames", [])
    if not call_frames:
        raise RuntimeError("调试暂停时未获取到调用栈")

    call_frame_id = call_frames[0]["callFrameId"]
    final_promote_code =  read_js_source(PROMOTE_FUNC_PATH)
    await evaluate_expression(ws, final_promote_code, call_frame_id=call_frame_id)
    print("[SUCCESS] 已在断点上下文中执行 sign 提升代码")
