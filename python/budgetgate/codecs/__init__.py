from importlib.util import find_spec

from budgetgate.codecs.base import ClientCodec, Codec, ServerCodec
from budgetgate.codecs.json import JsonCodec

_codecs: list[Codec] = [JsonCodec()]
if find_spec("google.protobuf") is not None:
    from budgetgate.codecs.protobuf import ProtobufCodec

    _codecs.append(ProtobufCodec())

CODECS: dict[bytes, Codec] = {codec.FORMAT: codec for codec in _codecs}
DEFAULT_FORMAT = JsonCodec.FORMAT

__all__ = [
    "CODECS",
    "DEFAULT_FORMAT",
    "ClientCodec",
    "Codec",
    "JsonCodec",
    "ServerCodec",
]
