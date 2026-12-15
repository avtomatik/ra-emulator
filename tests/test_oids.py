"""Native X.509 OIDs must not leak into the persisted or HTTP payload."""

import base64
from random import Random

import pytest
from cryptography import x509
from cryptography.x509 import oid as native_oid
from pydantic import ValidationError

from app.dataset.crypto import build_subject
from app.dataset.generate import build_dataset, make_user
from app.domain.constants import oids
from app.domain.constants.oids import CustomOID, NameOID, ObjectIdentifier
from app.domain.models.certificate import Certificate
from app.domain.models.certificate_request import CertificateRequest
from app.domain.models.name_attributes import NameAttributes
from app.domain.models.user import User
from app.storage.sqlite import SQLiteStore


def test_oid_facade_reexports_native_objects():
    for name in oids.__all__:
        if name != "CustomOID":
            assert getattr(oids, name) is getattr(native_oid, name)
    assert all(
        isinstance(value, ObjectIdentifier)
        for name, value in vars(CustomOID).items()
        if not name.startswith("_")
    )


@pytest.mark.parametrize("native", [True, False])
def test_build_subject_accepts_native_and_dotted_keys(native):
    values = {NameOID.COMMON_NAME: "Alice", CustomOID.ROSATOM_GID: "123456"}
    subject = build_subject(
        values if native else {k.dotted_string: v for k, v in values.items()}
    )
    assert {item.oid: item.value for item in subject} == values


def test_invalid_dotted_oid_is_not_silently_accepted():
    with pytest.raises(ValueError):
        build_subject({"invalid": "value"})


def test_all_known_oid_aliases_accept_native_keys():
    fields = NameAttributes.model_fields
    values = {
        ObjectIdentifier(field.validation_alias): name
        for name, field in fields.items()
    }
    model = NameAttributes.model_validate(values)
    assert model.model_dump(exclude_none=True) == {
        name: name for name in fields
    }
    for by_alias in (True, False):
        dumped = model.model_dump_json(by_alias=by_alias)
        assert NameAttributes.model_validate_json(dumped) == model
    assert not model.unknown_attributes


@pytest.mark.parametrize(
    "key",
    [
        NameOID.COMMON_NAME,
        NameOID.COMMON_NAME.dotted_string,
        "common_name",
        "commonName",
    ],
)
def test_common_name_input_representations(key):
    model = NameAttributes.model_validate({key: "Alice"})
    assert model.common_name == "Alice"
    assert model.model_dump(by_alias=True, exclude_none=True) == {
        "commonName": "Alice"
    }
    assert not model.unknown_attributes


def test_unknown_native_oid_roundtrips_in_json():
    unknown = ObjectIdentifier("1.2.3.987654")
    model = NameAttributes.model_validate(
        {unknown: "opaque", "other": "extra"}
    )
    assert model.unknown_attributes == {
        unknown.dotted_string: "opaque",
        "other": "extra",
    }
    for by_alias in (True, False):
        dumped = model.model_dump_json(by_alias=by_alias)
        assert NameAttributes.model_validate_json(dumped) == model


def test_renamed_fields_preserve_api_aliases():
    model = NameAttributes.model_validate(
        {
            CustomOID.ROSATOM_GID: "123456",
            CustomOID.INNLE: "taxpayer",
            CustomOID.SUBJECT_SIGN_TOOL: "subject tool",
            CustomOID.ISSUER_SIGN_TOOL: "issuer tool",
            CustomOID.IDENTIFICATION_KIND: "method",
            CustomOID.GOSTR3410_2012_256: "key",
            oids.SignatureAlgorithmOID.GOSTR3410_2012_WITH_3411_2012_256: (
                "signature"
            ),
            CustomOID.ROSATOM_IN_PERSON_IDENTIFICATION: "marker",
        }
    )
    assert model.gid == "123456"
    assert model.innle == "taxpayer"
    assert model.subject_sign_tool == "subject tool"
    assert model.issuer_sign_tool == "issuer tool"
    assert model.identification_kind == "method"
    assert model.gostr3410_2012_256 == "key"
    assert model.gostr3410_2012_with_3411_2012_256 == "signature"
    assert model.rosatom_in_person_identification == "marker"
    assert not model.unknown_attributes
    assert model.model_dump(by_alias=True, exclude_none=True) == {
        "gid": "123456",
        "legalEntityInn": "taxpayer",
        "signatureDevice": "subject tool",
        "issuerSignatureAndCaTools": "issuer tool",
        "identityVerificationMethod": "method",
        "gost34102012256PublicKey": "key",
        "gost34112012256Signature": "signature",
        "smartcardLogin": "marker",
    }
    assert (
        NameAttributes.model_validate_json(
            model.model_dump_json(by_alias=True)
        )
        == model
    )


def test_supplemental_oid_values():
    expected = {
        "INNLE": "1.2.643.100.4",
        "OGRNIP": "1.2.643.100.5",
        "USER_PRINCIPAL_NAME": "1.3.6.1.4.1.311.20.2.3",
        "SUBJECT_SIGN_TOOL": "1.2.643.100.111",
        "ISSUER_SIGN_TOOL": "1.2.643.100.112",
        "IDENTIFICATION_KIND": "1.2.643.100.114",
        "GOSTR3410_2012_256": "1.2.643.7.1.1.1.1",
        "GOSTR3410_2012_512": "1.2.643.7.1.1.1.2",
        "ROSATOM_GID": "1.2.643.3.168.7",
        "ROSATOM_IN_PERSON_IDENTIFICATION": "1.2.643.3.168.6.1",
    }
    assert {
        name: value.dotted_string
        for name, value in vars(CustomOID).items()
        if not name.startswith("_")
    } == expected


def test_rosatom_identification_is_not_microsoft_smartcard_logon():
    smartcard = oids.ExtendedKeyUsageOID.SMARTCARD_LOGON
    assert smartcard.dotted_string == "1.3.6.1.4.1.311.20.2.2"
    assert smartcard != CustomOID.ROSATOM_IN_PERSON_IDENTIFICATION
    model = NameAttributes.model_validate(
        {
            smartcard: "microsoft",
            CustomOID.ROSATOM_IN_PERSON_IDENTIFICATION: "rosatom",
        }
    )
    assert model.rosatom_in_person_identification == "rosatom"
    assert model.unknown_attributes == {smartcard.dotted_string: "microsoft"}


def test_supplemental_oids_do_not_expand_the_ra_contract():
    model = NameAttributes.model_validate(
        {CustomOID.OGRNIP: "registration", CustomOID.GOSTR3410_2012_512: "key"}
    )
    assert model.unknown_attributes == {
        CustomOID.OGRNIP.dotted_string: "registration",
        CustomOID.GOSTR3410_2012_512.dotted_string: "key",
    }
    assert NameAttributes.model_validate_json(model.model_dump_json()) == model


def test_obsolete_persistence_names_are_not_normalized():
    model = NameAttributes.model_validate({"guid": "old"})
    assert model.gid is None
    assert model.unknown_attributes == {"guid": "old"}


def test_alias_conflicts_are_rejected_and_equal_values_coalesce():
    with pytest.raises(ValidationError, match="Conflicting values"):
        NameAttributes.model_validate(
            {NameOID.COMMON_NAME: "Alice", "commonName": "Bob"}
        )
    model = NameAttributes.model_validate(
        {CustomOID.ROSATOM_GID: "123456", "gid": "123456"}
    )
    assert model.gid == "123456"
    assert not model.unknown_attributes


def test_assignment_preserves_other_fields_and_extras():
    model = NameAttributes.model_validate(
        {
            NameOID.COMMON_NAME: "Alice",
            CustomOID.ROSATOM_GID: "123456",
            "1.2.3.4": "extra",
        }
    )
    model.common_name = "Bob"
    assert model.common_name == "Bob"
    assert model.gid == "123456"
    assert model.unknown_attributes == {"1.2.3.4": "extra"}


def test_generator_uses_native_keys():
    payload = make_user(Random(42))
    assert all(
        isinstance(key, ObjectIdentifier) for key in payload["nameAttributes"]
    )
    assert User.model_validate(payload).name_attributes.common_name


def test_generated_der_and_sqlite_roundtrip(tmp_path):
    dataset = build_dataset(number=2)
    store = SQLiteStore(tmp_path / "oids.sqlite3")
    store.initialize()
    store.replace_dataset(dataset)
    for kind, records, model in (
        ("users", dataset.users, User),
        ("cert_requests", dataset.cert_requests, CertificateRequest),
        ("certificates", dataset.certificates, Certificate),
    ):
        assert store.all(kind, model) == list(records)
    for certificate in dataset.certificates:
        cert = x509.load_der_x509_certificate(
            base64.b64decode(certificate.raw_certificate)
        )
        attrs = certificate.name_attributes
        subject = {item.oid: item.value for item in cert.subject}
        assert subject[NameOID.COMMON_NAME] == attrs.common_name[:64]
        assert subject[NameOID.INN] == attrs.inn
        assert subject[CustomOID.ROSATOM_GID] == attrs.gid


def test_api_name_attributes_are_roundtrippable(client, users_url):
    response = client.get(users_url)
    assert response.status_code == 200
    raw = response.json()["items"][0]["nameAttributes"]
    model = NameAttributes.model_validate(raw)
    assert model.common_name == raw["commonName"]
    assert model.gid == raw["gid"]
    assert not model.unknown_attributes
