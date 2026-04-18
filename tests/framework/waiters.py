from __future__ import annotations

import socket
import time
from typing import Callable


def wait_for_condition(
    predicate: Callable[[], bool],
    *,
    timeout_sec: float,
    poll_interval_sec: float,
    description: str,
) -> None:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        if predicate():
            return
        time.sleep(poll_interval_sec)
    raise TimeoutError(f"Timed out waiting for {description} after {timeout_sec:.2f}s")


def wait_for_tcp_port(
    host: str,
    port: int,
    *,
    timeout_sec: float,
    poll_interval_sec: float,
) -> None:
    def _probe() -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(poll_interval_sec)
            return sock.connect_ex((host, port)) == 0

    wait_for_condition(
        _probe,
        timeout_sec=timeout_sec,
        poll_interval_sec=poll_interval_sec,
        description=f"tcp {host}:{port}",
    )
