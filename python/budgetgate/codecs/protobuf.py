from uuid import UUID

from google.protobuf.message import DecodeError

from budgetgate.codecs import Codec
from budgetgate.codecs._proto.budgetgate.v1 import budgetgate_pb2 as pb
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

RequestAction = pb.Hello | pb.SetLimit | pb.Reserve | pb.Commit | pb.Release | pb.View

_CODE_TO_PB = {
    ProtocolErrorCode.BAD_REQUEST: pb.ERROR_CODE_BAD_REQUEST,
    ProtocolErrorCode.UNKNOWN_KEY: pb.ERROR_CODE_UNKNOWN_KEY,
    ProtocolErrorCode.INVALID_AMOUNT: pb.ERROR_CODE_INVALID_AMOUNT,
    ProtocolErrorCode.BUDGET_EXCEEDED: pb.ERROR_CODE_BUDGET_EXCEEDED,
    ProtocolErrorCode.UNKNOWN_RESERVATION: pb.ERROR_CODE_UNKNOWN_RESERVATION,
    ProtocolErrorCode.HANDSHAKE_REQUIRED: pb.ERROR_CODE_HANDSHAKE_REQUIRED,
    ProtocolErrorCode.UNSUPPORTED_VERSION: pb.ERROR_CODE_UNSUPPORTED_VERSION,
    ProtocolErrorCode.INTERNAL_ERROR: pb.ERROR_CODE_INTERNAL_ERROR,
}
_PB_TO_CODE = {v: k for k, v in _CODE_TO_PB.items()}


class ProtobufCodec(Codec):
    FORMAT = b"P"

    def encode_request(self, request: Request) -> bytes:
        msg = pb.Request(id=request.id)

        match request:
            case Hello():
                msg.hello.CopyFrom(pb.Hello(version=request.version))
            case SetLimit():
                msg.set_limit.CopyFrom(
                    pb.SetLimit(key=request.key, limit=request.limit)
                )
            case Reserve():
                msg.reserve.CopyFrom(pb.Reserve(key=request.key, amount=request.amount))
            case Commit():
                msg.commit.CopyFrom(
                    pb.Commit(
                        reservation_id=request.reservation_id.bytes,
                        actual=request.actual,
                    ),
                )
            case Release():
                msg.release.CopyFrom(
                    pb.Release(
                        reservation_id=request.reservation_id.bytes,
                    )
                )
            case View():
                msg.view.CopyFrom(pb.View(key=request.key))

        return msg.SerializeToString()

    def decode_request(self, payload: bytes) -> Request:
        try:
            msg: pb.Request = pb.Request.FromString(payload)
        except DecodeError:
            raise ProtocolError(
                ProtocolErrorCode.BAD_REQUEST, "request couldn't be deserialized"
            ) from None

        match msg.WhichOneof("op"):
            case "hello":
                return Hello(id=msg.id, version=msg.hello.version)
            case "set_limit":
                return SetLimit(
                    id=msg.id, key=msg.set_limit.key, limit=msg.set_limit.limit
                )
            case "reserve":
                return Reserve(
                    id=msg.id, key=msg.reserve.key, amount=msg.reserve.amount
                )
            case "commit":
                return Commit(
                    id=msg.id,
                    reservation_id=self._reservation_id(
                        msg.commit.reservation_id,
                        msg.id,
                    ),
                    actual=msg.commit.actual,
                )
            case "release":
                return Release(
                    id=msg.id,
                    reservation_id=self._reservation_id(
                        msg.release.reservation_id,
                        msg.id,
                    ),
                )
            case "view":
                return View(id=msg.id, key=msg.view.key)
            case _:
                e = ProtocolError(
                    ProtocolErrorCode.BAD_REQUEST,
                    "request has no recognised op",
                    msg.id,
                )
                raise e from None

    def encode_reply(self, reply: Reply) -> bytes:
        msg = pb.Reply(id=reply.id)

        match reply:
            case HelloOk():
                msg.hello_ok.CopyFrom(pb.HelloOk(version=reply.version))
            case SetLimitOk():
                msg.set_limit_ok.CopyFrom(pb.SetLimitOk())
            case ReserveOk():
                msg.reserve_ok.CopyFrom(
                    pb.ReserveOk(reservation_id=reply.reservation_id.bytes)
                )
            case CommitOk():
                msg.commit_ok.CopyFrom(pb.CommitOk())
            case ReleaseOk():
                msg.release_ok.CopyFrom(pb.ReleaseOk())
            case ViewOk():
                msg.view_ok.CopyFrom(
                    pb.ViewOk(
                        limit=reply.limit,
                        used=reply.used,
                        committed=reply.committed,
                        reserved=reply.reserved,
                    )
                )
            case ErrorReply():
                msg.error.CopyFrom(
                    pb.Error(code=_CODE_TO_PB[reply.code], message=reply.message)
                )

        return msg.SerializeToString()

    def decode_reply[R: BaseReply](
        self, payload: bytes, expected: type[R]
    ) -> R | ErrorReply:
        try:
            msg: pb.Reply = pb.Reply.FromString(payload)
        except DecodeError:
            raise ProtocolError(
                ProtocolErrorCode.BAD_REQUEST, "reply couldn't be deserialized"
            ) from None

        reply_id = msg.id if msg.HasField("id") else None
        result_variant = msg.WhichOneof("result")

        if result_variant == "error":
            return ErrorReply(
                id=reply_id,
                code=_PB_TO_CODE.get(msg.error.code, ProtocolErrorCode.UNRECOGNISED),
                message=msg.error.message,
            )

        if reply_id is None:
            raise ProtocolError(
                code=ProtocolErrorCode.BAD_REQUEST,
                message="success reply has no id",
            )

        match result_variant:
            case "hello_ok":
                reply = HelloOk(
                    id=reply_id,
                    version=msg.hello_ok.version,
                )
            case "set_limit_ok":
                reply = SetLimitOk(id=reply_id)
            case "reserve_ok":
                reply = ReserveOk(
                    id=reply_id,
                    reservation_id=self._reservation_id(
                        msg.reserve_ok.reservation_id, reply_id
                    ),
                )
            case "commit_ok":
                reply = CommitOk(id=reply_id)
            case "release_ok":
                reply = ReleaseOk(
                    id=reply_id,
                )
            case "view_ok":
                reply = ViewOk(
                    id=reply_id,
                    limit=msg.view_ok.limit,
                    used=msg.view_ok.used,
                    committed=msg.view_ok.committed,
                    reserved=msg.view_ok.reserved,
                )
            case _:
                raise ProtocolError(
                    ProtocolErrorCode.BAD_REQUEST,
                    "reply has no recognised result",
                    reply_id,
                )

        if not isinstance(reply, expected):
            raise ProtocolError(
                ProtocolErrorCode.BAD_REQUEST,
                f"expected {expected.__name__}, got {type(reply).__name__}",
                reply_id,
            )

        return reply

    def _reservation_id(self, raw: bytes, request_id: int) -> ReservationId:
        if len(raw) != 16:
            raise ProtocolError(
                ProtocolErrorCode.BAD_REQUEST,
                "reservation_id must be 16 bytes",
                request_id,
            )
        return ReservationId(UUID(bytes=raw))
