import asyncio
import multiprocessing
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

from budgetgate import BudgetExceeded, BudgetView, Store
from budgetgate.client import Client
from budgetgate.gateway import Gateway
from helpers import eventually

GATEWAY_KEY = "race_key"
GATEWAY_LIMIT = 100
LIMIT = 100
THREADS = 8
ATTEMPTS_PER_WORKER = 50
PROCESSES = 8
WAIT = 10.0


def reserve_ones(store: Store, barrier: threading.Barrier) -> list[uuid.UUID]:
    barrier.wait()
    won = []
    for _ in range(ATTEMPTS_PER_WORKER):
        try:
            won.append(store.reserve("test_key", 1))
        except BudgetExceeded:
            pass
    return won


def test_concurrent_reserves_never_exceed_limit() -> None:
    store = Store()
    store.set_limit("test_key", LIMIT)
    barrier = threading.Barrier(THREADS)

    with ThreadPoolExecutor(max_workers=THREADS) as pool:
        futures = [pool.submit(reserve_ones, store, barrier) for _ in range(THREADS)]
        won = [reservation_id for f in futures for reservation_id in f.result()]

    assert len(won) == LIMIT
    assert len(set(won)) == LIMIT
    assert store.view("test_key") == BudgetView(
        limit=LIMIT, used=LIMIT, committed=0, reserved=LIMIT
    )


def reserve_worker(port, start, hold, results) -> None:
    """Runs in a child process. Must be module level so spawn can import it."""

    async def run() -> None:
        wins = 0
        unexpected_errors = []

        async with await Client.connect(port=port) as c:
            start.wait(WAIT)
            for _ in range(ATTEMPTS_PER_WORKER):
                try:
                    await c.reserve(GATEWAY_KEY, 1)
                    wins += 1
                except BudgetExceeded:
                    pass
                except Exception as e:  # noqa: BLE001
                    unexpected_errors.append(repr(e))

            results.put((wins, unexpected_errors))
            hold.wait(WAIT)

    try:
        asyncio.run(run())
    except BaseException as e:
        results.put((0, [repr(e)]))
        raise


async def test_gateway_race_across_processes(gateway: Gateway, store: Store) -> None:
    """N processes race one gateway: exactly the limit is reserved,
    and everything is released when they disconnect"""
    store.set_limit(GATEWAY_KEY, GATEWAY_LIMIT)

    ctx = multiprocessing.get_context("spawn")
    start = ctx.Barrier(PROCESSES)
    hold = ctx.Barrier(PROCESSES + 1)
    results = ctx.Queue()

    processes = [
        ctx.Process(target=reserve_worker, args=(gateway.port, start, hold, results))
        for _ in range(PROCESSES)
    ]
    for process in processes:
        process.start()

    try:
        reports = [await asyncio.to_thread(results.get, True, WAIT) for _ in processes]

        assert [e for _, errors in reports for e in errors] == []
        assert sum(wins for wins, _ in reports) == GATEWAY_LIMIT
        assert store.view(GATEWAY_KEY).reserved == GATEWAY_LIMIT

        await asyncio.to_thread(hold.wait, WAIT)
    finally:
        for process in processes:
            await asyncio.to_thread(process.join, WAIT)
            if process.is_alive():
                process.kill()

    assert [p.exitcode for p in processes] == [0] * PROCESSES
    await eventually(lambda: store.view(GATEWAY_KEY).reserved == 0)
