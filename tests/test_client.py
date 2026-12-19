import asyncio
import uuid
from asyncio import IncompleteReadError, StreamReader, StreamWriter
from collections.abc import AsyncIterator, Awaitable, Callable

import pytest
from budgetgate import (
    BudgetExceeded,
    BudgetView,
    InvalidAmount,
    Store,
    UnknownKey,
    UnknownReservation,
)
from budgetgate.client import Client
from budgetgate.codecs import CODECS, JsonCodec
from budgetgate.framing import read_frame, write_frame
from budgetgate.gateway import Gateway
from budgetgate.messages import (
    HelloOk,
    ProtocolError,
    ReleaseOk,
    ReservationId,
    ViewOk,
)
from helpers import TIMEOUT, eventually

KEY = "test_key"


@pytest.fixture(params=list(CODECS.values()), ids=lambda c: c.FORMAT.decode())
async def client(
    gateway: Gateway, request: pytest.FixtureRequest
) -> AsyncIterator[Client]:
    """A connected client; once per codec; closed after the test."""
    async with await Client.connect(port=gateway.port, codec=request.param) as c:
        yield c


async def test_reserve_commit_view(client: Client) -> None:
    """A reservation and commit show up in view."""
    await client.set_limit(KEY, 25)
    reservation_id = await client.reserve(KEY, 15)
    await client.commit(reservation_id, 10)
    await client.reserve(KEY, 3)
    assert await client.view(KEY) == BudgetView(
        limit=25,
        used=13,
        committed=10,
        reserved=3,
    )


async def test_view_matches_local_store(client: Client, store: Store):
    await client.set_limit(KEY, 25)
    rid_1 = await client.reserve(KEY, 15)
    rid_2 = await client.reserve(KEY, 5)
    await client.commit(reservation_id=rid_1, actual=10)
    await client.release(reservation_id=rid_2)

    assert await client.view(KEY) == store.view(KEY)


ACTIONS: list[tuple[Callable[[Client], Awaitable[object]], type[Exception]]] = [
    (lambda c: c.reserve(KEY, 11), BudgetExceeded),
    (lambda c: c.view("missing"), UnknownKey),
    (lambda c: c.reserve(KEY, -1), InvalidAmount),
    (lambda c: c.release(ReservationId(uuid.uuid4())), UnknownReservation),
]


@pytest.mark.parametrize(
    ("action", "expected"), ACTIONS, ids=[exc.__name__ for _, exc in ACTIONS]
)
async def test_store_errors_raise_the_store_exception(
    client: Client,
    action: Callable[[Client], Awaitable[object]],
    expected: type[Exception],
) -> None:
    """Each store error arrives as the same exception a local Store raises"""
    with pytest.raises(expected):
        await action(client)


async def test_concurrent_calls_share_one_connection(client: Client) -> None:
    """Many tasks on one client each get their own reply."""
    ids = await asyncio.gather(*(client.reserve(KEY, 1) for _ in range(10)))

    assert len(set(ids)) == 10
    with pytest.raises(BudgetExceeded):
        await client.reserve(KEY, 1)


async def test_cannot_release_another_connections_reservation(
    gateway: Gateway,
) -> None:
    """Reservation belong to the connection that made them."""
    async with (
        await Client.connect(port=gateway.port) as owner,
        await Client.connect(port=gateway.port) as other,
    ):
        reservation_id = await owner.reserve(KEY, 1)

        with pytest.raises(UnknownReservation):
            await other.release(reservation_id)
        await owner.release(reservation_id)


async def test_closing_releases_reservations(gateway: Gateway, store: Store) -> None:
    """Disconnecting frees everything the client still held."""
    async with await Client.connect(port=gateway.port) as c:
        await c.reserve(KEY, 4)
        assert store.view(KEY).reserved == 4

    await eventually(lambda: store.view(KEY).reserved == 0)


async def test_call_after_gateway_closes_raises_connection_error(store: Store) -> None:
    """A dead connection surfaces a ConnectionError, not an asyncio interal."""
    async with Gateway(store, port=0) as gw:
        client = await Client.connect(port=gw.port)

    try:
        with pytest.raises(ConnectionError):
            await client.view(KEY)
    finally:
        await client.close()


class OtherFormatCodec(JsonCodec):
    FORMAT = b"X"


async def test_unsupported_format_is_rejected(gateway: Gateway) -> None:
    with pytest.raises(ConnectionError, match="rejected preamble"):
        await Client.connect(port=gateway.port, codec=OtherFormatCodec())


async def test_close_is_idempotent(gateway: Gateway) -> None:
    """Closing twice is harmless."""
    client = await Client.connect(port=gateway.port)
    await client.close()
    await client.close()


async def test_mismatched_reply_id_closes_the_client() -> None:
    """A reply for the wrong request means the stream is out of sync."""
    codec = JsonCodec()

    async def fake_gateway(reader: StreamReader, writer: StreamWriter) -> None:
        writer.write(await reader.readexactly(4))
        await read_frame(reader)
        await write_frame(writer, codec.encode_reply(HelloOk(id=1, version=1)))
        await read_frame(reader)
        await write_frame(writer, codec.encode_reply(ReleaseOk(id=999)))
        await reader.read()

    server = await asyncio.start_server(fake_gateway, "127.0.0.1", 0)
    async with server:
        port = server.sockets[0].getsockname()[1]
        async with await Client.connect(port=port) as c:
            with pytest.raises(ProtocolError, match="doesn't match"):
                await c.release(ReservationId(uuid.uuid4()))

            with pytest.raises(ConnectionError, match="Connect again"):
                async with asyncio.timeout(TIMEOUT):
                    await c.view(KEY)


async def test_cancelled_call_closes_the_client() -> None:
    """A call cancelled mid-flight leaves its reply unread, so the client must close."""
    codec = JsonCodec()

    async def slow_gateway(reader: StreamReader, writer: StreamWriter) -> None:
        writer.write(await reader.readexactly(4))
        await read_frame(reader)
        await write_frame(writer, codec.encode_reply(HelloOk(id=1, version=1)))

        while True:
            try:
                await read_frame(reader)
                await asyncio.sleep(0.2)
                await write_frame(
                    writer,
                    codec.encode_reply(
                        ViewOk(id=1, limit=1, used=0, committed=0, reserved=0)
                    ),
                )
            except IncompleteReadError, ConnectionError:
                break

    server = await asyncio.start_server(slow_gateway, "127.0.0.1", 0)

    async with server:
        port = server.sockets[0].getsockname()[1]
        async with await Client.connect(port=port) as c:
            with pytest.raises(TimeoutError):
                async with asyncio.timeout(0.05):
                    await c.view("key")

            with pytest.raises(ConnectionError):
                await c.view("key")
