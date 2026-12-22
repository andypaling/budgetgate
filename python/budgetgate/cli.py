import argparse
import asyncio
import logging
import os
import signal
import sys
from collections.abc import Sequence
from importlib.metadata import version
from typing import ClassVar

from budgetgate import InvalidAmount, Store
from budgetgate.codecs import CODECS
from budgetgate.gateway import DEFAULT_PORT, Gateway

LOG = logging.getLogger(__name__)
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)-18s %(message)s"
LOG_DATEFMT = "%Y-%m-%d %H:%M:%S"


class ColourFormatter(logging.Formatter):
    COLOURS: ClassVar[dict[int, str]] = {
        logging.DEBUG: "\033[2m",  # dim
        logging.INFO: "\033[32m",  # green
        logging.WARNING: "\033[33m",  # yellow
        logging.ERROR: "\033[31m",  # red
        logging.CRITICAL: "\033[1;31m",  # bold red
    }
    RESET = "\033[0m"

    def __init__(self, colour: bool) -> None:
        super().__init__(LOG_FORMAT, LOG_DATEFMT)
        self.colour = colour

    def format(self, record: logging.LogRecord) -> str:
        level = f"{record.levelname:<7}"
        if self.colour:
            level = f"{self.COLOURS.get(record.levelno, '')}{level}{self.RESET}"
        record = logging.makeLogRecord({**record.__dict__, "levelname": level})
        return super().format(record)


def _use_colour() -> bool:
    return sys.stderr.isatty() and not os.environ.get("NO_COLOR")


def _on_signal(sig: signal.Signals, stop: asyncio.Event) -> None:
    LOG.info("%s received", sig.name)
    stop.set()


def parse_limit(value: str) -> tuple[str, int]:
    """Parse KEY=AMOUNT, as given to --limit."""
    key, separator, amount = value.rpartition("=")
    if key == "" or separator == "":
        raise argparse.ArgumentTypeError(f"expected KEY=AMOUNT, got {value!r}")

    try:
        amount = int(amount)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"amount must be an integer, got {value!r}"
        ) from None

    return key, amount


def build_parser():
    parser = argparse.ArgumentParser(prog="budgetgate")
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help="run the gateway")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=DEFAULT_PORT)
    serve.add_argument(
        "--limit",
        type=parse_limit,
        action="append",
        default=[],
        metavar="KEY=AMOUNT",
        help="set a budget; repeat for more keys",
    )
    serve.add_argument(
        "--log-level",
        default=os.environ.get("BUDGETGATE_LOG_LEVEL", "INFO"),
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        type=str.upper,
        help="default: $BUDGETGATE_LOG_LEVEL or INFO",
    )
    return parser


async def serve(store: Store, host: str, port: int) -> None:
    """Run the gateway until SIGINT or SIGTERM"""
    async with Gateway(store, host=host, port=port) as gw:
        codecs = ", ".join(sorted(f.decode() for f in CODECS))
        LOG.info(
            "budgetgate %s listening on %s:%d (codecs: %s)",
            version("budgetgate"),
            host,
            gw.port,
            codecs,
        )

        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, _on_signal, sig, stop)
        await stop.wait()
        LOG.info("shutting down; closing client connections")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    handler = logging.StreamHandler()
    handler.setFormatter(ColourFormatter(colour=_use_colour()))
    logging.basicConfig(level=logging.WARNING, handlers=[handler])
    logging.getLogger("budgetgate").setLevel(args.log_level)

    store = Store()
    for key, amount in args.limit:
        try:
            store.set_limit(key, amount)
        except InvalidAmount as e:
            parser.error(f"--limit {key}={amount}: {e}")
        LOG.info("limit %s = %d", key, amount)

    asyncio.run(serve(store, args.host, args.port))
    LOG.info("stopped")
    return 0
