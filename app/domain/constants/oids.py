"""Native X.509 OIDs and local supplemental identifiers.

Use native ObjectIdentifier instances for X.509 operations; convert to dotted
strings at JSON/model boundaries. Custom values extend, not replace, the
cryptography namespaces.
"""

from cryptography.x509.oid import (
    AuthorityInformationAccessOID,
    ExtendedKeyUsageOID,
    ExtensionOID,
    NameOID,
    ObjectIdentifier,
    OtherNameFormOID,
    PublicKeyAlgorithmOID,
    SignatureAlgorithmOID,
)

__all__ = [
    "AuthorityInformationAccessOID",
    "CustomOID",
    "ExtendedKeyUsageOID",
    "ExtensionOID",
    "NameOID",
    "ObjectIdentifier",
    "OtherNameFormOID",
    "PublicKeyAlgorithmOID",
    "SignatureAlgorithmOID",
]


class CustomOID:
    """Local identifiers not yet provided by our native OID facade."""

    ###########################################################################
    # Russian distinguished name attributes (RFC 9215, section 5.1).
    ###########################################################################
    INNLE = ObjectIdentifier("1.2.643.100.4")
    OGRNIP = ObjectIdentifier("1.2.643.100.5")
    ###########################################################################
    # Microsoft otherName form.
    ###########################################################################
    USER_PRINCIPAL_NAME = ObjectIdentifier("1.3.6.1.4.1.311.20.2.3")
    ###########################################################################
    # Russian certificate profile identifiers. IdentificationKind's precise
    # placement/encoding is intentionally not modeled here.
    ###########################################################################
    SUBJECT_SIGN_TOOL = ObjectIdentifier("1.2.643.100.111")
    ISSUER_SIGN_TOOL = ObjectIdentifier("1.2.643.100.112")
    IDENTIFICATION_KIND = ObjectIdentifier("1.2.643.100.114")
    ###########################################################################
    # GOST R 34.10-2012 public key identifiers (RFC 9215, section 4.1).
    ###########################################################################
    GOSTR3410_2012_256 = ObjectIdentifier("1.2.643.7.1.1.1.1")
    GOSTR3410_2012_512 = ObjectIdentifier("1.2.643.7.1.1.1.2")
    ###########################################################################
    # Rosatom CA-specific identifiers; not Microsoft Smart Card Logon.
    ###########################################################################
    ROSATOM_GID = ObjectIdentifier("1.2.643.3.168.7")
    ROSATOM_IN_PERSON_IDENTIFICATION = ObjectIdentifier("1.2.643.3.168.6.1")
