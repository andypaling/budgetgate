import platform
import sys
import timeit
import uuid
from collections.abc import Callable

from budgetgate.codecs import CODECS
from budgetgate.messages import (
    BaseReply,
    Commit,
    ErrorReply,
    ProtocolErrorCode,
    Reply,
    Request,
    ReservationId,
    Reserve,
    ReserveOk,
    View,
    ViewOk,
)

NUMBER = 50_000
REPEAT = 5

RID = ReservationId(uuid.uuid4())

REQUESTS: dict[str, Request] = {
    "reserve": Reserve(id=42, key="team-a:monthly", amount=1250),
    "commit": Commit(id=43, reservation_id=RID, actual=1100),
    "view": View(id=44, key="team-a:monthly"),
}
REPLIES: dict[str, Reply] = {
    "reserve_ok": ReserveOk(id=42, reservation_id=RID),
    "view_ok": ViewOk(id=44, limit=100_000, used=1100, committed=1100, reserved=0),
    "error": ErrorReply(
        id=45, code=ProtocolErrorCode.BUDGET_EXCEEDED, message="budget exceeded"
    ),
}

HEADER: Row = [
    "message",
    "JSON bytes",
    "protobuf bytes",
    "saving",
    "JSON encode micro seconds",
    "protobuf encode micro seconds",
    "JSON decode micro seconds",
    "protobuf decode micro seconds",
]

Row = list[str]


def request_row(name: str, msg: Request) -> Row:
    json_codec, pb_codec = CODECS[b"J"], CODECS[b"P"]
    json_payload = json_codec.encode_request(msg)
    pb_payload = pb_codec.encode_request(msg)

    saving = 1 - len(pb_payload) / len(json_payload)

    return [
        name,
        str(len(json_payload)),
        str(len(pb_payload)),
        f"{saving:.0%}",
        f"{per_operation_us(lambda: json_codec.encode_request(msg)):.2f}",
        f"{per_operation_us(lambda: pb_codec.encode_request(msg)):.2f}",
        f"{per_operation_us(lambda: json_codec.decode_request(json_payload)):.2f}",
        f"{per_operation_us(lambda: pb_codec.decode_request(pb_payload)):.2f}",
    ]


def reply_row(name: str, reply: Reply) -> Row:
    json_codec, pb_codec = CODECS[b"J"], CODECS[b"P"]
    json_payload = json_codec.encode_reply(reply)
    pb_payload = pb_codec.encode_reply(reply)
    expected = type(reply) if isinstance(reply, BaseReply) else ViewOk

    saving = 1 - len(pb_payload) / len(json_payload)

    return [
        name,
        str(len(json_payload)),
        str(len(pb_payload)),
        f"{saving:.0%}",
        f"{per_operation_us(lambda: json_codec.encode_reply(reply)):.2f}",
        f"{per_operation_us(lambda: pb_codec.encode_reply(reply)):.2f}",
        f"{per_operation_us(lambda: json_codec.decode_reply(json_payload, expected)):.2f}",
        f"{per_operation_us(lambda: pb_codec.decode_reply(pb_payload, expected)):.2f}",
    ]


def per_operation_us(fn: Callable[[], object]) -> float:
    """Microseconds per call.

    Take the minimum, not mean as slower runs are noise from other processes, GC pauses etc.
    Therefore, the fastest run is closest to true cost"""

    return min(timeit.repeat(fn, number=NUMBER, repeat=REPEAT)) / NUMBER * 1e6


def main() -> None:
    codecs = CODECS
    if b"P" not in codecs:
        print("Protobuf not available, install with: uv sync --extra protobuf")
        sys.exit(1)

    rows = [request_row(name, msg) for name, msg in REQUESTS.items()]
    rows.extend([reply_row(name, msg) for name, msg in REPLIES.items()])

    print("| " + " | ".join(HEADER) + " | ")
    print("|" + "---|" * len(HEADER))
    for row in rows:
        print("| " + " | ".join(row) + " | ")

    print(f"\n Python {sys.version.split()[0]} on {platform.machine()}")


if __name__ == "__main__":
    main()
