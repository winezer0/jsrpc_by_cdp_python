"""Chrome CDP 服务检测与启动工具"""

import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import List


DEFAULT_CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
DEFAULT_USER_DATA_DIR = r"C:\chrome-debug-profile"


def is_cdp_server_ready(port: int, timeout: float = 2.0) -> bool:
    """检测本地CDP HTTP服务是否可访问"""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=timeout) as response:
            return response.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def build_chrome_command(chrome_path: str, port: int, user_data_dir: str, headless: bool = False) -> List[str]:
    """构建Chrome CDP启动命令"""
    command = [
        chrome_path,
        f"--remote-debugging-port={port}",
        "--no-first-run",
        "--no-default-browser-check",
        f"--user-data-dir={user_data_dir}"
    ]
    if headless:
        command.append("--headless=new")
    return command


def start_chrome_with_cdp(chrome_path: str, port: int, user_data_dir: str, headless: bool = False) -> subprocess.Popen:
    """启动带CDP参数的Chrome进程"""
    if not Path(chrome_path).exists():
        raise FileNotFoundError(f"Chrome executable not found: {chrome_path}")
    Path(user_data_dir).mkdir(parents=True, exist_ok=True)
    command = build_chrome_command(chrome_path, port, user_data_dir, headless=headless)
    return subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def ensure_chrome_cdp_server(
    port: int,
    chrome_path: str = DEFAULT_CHROME_PATH,
    user_data_dir: str = DEFAULT_USER_DATA_DIR,
    startup_timeout: int = 15,
    headless: bool = False
) -> None:
    """确保Chrome CDP服务已启动并可访问"""
    if is_cdp_server_ready(port):
        print(f"[SUCCESS] CDP服务已就绪: http://127.0.0.1:{port}")
        return

    print(f"[WARN] CDP服务未启动: http://127.0.0.1:{port}")
    print(f"[INFO] 正在启动Chrome: {chrome_path}")
    start_chrome_with_cdp(chrome_path, port, user_data_dir, headless=headless)
    deadline = time.time() + startup_timeout
    while time.time() < deadline:
        if is_cdp_server_ready(port):
            print(f"[SUCCESS] CDP服务启动成功: http://127.0.0.1:{port}")
            return
        time.sleep(1)
    raise TimeoutError(f"Chrome CDP服务启动超时: http://127.0.0.1:{port}")
