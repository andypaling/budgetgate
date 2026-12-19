import uuid

import pytest

pytest.importorskip("google.protobuf")

from budgetgate.codecs._proto.budgetgate.v1 import budgetgate_pb2 as pb
from budgetgate.codecs.protobuf import _CODE_TO_PB, ProtobufCodec
from budgetgate.messages import (
    BaseReply,
    Commit,
    CommitOk,
    ErrorReply,
    Hello,
    HelloOk,
    ProtocolError,
    ProtocolErrorCode,
    Release,
    ReleaseOk,
    Reply,
    Request,
    ReservationId,
    Reserve,
    ReserveOk,
    SetLimit,
    SetLimitOk,
    View,
    ViewOk,
)

codec = ProtobufCodec()
RID = ReservationId(uuid.uuid4())

REQUESTS: list[Request] = [
    Hello(id=1, version=1),
    SetLimit(id=2, key="k", limit=100),
    Reserve(id=3, key="k", amount=10),
    Commit(id=4, reservation_id=RID, actual=7),
    Release(id=5, reservation_id=RID),
    View(id=6, key="k"),
]

REPLIES: list[Reply] = [
    HelloOk(id=1, version=1),
    SetLimitOk(id=2),
    ReserveOk(id=3, reservation_id=RID),
    CommitOk(id=4),
    ReleaseOk(id=5),
    ViewOk(id=6, limit=100, used=10, committed=7, reserved=3),
    ErrorReply(id=7, code=ProtocolErrorCode.BUDGET_EXCEEDED, message="no"),
    ErrorReply(id=None, code=ProtocolErrorCode.BAD_REQUEST, message="unreadable"),
]


@pytest.mark.parametrize("request_", REQUESTS, ids=lambda r: type(r).__name__)
def test_request_round_trip(request_: Request) -> None:
    assert codec.decode_request(codec.encode_request(request_)) == request_


@pytest.mark.parametrize("reply", REPLIES, ids=lambda r: f"{type(r).__name__}-{r.id}")
def test_reply_round_trip(reply: Reply) -> None:
    # An error reply decodes as ErrorReply whatever was expected.
    expected = type(reply) if isinstance(reply, BaseReply) else ViewOk
    assert codec.decode_reply(codec.encode_reply(reply), expected) == reply


@pytest.mark.parametrize(
    ("payload", "request_id"),
    [
        (b"\xff\xff\xff", None),
        (pb.Request(id=5).SerializeToString(), 5),
        (
            pb.Request(
                id=6, release=pb.Release(reservation_id=b"x" * 15)
            ).SerializeToString(),
            6,
        ),
    ],
    ids=["garbage", "no-op", "short-reservation-id"],
)
def test_bad_request_is_rejected(payload: bytes, request_id: int | None) -> None:
    with pytest.raises(ProtocolError) as exc:
        codec.decode_request(payload)

    assert exc.value.code == ProtocolErrorCode.BAD_REQUEST
    assert exc.value.request_id == request_id


@pytest.mark.parametrize(
    "payload",
    [
        b"\xff\xff\xff",
        pb.Reply(reserve_ok=pb.ReserveOk(reservation_id=RID.bytes)).SerializeToString(),
        pb.Reply(id=1).SerializeToString(),
        codec.encode_reply(ViewOk(id=1, limit=1, used=0, committed=0, reserved=0)),
    ],
    ids=["garbage", "success-without-id", "no-result", "wrong-reply-type"],
)
def test_bad_reply_is_rejected(payload: bytes) -> None:
    with pytest.raises(ProtocolError):
        codec.decode_reply(payload, ReserveOk)


def test_unknown_error_code_is_unrecognised() -> None:
    """A code from a newer server decodes, keeping its message."""
    # Reply{id=1, error{code=42, message="m"}}: 42 is no code in our schema
    payload = bytes.fromhex("08 01 7a 05 08 2a 12 01 6d")

    assert codec.decode_reply(payload, ViewOk) == ErrorReply(
        id=1, code=ProtocolErrorCode.UNRECOGNISED, message="m"
    )


def test_every_server_error_code_is_mapped() -> None:
    """UNRECOGNISED is client-side only; every other code must have a wire value."""
    server_codes = set(ProtocolErrorCode) - {ProtocolErrorCode.UNRECOGNISED}

    assert set(_CODE_TO_PB) == server_codes
    assert len(set(_CODE_TO_PB.values())) == len(_CODE_TO_PB)  # no two share a value


def test_error_reply_wire_bytes() -> None:
    """Golden bytes: fails if a field number or enum value in the schema changes."""
    reply = ErrorReply(id=3, code=ProtocolErrorCode.BUDGET_EXCEEDED, message="no")

    assert codec.encode_reply(reply) == bytes.fromhex("08 03 7a 06 08 04 12 02 6e 6f")
