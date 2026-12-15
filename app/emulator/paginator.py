import base64
import hashlib
import struct
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Generic, Mapping, Sequence, TypeVar
from urllib.parse import urlencode
from uuid import UUID

from app.api.dto.pagination import Links, NextLink
from app.emulator.errors import InvalidPageToken

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class Page(Generic[T]):
    items: list[T]
    links: Links | None


_DOTNET_EPOCH = datetime(1, 1, 1, tzinfo=timezone.utc)
_MAX_DOTNET_TICKS = 3_155_378_975_999_999_999


def datetime_ticks(value: datetime) -> int:
    """Convert to UTC .NET ticks without floating-point rounding.

    Legacy naive dataset timestamps are treated as UTC. Python datetimes have
    microsecond resolution, so generated ticks are multiples of ten.
    """
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    delta = value.astimezone(timezone.utc) - _DOTNET_EPOCH
    return (
        (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds
    ) * 10


@dataclass(frozen=True, order=True, slots=True)
class RecordCursor:
    """Observed certificate token layout; ordering is an emulator convention.

    Keep the identifier as wire bytes: the sample contains both GUID-style
    little-endian v4 and historical network-order v1 patterns. URL logs do
    not establish the canonical UUID text of the source records.
    """

    ticks: int
    identifier: bytes

    @classmethod
    def from_record(
        cls, record_id: UUID, created_when: datetime
    ) -> "RecordCursor":
        # Synthetic records are UUIDv4. Model the historical UUIDv1 wire
        # pattern as well, without requiring or generating production IDs.
        identifier = (
            record_id.bytes if record_id.version == 1 else record_id.bytes_le
        )
        return cls(datetime_ticks(created_when), identifier)

    def encode(self) -> str:
        if (
            len(self.identifier) != 16
            or not 0 <= self.ticks <= _MAX_DOTNET_TICKS
        ):
            raise ValueError("Invalid record cursor")
        raw = self.identifier + struct.pack("<Q", self.ticks)
        return base64.urlsafe_b64encode(raw).decode("ascii")

    @classmethod
    def decode(cls, token: str) -> "RecordCursor":
        try:
            if len(token) != 32:
                raise ValueError("Unexpected token length")
            raw = base64.b64decode(token, altchars=b"-_", validate=True)
            if len(raw) != 24:
                raise ValueError("Unexpected payload length")
            cursor = cls(struct.unpack("<Q", raw[16:])[0], raw[:16])
            # Reject non-URL-safe spellings and timestamps outside .NET range.
            if cursor.encode() != token:
                raise ValueError("Noncanonical token")
            return cursor
        except (ValueError, struct.error) as exc:
            raise InvalidPageToken("Invalid page token") from exc


class Paginator:
    DEFAULT_PAGE_SIZE = 20

    @classmethod
    def paginate(
        cls,
        *,
        items: Sequence[T],
        page_token: str | None,
        endpoint: str,
        page_size: int = DEFAULT_PAGE_SIZE,
        query_params: Mapping[str, str] | None = None,
    ) -> Page[T]:
        offset = cls.decode(page_token)
        page = list(items[offset : offset + page_size])
        next_offset = offset + len(page)
        if next_offset >= len(items):
            return Page(items=page, links=None)
        token = cls.encode(next_offset)
        parameters = dict(query_params or {})
        parameters["pageToken"] = token
        return Page(
            items=page,
            links=Links(
                next=NextLink(href=f"{endpoint}?{urlencode(parameters)}")
            ),
        )

    @classmethod
    def paginate_records(
        cls,
        *,
        items: Sequence[T],
        page_token: str | None,
        endpoint: str,
        record_key: Callable[[T], tuple[UUID, datetime]],
        page_size: int = DEFAULT_PAGE_SIZE,
        query_params: Mapping[str, str] | None = None,
    ) -> Page[T]:
        """Newest-first, record-bound pagination of an already filtered list.

        The assumed cursor is the last returned record, ordered by UTC ticks
        and then wire identifier bytes (descending). Require its exact presence
        in the selected collection; do not interpret foreign/stale tokens as
        offsets. This is a live view, not a snapshot of the collection.
        """
        if page_size <= 0:
            raise ValueError("Page size must be positive")
        boundary = RecordCursor.decode(page_token) if page_token else None
        ordered = sorted(
            (
                (RecordCursor.from_record(*record_key(item)), item)
                for item in items
            ),
            key=lambda entry: entry[0],
            reverse=True,
        )
        start = 0
        if boundary is not None:
            for index, (cursor, _) in enumerate(ordered):
                if cursor == boundary:
                    start = index + 1
                    break
            else:
                raise InvalidPageToken("Invalid page token")

        selected = ordered[start : start + page_size]
        page = [item for _, item in selected]
        if start + len(selected) >= len(ordered):
            return Page(items=page, links=None)
        parameters = dict(query_params or {})
        parameters["pageToken"] = selected[-1][0].encode()
        return Page(
            items=page,
            links=Links(
                next=NextLink(href=f"{endpoint}?{urlencode(parameters)}")
            ),
        )

    @staticmethod
    def encode(offset: int) -> str:
        if offset < 0:
            raise ValueError("Offset cannot be negative")
        # Legacy synthetic offsets, retained for resources without samples.
        # 4-byte cursor fields.
        #
        # These are deliberately deterministic and monotonically
        # decreasing, to resemble the observed API.
        field1 = 27_200_000 - offset * 1_000
        field2 = 148_900_000 - offset * 100
        # Deterministic opaque-looking middle section.
        digest = hashlib.sha256(f"page-token:{offset}".encode()).digest()[:16]
        raw = struct.pack("<I", field1) + digest + struct.pack("<I", field2)
        # 24 bytes -> 32 Base64URL characters
        assert len(raw) == 24
        return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

    @staticmethod
    def decode(token: str | None) -> int:
        if not token:
            return 0
        try:
            # Restore Base64 padding.
            padded = token + "=" * (-len(token) % 4)
            raw = base64.urlsafe_b64decode(padded)
            if len(raw) != 24:
                raise ValueError
            field1 = struct.unpack("<I", raw[:4])[0]
            # Reverse our encoding.
            offset = (27_200_000 - field1) // 1_000
            if offset < 0 or Paginator.encode(offset) != token:
                raise ValueError
            return offset
        except (ValueError, struct.error, UnicodeDecodeError) as exc:
            raise InvalidPageToken("Invalid page token") from exc
