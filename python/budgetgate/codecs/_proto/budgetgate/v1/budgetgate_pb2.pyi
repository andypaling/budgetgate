from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class ErrorCode(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ERROR_CODE_UNSPECIFIED: _ClassVar[ErrorCode]
    ERROR_CODE_BAD_REQUEST: _ClassVar[ErrorCode]
    ERROR_CODE_UNKNOWN_KEY: _ClassVar[ErrorCode]
    ERROR_CODE_INVALID_AMOUNT: _ClassVar[ErrorCode]
    ERROR_CODE_BUDGET_EXCEEDED: _ClassVar[ErrorCode]
    ERROR_CODE_UNKNOWN_RESERVATION: _ClassVar[ErrorCode]
    ERROR_CODE_HANDSHAKE_REQUIRED: _ClassVar[ErrorCode]
    ERROR_CODE_UNSUPPORTED_VERSION: _ClassVar[ErrorCode]
    ERROR_CODE_INTERNAL_ERROR: _ClassVar[ErrorCode]
ERROR_CODE_UNSPECIFIED: ErrorCode
ERROR_CODE_BAD_REQUEST: ErrorCode
ERROR_CODE_UNKNOWN_KEY: ErrorCode
ERROR_CODE_INVALID_AMOUNT: ErrorCode
ERROR_CODE_BUDGET_EXCEEDED: ErrorCode
ERROR_CODE_UNKNOWN_RESERVATION: ErrorCode
ERROR_CODE_HANDSHAKE_REQUIRED: ErrorCode
ERROR_CODE_UNSUPPORTED_VERSION: ErrorCode
ERROR_CODE_INTERNAL_ERROR: ErrorCode

class Request(_message.Message):
    __slots__ = ("id", "hello", "set_limit", "reserve", "commit", "release", "view")
    ID_FIELD_NUMBER: _ClassVar[int]
    HELLO_FIELD_NUMBER: _ClassVar[int]
    SET_LIMIT_FIELD_NUMBER: _ClassVar[int]
    RESERVE_FIELD_NUMBER: _ClassVar[int]
    COMMIT_FIELD_NUMBER: _ClassVar[int]
    RELEASE_FIELD_NUMBER: _ClassVar[int]
    VIEW_FIELD_NUMBER: _ClassVar[int]
    id: int
    hello: Hello
    set_limit: SetLimit
    reserve: Reserve
    commit: Commit
    release: Release
    view: View
    def __init__(self, id: _Optional[int] = ..., hello: _Optional[_Union[Hello, _Mapping]] = ..., set_limit: _Optional[_Union[SetLimit, _Mapping]] = ..., reserve: _Optional[_Union[Reserve, _Mapping]] = ..., commit: _Optional[_Union[Commit, _Mapping]] = ..., release: _Optional[_Union[Release, _Mapping]] = ..., view: _Optional[_Union[View, _Mapping]] = ...) -> None: ...

class Hello(_message.Message):
    __slots__ = ("version",)
    VERSION_FIELD_NUMBER: _ClassVar[int]
    version: int
    def __init__(self, version: _Optional[int] = ...) -> None: ...

class Reserve(_message.Message):
    __slots__ = ("key", "amount")
    KEY_FIELD_NUMBER: _ClassVar[int]
    AMOUNT_FIELD_NUMBER: _ClassVar[int]
    key: str
    amount: int
    def __init__(self, key: _Optional[str] = ..., amount: _Optional[int] = ...) -> None: ...

class Commit(_message.Message):
    __slots__ = ("reservation_id", "actual")
    RESERVATION_ID_FIELD_NUMBER: _ClassVar[int]
    ACTUAL_FIELD_NUMBER: _ClassVar[int]
    reservation_id: bytes
    actual: int
    def __init__(self, reservation_id: _Optional[bytes] = ..., actual: _Optional[int] = ...) -> None: ...

class SetLimit(_message.Message):
    __slots__ = ("key", "limit")
    KEY_FIELD_NUMBER: _ClassVar[int]
    LIMIT_FIELD_NUMBER: _ClassVar[int]
    key: str
    limit: int
    def __init__(self, key: _Optional[str] = ..., limit: _Optional[int] = ...) -> None: ...

class Release(_message.Message):
    __slots__ = ("reservation_id",)
    RESERVATION_ID_FIELD_NUMBER: _ClassVar[int]
    reservation_id: bytes
    def __init__(self, reservation_id: _Optional[bytes] = ...) -> None: ...

class View(_message.Message):
    __slots__ = ("key",)
    KEY_FIELD_NUMBER: _ClassVar[int]
    key: str
    def __init__(self, key: _Optional[str] = ...) -> None: ...

class Reply(_message.Message):
    __slots__ = ("id", "hello_ok", "set_limit_ok", "reserve_ok", "commit_ok", "release_ok", "view_ok", "error")
    ID_FIELD_NUMBER: _ClassVar[int]
    HELLO_OK_FIELD_NUMBER: _ClassVar[int]
    SET_LIMIT_OK_FIELD_NUMBER: _ClassVar[int]
    RESERVE_OK_FIELD_NUMBER: _ClassVar[int]
    COMMIT_OK_FIELD_NUMBER: _ClassVar[int]
    RELEASE_OK_FIELD_NUMBER: _ClassVar[int]
    VIEW_OK_FIELD_NUMBER: _ClassVar[int]
    ERROR_FIELD_NUMBER: _ClassVar[int]
    id: int
    hello_ok: HelloOk
    set_limit_ok: SetLimitOk
    reserve_ok: ReserveOk
    commit_ok: CommitOk
    release_ok: ReleaseOk
    view_ok: ViewOk
    error: Error
    def __init__(self, id: _Optional[int] = ..., hello_ok: _Optional[_Union[HelloOk, _Mapping]] = ..., set_limit_ok: _Optional[_Union[SetLimitOk, _Mapping]] = ..., reserve_ok: _Optional[_Union[ReserveOk, _Mapping]] = ..., commit_ok: _Optional[_Union[CommitOk, _Mapping]] = ..., release_ok: _Optional[_Union[ReleaseOk, _Mapping]] = ..., view_ok: _Optional[_Union[ViewOk, _Mapping]] = ..., error: _Optional[_Union[Error, _Mapping]] = ...) -> None: ...

class HelloOk(_message.Message):
    __slots__ = ("version",)
    VERSION_FIELD_NUMBER: _ClassVar[int]
    version: int
    def __init__(self, version: _Optional[int] = ...) -> None: ...

class ReserveOk(_message.Message):
    __slots__ = ("reservation_id",)
    RESERVATION_ID_FIELD_NUMBER: _ClassVar[int]
    reservation_id: bytes
    def __init__(self, reservation_id: _Optional[bytes] = ...) -> None: ...

class CommitOk(_message.Message):
    __slots__ = ()
    def __init__(self) -> None: ...

class SetLimitOk(_message.Message):
    __slots__ = ()
    def __init__(self) -> None: ...

class ReleaseOk(_message.Message):
    __slots__ = ()
    def __init__(self) -> None: ...

class ViewOk(_message.Message):
    __slots__ = ("limit", "used", "committed", "reserved")
    LIMIT_FIELD_NUMBER: _ClassVar[int]
    USED_FIELD_NUMBER: _ClassVar[int]
    COMMITTED_FIELD_NUMBER: _ClassVar[int]
    RESERVED_FIELD_NUMBER: _ClassVar[int]
    limit: int
    used: int
    committed: int
    reserved: int
    def __init__(self, limit: _Optional[int] = ..., used: _Optional[int] = ..., committed: _Optional[int] = ..., reserved: _Optional[int] = ...) -> None: ...

class Error(_message.Message):
    __slots__ = ("code", "message")
    CODE_FIELD_NUMBER: _ClassVar[int]
    MESSAGE_FIELD_NUMBER: _ClassVar[int]
    code: ErrorCode
    message: str
    def __init__(self, code: _Optional[_Union[ErrorCode, str]] = ..., message: _Optional[str] = ...) -> None: ...
