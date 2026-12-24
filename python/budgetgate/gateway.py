import asyncio
import contextlib
import itertools
import logging
import time
from types import TracebackType
from typing import Self

from budgetgate import Store
from budgetgate.codecs import CODECS, DEFAULT_FORMAT, ServerCodec
from budgetgate.framing import (
    BadPreamble,
    FrameTooLarge,
    read_frame,
    read_preamble,
    write_frame,
    write_preamble,
)
from budgetgate.messages import ErrorReply, ProtocolError, ProtocolErrorCode
from budgetgate.session import Session

LOG = logging.getLogger(__name__)
_conn_ids = itertools.count(1)

DEFAULT_PORT = 7878


class Gateway:
    def __init__(
        self, store: Store, host: str = "127.0.0.1", port: int = DEFAULT_PORT
    ) -> None:
        self._store = store
        self._host = host
        self._port = port
        self._server: asyncio.Server | None = None
        self._handlers: set[asyncio.Task[None]] = set()

    async def __aenter__(self) -> Self:
        if self._server is not None:
            raise RuntimeError("gateway already started")
        self._server = await asyncio.start_server(
            self._handle_connection, self._host, self._port
        )
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        server, self._server = self._server, None

        if server is None:
            return

        server.close()
        server.close_clients()
        await server.wait_closed()
        await asyncio.gather(*self._handlers, return_exceptions=True)

    @property
    def port(self) -> int:
        if self._server is None:
            raise RuntimeError("gateway not started")
        return self._server.sockets[0].getsockname()[1]

    async def serve_forever(self) -> None:

        if self._server is None:
            raise RuntimeError("gateway not started")
        await self._server.serve_forever()

    async def _handle_connection(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        task = asyncio.current_task()
        assert task is not None
        self._handlers.add(task)
        session = Session(self._store)
        peer = writer.get_extra_info("peername")
        prefix = f"conn={next(_conn_ids)} peer={_fmt_peer(peer)}"
        started = time.monotonic()
        requests = 0
        LOG.debug("%s opened", prefix)
        try:
            try:
                fmt = await read_preamble(reader)
                codec: ServerCodec = CODECS[fmt]
            except (BadPreamble, KeyError) as e:
                LOG.warning("%s rejected preamble: %s", prefix, e)
                await write_preamble(writer, DEFAULT_FORMAT)
                return
            await write_preamble(writer, codec.FORMAT)

            while True:
                try:
                    payload = await read_frame(reader)
                except FrameTooLarge as e:
                    LOG.warning("%s %s; closing", prefix, e)
                    reply = ErrorReply(
                        id=None, code=ProtocolErrorCode.BAD_REQUEST, message=str(e)
                    )
                    await write_frame(writer, codec.encode_reply(reply))
                    break

                try:
                    request = codec.decode_request(payload)
                except ProtocolError as e:
                    reply = ErrorReply.from_protocol_error(e)
                else:
                    reply = session.handle(request)
                requests += 1

                await write_frame(writer, codec.encode_reply(reply))
                if session.should_close:
                    break
        except ConnectionError, asyncio.IncompleteReadError:
            pass  # client went away: between frames, mid-frame or mid-preamble
        except Exception:
            LOG.exception("%s failed", prefix)
        finally:
            released = await session.close()
            LOG.info(
                "%s closed after %.1fs: %d requests, released %d reservations",
                prefix,
                time.monotonic() - started,
                requests,
                released,
            )
            writer.close()
            with contextlib.suppress(ConnectionError):
                await writer.wait_closed()
            self._handlers.discard(task)


def _fmt_peer(peer: object) -> str:
    """`host:port` for TCP peers, raw value for anything else (unix sockets for example)"""
    if isinstance(peer, tuple) and len(peer) >= 2:
        return f"{peer[0]}:{peer[1]}"
    return str(peer)
