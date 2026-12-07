"""Shared lexical rules for source symbols and normalized identifiers."""

import re
from ipaddress import IPv6Address

PREFIX = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
LOCAL = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
VERSION = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}")
RESERVED_PREFIXES = frozenset({"rdf", "rdfs", "owl", "xsd", "sh"})
RESERVED_BASES = (
    "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "http://www.w3.org/2000/01/rdf-schema#",
    "http://www.w3.org/2002/07/owl#",
    "http://www.w3.org/2001/XMLSchema#",
    "http://www.w3.org/ns/shacl#",
)
MAX_COUNT = 2_147_483_647

_REG_NAME_CHAR = r"(?:[A-Za-z0-9._~!$&'()*+,;=-]|%[0-9A-Fa-f]{2})"
_PCHAR = rf"(?:{_REG_NAME_CHAR}|[:@])"
_URI = re.compile(
    rf"https?://(?P<host>{_REG_NAME_CHAR}+|\[[A-Za-z0-9.:_~!$&'()*+,;=-]+\])"
    rf"(?::[0-9]*)?(?:/{_PCHAR}*)*(?:\?(?:{_PCHAR}|[/?])*)?"
    rf"(?:#(?:{_PCHAR}|[/?])*)?"
)
_IPV_FUTURE = re.compile(r"[Vv][0-9A-Fa-f]+\.[A-Za-z0-9._~!$&'()*+,;=:-]+")
_SURROGATE = re.compile(r"[\ud800-\udfff]")


def valid_unicode(value: object) -> bool:
    return isinstance(value, str) and not _SURROGATE.search(value)


def valid_uri(value: str) -> bool:
    match = _URI.fullmatch(value)
    if match is None:
        return False
    host = match["host"]
    if not host.startswith("["):
        return True
    literal = host[1:-1]
    if _IPV_FUTURE.fullmatch(literal):
        return True
    try:
        IPv6Address(literal)
    except ValueError:
        return False
    return True


def valid_user_iri(value: str) -> bool:
    return valid_uri(value) and not value.startswith(RESERVED_BASES)
