import asyncio
import re
import signal
import sys

import pytest
from budgetgate.cli import build_parser
from budgetgate.client import Client


def test_limits_are_parsed() -> None:
    args = build_parser().parse_args(["serve", "--limit", "a=10", "--limit", "b:c=5"])
    assert args.limit == [("a", 10), ("b:c", 5)]


@pytest.mark.parametrize("bad", ["a", "=5", "a=x", "a=1.5"])
def test_bad_limit_is_usage_error(bad: str) -> None:
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(["serve", "--limit", bad])

    assert exc.value.code == 2


async def test_serve_runs_and_stops_on_sigterm() -> None:
    """Start the real CLI, use it, stop it the way Docker/systemd would"""
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "budgetgate",
        "serve",
        "--port",
        "0",
        "--limit",
        "k=100",
        stderr=asyncio.subprocess.PIPE,
    )
    assert proc.stderr is not None

    try:
        async with asyncio.timeout(10):
            while True:
                line = (await proc.stderr.readline()).decode()
                assert line, "gateway exited before it was listening"
                if match := re.search(r"listening on \S+:(\d+)", line):
                    break

        port = int(match[1])

        async with await Client.connect(port=port) as c:
            assert (await c.view("k")).limit == 100

        proc.send_signal(signal.SIGTERM)
        async with asyncio.timeout(10):
            assert await proc.wait() == 0

    finally:
        if proc.returncode is None:
            proc.kill()
