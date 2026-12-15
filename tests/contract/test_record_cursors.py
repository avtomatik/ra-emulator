"""
Synthetic regression vectors; no captured production identifiers or tokens.
"""

import base64
import struct
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import pytest

from app.emulator.errors import InvalidPageToken
from app.emulator.paginator import Paginator, RecordCursor, datetime_ticks

UTC = timezone.utc
STAMP = datetime(2026, 12, 10, 12, 0, 0, 123456, tzinfo=UTC)


def token_from(page):
    return parse_qs(urlsplit(page.links.next.href).query)["pageToken"][0]


def records_page(records, token=None, size=2, params=None):
    return Paginator.paginate_records(
        items=records,
        page_token=token,
        endpoint="/api/ra/certificates",
        record_key=lambda record: record,
        page_size=size,
        query_params=params,
    )


def record(n, stamp=STAMP):
    return UUID(f"00000000-0000-4000-8000-{n:012x}"), stamp


def test_dotnet_ticks_exact_and_timezone_normalized():
    assert datetime_ticks(datetime(1, 1, 1, tzinfo=UTC)) == 0
    assert (
        datetime_ticks(datetime(1970, 1, 1, tzinfo=UTC)) == 621355968000000000
    )
    assert datetime_ticks(STAMP) % 10_000_000 == 1_234_560
    assert datetime_ticks(
        STAMP.astimezone(timezone(timedelta(hours=3)))
    ) == datetime_ticks(STAMP)
    assert datetime_ticks(STAMP.replace(tzinfo=None)) == datetime_ticks(STAMP)


@pytest.mark.parametrize(
    ("id_text", "wire_hex"),
    [
        (
            "00112233-4455-4677-8899-aabbccddeeff",
            "33221100554477468899aabbccddeeff",
        ),
        (
            "00112233-4455-1677-8899-aabbccddeeff",
            "00112233445516778899aabbccddeeff",
        ),
    ],
)
def test_cursor_wire_layout(id_text, wire_hex):
    cursor = RecordCursor.from_record(UUID(id_text), STAMP)
    token = cursor.encode()
    assert len(token) == 32 and "=" not in token
    assert base64.urlsafe_b64decode(token) == bytes.fromhex(
        wire_hex
    ) + struct.pack("<Q", datetime_ticks(STAMP))
    assert RecordCursor.decode(token) == cursor


def test_tick_precision_is_preserved_when_decoding():
    cursor = RecordCursor(datetime_ticks(STAMP) + 7, record(1)[0].bytes_le)
    assert RecordCursor.decode(cursor.encode()) == cursor


def test_order_ties_and_stable_walk():
    records = [
        record(1),
        record(3),
        record(2),
        record(4, STAMP - timedelta(days=1)),
        record(5),
    ]
    first = records_page(records, params={"folder": "a/b", "value": "a + b"})
    token = token_from(first)
    assert first.items == [record(5), record(3)]
    assert RecordCursor.decode(token) == RecordCursor.from_record(
        *first.items[-1]
    )
    assert parse_qs(urlsplit(first.links.next.href).query)["value"] == [
        "a + b"
    ]
    assert parse_qs(urlsplit(first.links.next.href).query)["folder"] == ["a/b"]
    assert token_from(records_page(list(reversed(records)))) == token
    second = records_page(records, token)
    assert second.items == [record(2), record(1)]
    final = records_page(records, token_from(second))
    assert final.items == [records[3]]
    assert final.links is None


def test_newer_insert_does_not_shift_continuation():
    records = [record(n) for n in range(1, 6)]
    first = records_page(records)
    token = token_from(first)
    newer = record(6, STAMP + timedelta(days=1))
    assert (
        records_page([newer, *records], token).items
        == records_page(records, token).items
    )


def test_unknown_or_changed_anchor_and_old_offset_are_rejected():
    records = [record(n) for n in range(1, 6)]
    first = records_page(records)
    token = token_from(first)
    with pytest.raises(InvalidPageToken):
        records_page([r for r in records if r != first.items[-1]], token)
    with pytest.raises(InvalidPageToken):
        records_page(records, Paginator.encode(2))
    wrong_time = RecordCursor.from_record(
        first.items[-1][0], STAMP + timedelta(seconds=1)
    ).encode()
    with pytest.raises(InvalidPageToken):
        records_page(records, wrong_time)


@pytest.mark.parametrize(
    "token", ["x" * 31, "!" * 32, "é" * 32, "A" * 31 + "=", "/" * 32, "_" * 32]
)
def test_malformed_cursor_rejected(token):
    with pytest.raises(InvalidPageToken):
        RecordCursor.decode(token)


def test_empty_and_exact_final_page():
    assert records_page([]).links is None
    assert records_page([record(1), record(2)]).links is None
    with pytest.raises(ValueError, match="positive"):
        records_page([record(1)], size=0)


def test_certificate_http_cursor_matches_last_record(client, certificates_url):
    response = client.get(certificates_url, params={"folder": "default"})
    assert response.status_code == 200
    page = response.json()
    items = page["items"]
    stamps = [datetime.fromisoformat(item["createdWhen"]) for item in items]
    assert stamps == sorted(stamps, reverse=True)
    href = page["_links"]["next"]["href"]
    token = parse_qs(urlsplit(href).query)["pageToken"][0]
    assert RecordCursor.decode(token) == RecordCursor.from_record(
        UUID(items[-1]["id"]), stamps[-1]
    )
    assert client.get(href).status_code == 200
    assert (
        client.get(
            certificates_url, params={"folder": "missing", "pageToken": token}
        ).status_code
        == 400
    )
    assert (
        client.get(
            certificates_url, params={"pageToken": Paginator.encode(20)}
        ).status_code
        == 400
    )


def test_unsampled_endpoint_retains_legacy_token(client, users_url):
    page = client.get(users_url).json()
    token = parse_qs(urlsplit(page["_links"]["next"]["href"]).query)[
        "pageToken"
    ][0]
    assert Paginator.decode(token) == 20
