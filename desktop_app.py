"""
AtmoSync Standalone Native Desktop Application Launcher
Author: Vikram Raj (Team Lead)
Ref: ITS/DA/1721
"""

import socket
import threading
import time
import urllib.request
import uvicorn
import webview

from backend.api import app


def get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def start_api_server(port: int) -> None:
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    server.run()


def wait_for_server(url: str, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1):
                return
        except Exception:
            time.sleep(0.2)
    raise RuntimeError("AtmoSync local API server failed to start within timeout.")


def main() -> None:
    port = get_free_port()
    base_url = f"http://127.0.0.1:{port}"

    server_thread = threading.Thread(target=start_api_server, args=(port,), daemon=True)
    server_thread.start()

    wait_for_server(f"{base_url}/api/overview")

    webview.create_window(
        title="AtmoSync | Urban Micro-Climate & UHI Command Center (ITS/DA/1721)",
        url=base_url,
        width=1360,
        height=860,
        min_size=(1024, 680),
    )
    webview.start()


if __name__ == "__main__":
    main()
