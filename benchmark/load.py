import argparse
import asyncio
import statistics
import time
from collections.abc import Awaitable

from budgetgate.client import Client
from budgetgate.codecs import CODECS
from budgetgate.gateway import DEFAULT_PORT

KEY = "load-test"
LARGE_LIMIT = 2**62


async def worker(host: str, port: int, codec: str, deadline: float) -> list[int]:
    """One connection's loop - returns every request's latency in nanosecnds."""
    latencies: list[int] = []
    async with await Client.connect(host, port, codec=CODECS[codec.encode()]) as c:
        while time.monotonic() < deadline:
            reservation_id = await timed(latencies, c.reserve(KEY, 1))
            await timed(latencies, c.commit(reservation_id, 1))

    return latencies


async def timed[T](latencies: list[int], call: Awaitable[T]) -> T:
    op_start = time.perf_counter_ns()
    result = await call
    op_end = time.perf_counter_ns()
    latencies.append(op_end - op_start)
    return result


def report(latencies: list[int], codec: str, connections: int, duration: float) -> str:
    rps = len(latencies) / duration
    q = statistics.quantiles(latencies, n=1000)
    us = 1_000  # ns per us
    return (
        f"codec={codec} connections={connections} rps={rps:,.0f} "
        f"p50={q[499] / us:.0f}us p99={q[989] / us:.0f}us p99.9={q[998] / us:.0f}us max={max(latencies) / us:.0f}us"
    )


async def main() -> None:
    """Closed-loop load test: N connections each loop reserve -> commit"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--connections", type=int, default=8)
    parser.add_argument("--duration", type=float, default=5.0, help="seconds")
    parser.add_argument("--codec", choices=["J", "P"], default="J")
    args = parser.parse_args()

    async with await Client.connect(args.host, args.port) as c:
        await c.set_limit(KEY, LARGE_LIMIT)

    deadline = time.monotonic() + args.duration
    per_connection = await asyncio.gather(
        *(
            worker(args.host, args.port, args.codec, deadline)
            for _ in range(args.connections)
        )
    )
    latencies = [x for result in per_connection for x in result]

    print(report(latencies, args.codec, args.connections, args.duration))


if __name__ == "__main__":
    asyncio.run(main())
