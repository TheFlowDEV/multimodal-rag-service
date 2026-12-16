from typing import Any

import msgspec
from temporalio.api.common.v1 import Payload
from temporalio.converter import (
    CompositePayloadConverter,
    DataConverter,
    DefaultPayloadConverter,
    JSONPlainPayloadConverter,
)


class MsgspecJSONPayloadConverter(JSONPlainPayloadConverter):
    def to_payload(self, value: Any) -> Payload | None:
        try:
            data = msgspec.json.encode(value)
        except TypeError:
            return super().to_payload(value)
        return Payload(
            metadata={"encoding": self.encoding.encode()},
            data=data,
        )

    def from_payload(self, payload: Payload, type_hint: type | None = None) -> Any:
        if type_hint is not None:
            return msgspec.json.decode(payload.data, type=type_hint)
        return msgspec.json.decode(payload.data)


class MsgspecPayloadConverter(CompositePayloadConverter):
    def __init__(self) -> None:
        converters = [
            MsgspecJSONPayloadConverter()
            if isinstance(c, JSONPlainPayloadConverter)
            else c
            for c in DefaultPayloadConverter.default_encoding_payload_converters
        ]
        super().__init__(*converters)


msgspec_data_converter = DataConverter(payload_converter_class=MsgspecPayloadConverter)
