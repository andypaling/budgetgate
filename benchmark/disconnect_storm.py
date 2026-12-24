import argparse
import asyncio
import time

from budgetgate.client import Client
from budgetgate.codecs import CODECS

KEY = "disconnect-storm"


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=7878)
    parser.add_argument("--reservations", type=int, default=100_000)
    args = parser.parse_args()

    async with await Client.connect(port=args.port, codec=CODECS[b"P"]) as c:
        await c.set_limit(KEY, 2**62)
        start = time.monotonic()
        for _ in range(args.reservations):
            await c.reserve(KEY, 1)
        time_taken = time.monotonic() - start
        print(
            f"{args.reservations} reservations held ({time_taken:.1f}s); disconnecting"
        )


if __name__ == "__main__":
    asyncio.run(main())
