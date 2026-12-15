from collections.abc import Mapping
from typing import Any

from pydantic import ConfigDict, Field, model_validator

from app.domain.constants.oids import (
    AuthorityInformationAccessOID,
    CustomOID,
    ExtensionOID,
    NameOID,
    ObjectIdentifier,
    SignatureAlgorithmOID,
)

from .base import DomainModel


class NameAttributes(DomainModel):
    model_config = ConfigDict(extra="allow")
    ###########################################################################
    # Subject attributes
    ###########################################################################
    common_name: str | None = Field(
        None, validation_alias=NameOID.COMMON_NAME.dotted_string
    )
    surname: str | None = Field(
        None, validation_alias=NameOID.SURNAME.dotted_string
    )
    given_name: str | None = Field(
        None, validation_alias=NameOID.GIVEN_NAME.dotted_string
    )
    country_name: str | None = Field(
        None, validation_alias=NameOID.COUNTRY_NAME.dotted_string
    )
    locality_name: str | None = Field(
        None, validation_alias=NameOID.LOCALITY_NAME.dotted_string
    )
    state_or_province_name: str | None = Field(
        None, validation_alias=NameOID.STATE_OR_PROVINCE_NAME.dotted_string
    )
    street_address: str | None = Field(
        None, validation_alias=NameOID.STREET_ADDRESS.dotted_string
    )
    organization_name: str | None = Field(
        None, validation_alias=NameOID.ORGANIZATION_NAME.dotted_string
    )
    organizational_unit_name: str | None = Field(
        None, validation_alias=NameOID.ORGANIZATIONAL_UNIT_NAME.dotted_string
    )
    title: str | None = Field(
        None, validation_alias=NameOID.TITLE.dotted_string
    )
    ###########################################################################
    # Russian subject attributes
    ###########################################################################
    inn: str | None = Field(None, validation_alias=NameOID.INN.dotted_string)
    snils: str | None = Field(
        None, validation_alias=NameOID.SNILS.dotted_string
    )
    gid: str | None = Field(
        None, validation_alias=CustomOID.ROSATOM_GID.dotted_string
    )
    innle: str | None = Field(
        None,
        validation_alias=CustomOID.INNLE.dotted_string,
        serialization_alias="legalEntityInn",
    )
    ogrn: str | None = Field(None, validation_alias=NameOID.OGRN.dotted_string)
    ###########################################################################
    # PKCS #9
    ###########################################################################
    email_address: str | None = Field(
        None, validation_alias=NameOID.EMAIL_ADDRESS.dotted_string
    )
    unstructured_name: str | None = Field(
        None, validation_alias=NameOID.UNSTRUCTURED_NAME.dotted_string
    )
    ###########################################################################
    # Microsoft
    ###########################################################################
    user_principal_name: str | None = Field(
        None, validation_alias=CustomOID.USER_PRINCIPAL_NAME.dotted_string
    )
    ms_certificate_template: str | None = Field(
        None,
        validation_alias=ExtensionOID.MS_CERTIFICATE_TEMPLATE.dotted_string,
    )
    ###########################################################################
    # Russian certificate extensions
    ###########################################################################
    subject_sign_tool: str | None = Field(
        None,
        validation_alias=CustomOID.SUBJECT_SIGN_TOOL.dotted_string,
        serialization_alias="signatureDevice",
    )
    issuer_sign_tool: str | None = Field(
        None,
        validation_alias=CustomOID.ISSUER_SIGN_TOOL.dotted_string,
        serialization_alias="issuerSignatureAndCaTools",
    )
    identification_kind: str | None = Field(
        None,
        validation_alias=CustomOID.IDENTIFICATION_KIND.dotted_string,
        serialization_alias="identityVerificationMethod",
    )
    ###########################################################################
    # GOST algorithms
    ###########################################################################
    gostr3410_2012_256: str | None = Field(
        None,
        validation_alias=CustomOID.GOSTR3410_2012_256.dotted_string,
        serialization_alias="gost34102012256PublicKey",
    )
    gostr3410_2012_with_3411_2012_256: str | None = Field(
        None,
        validation_alias=(
            SignatureAlgorithmOID.GOSTR3410_2012_WITH_3411_2012_256.dotted_string
        ),
        serialization_alias="gost34112012256Signature",
    )
    ###########################################################################
    # PKIX
    ###########################################################################
    authority_information_access: str | None = Field(
        None,
        validation_alias=ExtensionOID.AUTHORITY_INFORMATION_ACCESS.dotted_string,
    )
    ocsp: str | None = Field(
        None, validation_alias=AuthorityInformationAccessOID.OCSP.dotted_string
    )
    ca_issuers: str | None = Field(
        None,
        validation_alias=AuthorityInformationAccessOID.CA_ISSUERS.dotted_string,
    )
    ###########################################################################
    # X.509 v3 extensions
    ###########################################################################
    subject_key_identifier: str | None = Field(
        None,
        validation_alias=ExtensionOID.SUBJECT_KEY_IDENTIFIER.dotted_string,
    )
    key_usage: str | None = Field(
        None, validation_alias=ExtensionOID.KEY_USAGE.dotted_string
    )
    private_key_usage_period: str | None = Field(
        None,
        validation_alias=ExtensionOID.PRIVATE_KEY_USAGE_PERIOD.dotted_string,
    )
    crl_distribution_points: str | None = Field(
        None,
        validation_alias=ExtensionOID.CRL_DISTRIBUTION_POINTS.dotted_string,
    )
    certificate_policies: str | None = Field(
        None, validation_alias=ExtensionOID.CERTIFICATE_POLICIES.dotted_string
    )
    authority_key_identifier: str | None = Field(
        None,
        validation_alias=ExtensionOID.AUTHORITY_KEY_IDENTIFIER.dotted_string,
    )
    extended_key_usage: str | None = Field(
        None, validation_alias=ExtensionOID.EXTENDED_KEY_USAGE.dotted_string
    )
    ###########################################################################
    # Rosatom CA-specific identification marker (RA wire alias retained).
    ###########################################################################
    rosatom_in_person_identification: str | None = Field(
        None,
        validation_alias=(
            CustomOID.ROSATOM_IN_PERSON_IDENTIFICATION.dotted_string
        ),
        serialization_alias="smartcardLogin",
    )

    @model_validator(mode="before")
    @classmethod
    def normalize_attribute_keys(cls, value: Any) -> Any:
        """Accept native OIDs, dotted strings and current field names.

        Known aliases converge on the Python field name. Unknown
        attributes survive unchanged (native OIDs become dotted strings).
        Reject conflicting representations instead of silently losing data.
        """
        if not isinstance(value, Mapping):
            return value

        aliases = {}
        for name, field in cls.model_fields.items():
            for alias in (
                name,
                field.validation_alias,
                field.alias,
                field.serialization_alias,
            ):
                if isinstance(alias, str):
                    aliases[alias] = name

        normalized = {}
        for key, item in value.items():
            if isinstance(key, ObjectIdentifier):
                key = key.dotted_string
            key = aliases.get(key, key)
            if key in normalized and normalized[key] != item:
                raise ValueError(f"Conflicting values for attribute {key!r}")
            normalized[key] = item
        return normalized

    @property
    def unknown_attributes(self) -> dict[str, Any]:
        return self.model_extra or {}
