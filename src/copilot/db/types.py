"""Column types."""

from enum import StrEnum
from typing import Any

from pydantic import TypeAdapter
from sqlalchemy import Dialect, Enum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import TypeDecorator


def enum_column(enum: type[StrEnum], name: str) -> Enum:
    """Text with a CHECK constraint, instead of a PostgreSQL enum type.

    A new value is then an ordinary constraint change. PostgreSQL cannot remove a value from an
    enum type.
    """
    return Enum(
        enum,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        validate_strings=True,
        values_callable=lambda members: [member.value for member in members],
    )


class PydanticJSONB(TypeDecorator[Any]):
    """JSONB that is validated against a Pydantic type on the way in and on the way out."""

    impl = JSONB
    cache_ok = True

    def __init__(self, annotation: Any) -> None:
        # Without none_as_null, None would be stored as the JSON value null instead of SQL NULL.
        super().__init__(none_as_null=True)
        self.annotation = annotation
        self._adapter: TypeAdapter[Any] = TypeAdapter(annotation)

    def process_bind_param(self, value: Any, dialect: Dialect) -> Any:
        if value is None:
            return None
        return self._adapter.dump_python(self._adapter.validate_python(value), mode="json")

    def process_result_value(self, value: Any, dialect: Dialect) -> Any:
        return None if value is None else self._adapter.validate_python(value)
