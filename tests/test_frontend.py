from dataclasses import FrozenInstanceError
from textwrap import dedent

import pytest

from ontoc.ast import read_ast
from ontoc.diagnostics import Location, Position
from ontoc.frontend import check_source
from ontoc.ir import ClassRange, canonical_json, semantic_hash
from ontoc.provenance import SemanticLocation
from ontoc.yaml_input import MAX_DEPTH, MAX_NODES, MAX_SOURCE_BYTES, read_yaml

HEADER = """\
language: "0.1"
ontology:
  iri: https://example.org/model
  version: "1.0.0"
namespaces:
  m: https://example.org/model#
"""
EMPTY = "classes: {}\nproperties: {}\n"
NAMESPACE = "https://example.org/model#"


def source(body: str = EMPTY) -> bytes:
    return (HEADER + dedent(body).lstrip("\n")).encode()


@pytest.mark.parametrize(
    "fragment",
    [
        "item: &origin value\n",
        "item: *origin\n",
        "item: !!str value\n",
        "item: ! value\n",
        "item: {<<: {merged: item}}\n",
        "item: value\n---\nitem: extra\n",
        "item: null\n",
        "item: ~\n",
        "item:\n",
        "true: item\n",
        "1: item\n",
        "? [key, values]\n: item\n",
        "%YAML 1.1\n---\nitem: value\n",
        "%TAG !x! tag:example.org,2026:\n---\nitem: value\n",
        'item: "\\uD800"\n',
        'item: "\\U00110000"\n',
        'item: "unterminated\n',
        "# comment only\n",
    ],
)
def test_rejects_forbidden_yaml(fragment: str) -> None:
    result = check_source(fragment.encode())
    assert result.ir is None and result.exit_code == 1
    assert [diagnostic.code for diagnostic in result.diagnostics] == ["ONT101"]


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (b"a" * (MAX_SOURCE_BYTES + 1), "input limit"),
        (b"[" * MAX_DEPTH + b"0" + b"]" * MAX_DEPTH, "nesting limit"),
        (b"[" + b"0," * MAX_NODES + b"]", "node limit"),
    ],
)
def test_resource_limits(body: bytes, message: str) -> None:
    result = check_source(body)
    assert result.exit_code == 1
    (diagnostic,) = result.diagnostics
    assert diagnostic.code == "ONT101" and message in diagnostic.message


def test_yaml_core_preserves_strings_unicode_escapes_and_source_model() -> None:
    example = source("""
        classes:
          m:Example:
            label: yes
            description: 2026-12-07
            constraints:
              m:label:
                required: TRUE
                enum: m:Names
        properties:
          m:label:
            kind: data
            range: string
        enums:
          m:Names:
            values: [no, off, 1_000, "true", "null", "0.1", é, "\\U0001F600", ""]
    """)
    ast, diagnostics = read_ast(read_yaml(example.decode(), "example.yaml"))
    assert ast is not None and diagnostics == ()
    assert ast.classes[0].identifier.value == "m:Example"
    result = check_source(example)
    ir = result.ir
    assert ir is not None
    assert ir.classes[0].label == "yes"
    assert ir.classes[0].description == "2026-12-07"
    assert ir.enums[0].values == (
        "",
        "0.1",
        "1_000",
        "no",
        "null",
        "off",
        "true",
        "é",
        "😀",
    )
    assert ir.constraints[0].minimum == 1 and ir.constraints[0].maximum is None
    encoded = canonical_json(ir)
    assert (
        b'"maximum":null' in encoded
        and "é".encode() in encoded
        and "😀".encode() in encoded
    )
    assert encoded.endswith(b"\n") and not encoded.endswith(b"\n\n")


@pytest.mark.parametrize(
    "scalar", ["true", "TRUE", "0o20", "0xAB", "011", "1e3", "-.Inf", ".NaN"]
)
def test_plain_core_scalars_are_not_coerced_to_strings(scalar: str) -> None:
    result = check_source(
        source(f"classes: {{m:A: {{label: {scalar}}}}}\nproperties: {{}}\n")
    )
    assert result.ir is None
    (diagnostic,) = result.diagnostics
    assert diagnostic.code == "ONT103"
    assert (
        diagnostic.location is not None
        and diagnostic.location.pointer == "/classes/m:A/label"
    )


@pytest.mark.parametrize(
    ("literal", "code"),
    [
        ("+2", "ONT205"),
        ("-1", "ONT205"),
        ("01", "ONT205"),
        ("0x1", "ONT205"),
        ("2147483648", "ONT205"),
        ("true", "ONT103"),
        ('"1"', "ONT103"),
        ("1.0", "ONT103"),
    ],
)
def test_count_rejects_disallowed_values_and_coercions(literal: str, code: str) -> None:
    result = check_source(
        source(f"""
        classes:
          m:A:
            constraints:
              m:p: {{ min: {literal} }}
        properties:
          m:p: {{ kind: data, range: integer }}
    """)
    )
    assert result.ir is None
    assert [diagnostic.code for diagnostic in result.diagnostics] == [code]


def test_location_uses_unicode_columns_and_json_pointer_escaping() -> None:
    text = 'classes: {m:A: {label: "😀", "unknown~/key": 2}}'
    result = check_source(source(text + "\nproperties: {}"), r"data\model.yml")
    (diagnostic,) = result.diagnostics
    location = diagnostic.location
    assert location is not None and location.span is not None
    assert location.path == "data/model.yml"
    assert location.pointer == "/classes/m:A/unknown~0~1key"
    assert location.span.start == Position(7, text.index('"unknown') + 1)
    assert location.span.end == Position(7, text.index('": 2') + 2)


def test_duplicate_decoded_key_precedes_mapping_construction() -> None:
    result = check_source(
        source(r"""classes: {m:A: {label: one, "la\u0062el": two}}
properties: {}
""")
    )
    (diagnostic,) = result.diagnostics
    assert diagnostic.code == "ONT102"
    assert (
        diagnostic.location is not None
        and diagnostic.location.pointer == "/classes/m:A/label"
    )
    assert diagnostic.related[0].location.pointer == diagnostic.location.pointer
    with pytest.raises(FrozenInstanceError):
        setattr(diagnostic, "code", "ONT101")  # noqa: B010


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ("classes: {unknown:A: {}}\nproperties: {}", "ONT203"),
        ("classes: {m:1invalid: {}}\nproperties: {}", "ONT201"),
        ("classes: {owl:Thing: {}}\nproperties: {}", "ONT201"),
        (
            'classes: {"<http://www.w3.org/ns/shacl#Shape>": {}}\nproperties: {}',
            "ONT201",
        ),
        ('classes: {"<https://me@example.org/x>": {}}\nproperties: {}', "ONT201"),
        ('classes: {"<https://example.org/%xx>": {}}\nproperties: {}', "ONT201"),
        ('classes: {"<https://example.org/a[x]>": {}}\nproperties: {}', "ONT201"),
        ('classes: {"<https://[::zzz]/x>": {}}\nproperties: {}', "ONT201"),
        ('classes: {"<https://example.org/model>": {}}\nproperties: {}', "ONT202"),
        (
            'classes: {m:A: {}, "<https://example.org/model#A>": {}}\nproperties: {}',
            "ONT202",
        ),
        ("classes: {m:A: {extends: m:A}}\nproperties: {}", "ONT204"),
        ("classes: {m:A: {extends: m:B}}\nproperties: {}", "ONT203"),
        ("classes: {m:A: {extends: [m:B, m:C]}}\nproperties: {}", "ONT103"),
        ("classes: {m:A: {label: ''}}\nproperties: {}", "ONT103"),
        ("classes: {}\nproperties: {m:p: {kind: other, range: string}}", "ONT103"),
        ("classes: {}\nproperties: {m:p: {kind: data, range: float}}", "ONT203"),
        ("classes: {}\nproperties: {}\nenums: {m:E: {values: []}}", "ONT206"),
        ("classes: {}\nproperties: {}\nenums: {m:E: {values: [same, same]}}", "ONT206"),
        ("classes: {}\nproperties: {}\nenums: {m:E: {values: [unused]}}", "ONT206"),
        ("classes: {m:A: {constraints: {m:A: {}}}}\nproperties: {}", "ONT203"),
    ],
)
def test_semantic_rejections(body: str, code: str) -> None:
    result = check_source(source(body))
    assert result.ir is None and result.provenance is None
    assert [diagnostic.code for diagnostic in result.diagnostics] == [code]


def test_absolute_references_keep_exact_identity() -> None:
    result = check_source(
        source("""
        classes:
          "<https://[2001:db8::1]:81/a%2F#A>": {}
          "<https://[2001:db8::1]:81/a%2f#A>": {}
          m:B: {extends: "<https://[2001:db8::1]:81/a%2f#A>"}
        properties:
          m:p: {kind: object, range: "<https://[2001:db8::1]:81/a%2F#A>"}
    """)
    )
    assert result.ir is not None
    assert result.ir.classes[1].iri == "https://[2001:db8::1]:81/a%2f#A"
    assert result.ir.classes[2].parent_iri == result.ir.classes[1].iri
    assert result.ir.properties[0].range == ClassRange(result.ir.classes[0].iri)


@pytest.mark.parametrize(
    ("rule", "code"),
    [
        ("{min: 0}", "ONT205"),
        ("{max: 5}", "ONT205"),
        ("{min: 3}", "ONT205"),
        ("{max: 0}", "ONT205"),
        ("{min: 2, max: 1}", "ONT205"),
        ("{min: 1, required: true}", "ONT205"),
        ("{enum: m:E2}", "ONT206"),
    ],
)
def test_invalid_refinements(rule: str, code: str) -> None:
    result = check_source(
        source(f"""
        classes:
          m:A: {{ constraints: {{ m:p: {{ min: 1, max: 2, enum: m:E1 }} }} }}
          m:B: {{ extends: m:A, constraints: {{ m:p: {rule} }} }}
          m:C: {{ constraints: {{ m:p: {{ enum: m:E2 }} }} }}
        properties:
          m:p: {{ kind: data, range: string }}
        enums:
          m:E1: {{ values: [red] }}
          m:E2: {{ values: [blue] }}
    """)
    )
    assert result.ir is None
    (diagnostic,) = result.diagnostics
    assert diagnostic.code == code
    if diagnostic.stage == "normalize":
        assert diagnostic.related and diagnostic.related[0].location.pointer is not None
        assert diagnostic.related[0].location.pointer.startswith(
            "/classes/m:A/constraints/"
        )


def test_inherited_field_origin_with_intermediate_redeclaration() -> None:
    result = check_source(
        source("""
        classes:
          m:C: { extends: m:B }
          m:A: { constraints: { m:p: { required: true } } }
          m:B: { extends: m:A, constraints: { m:p: { max: 2 } } }
        properties:
          m:p: { kind: data, domain: m:A, range: string }
    """)
    )
    assert result.ir is not None and result.provenance is not None
    assert [(c.minimum, c.maximum) for c in result.ir.constraints] == [
        (1, None),
        (1, 2),
        (1, 2),
    ]
    target = (NAMESPACE + "C", NAMESPACE + "p")
    origin = result.provenance.origins[
        SemanticLocation("constraint", target, "minimum")
    ]
    assert origin.location.pointer == "/classes/m:A/constraints/m:p/required"
    assert origin.spelling == "true"
    assert [item.location.pointer for item in origin.related] == [
        "/classes/m:B/constraints/m:p",
        "/classes/m:C",
    ]
    maximum = result.provenance.origins[
        SemanticLocation("constraint", target, "maximum")
    ]
    assert maximum.location.pointer == "/classes/m:B/constraints/m:p/max"
    edge = result.provenance.origins[
        SemanticLocation("class", (target[0],), "parent_iri")
    ]
    assert edge.spelling == "m:B"
    assert edge.location.pointer == "/classes/m:C/extends"


def test_domain_enum_and_duplicate_expanded_constraint_checks() -> None:
    result = check_source(
        source("""
        classes:
          m:A:
            constraints:
              m:p: {enum: m:E}
              "<https://example.org/model#p>": {}
          m:B: {}
        properties:
          m:p: {kind: data, domain: m:B, range: integer}
        enums:
          m:E: {values: [hello]}
    """)
    )
    assert [diagnostic.code for diagnostic in result.diagnostics] == [
        "ONT207",
        "ONT206",
        "ONT202",
    ]
    assert result.diagnostics[0].related[0].location.pointer == "/properties/m:p/domain"


def test_unresolved_range_suppresses_dependent_enum_error() -> None:
    result = check_source(
        source("""
        classes:
          m:A: {constraints: {m:p: {enum: m:E}}}
        properties:
          m:p: {kind: object, range: m:Unknown}
        enums:
          m:E: {values: [a]}
    """)
    )
    assert [diagnostic.code for diagnostic in result.diagnostics] == ["ONT203"]


def test_ontology_metadata_and_yaml_field_contract() -> None:
    assert check_source(source()).ir is not None
    assert check_source(b"%YAML 1.2\n---\n" + source()).ir is not None
    assert (
        check_source(source().replace(b'"0.1"', b'"9.0"')).diagnostics[0].code
        == "ONT104"
    )
    assert (
        check_source(source().replace(b'"0.1"', b"0.1")).diagnostics[0].code == "ONT103"
    )
    assert (
        check_source(source().replace(b'"1.0.0"', b'"01.0.1"')).diagnostics[0].code
        == "ONT103"
    )
    assert (
        check_source(source().replace(b"classes: {}\n", b"")).diagnostics[0].code
        == "ONT103"
    )
    assert (
        check_source(source().replace(b"namespaces:", b"namespaces: []\nignored:")).ir
        is None
    )


def test_semantic_hash_ignores_source_spelling_and_layout() -> None:
    left = source("""
        classes:
          m:B: { extends: m:A }
          m:A: { constraints: { m:p: { required: true } } }
        properties: { m:p: { kind: data, range: string } }
    """)
    right = b"""\
properties: { x:p: { range: string, kind: data } }
# Equivalent keys, declarations, and sugar have identical normalized meaning.
classes:
  x:A: { constraints: { x:p: { min: 1 } } }
  "<https://example.org/model#B>": { extends: x:A }
ontology: { version: "1.0.0", iri: https://example.org/model }
namespaces: { x: "https://example.org/model#" }
language: "0.1"
"""
    first, second = check_source(left).ir, check_source(right).ir
    changed = check_source(right.replace(b"min: 1", b"min: 2")).ir
    assert first is not None and second is not None and changed is not None
    assert canonical_json(first) == canonical_json(second)
    assert semantic_hash(first) == semantic_hash(second) != semantic_hash(changed)
    assert check_source(left.replace(b"\n", b"\r\n")).ir == first


def test_decode_failure_diagnostic() -> None:
    result = check_source(b"abc\xff", "invalid.yaml")
    (diagnostic,) = result.diagnostics
    assert result.exit_code == 1 and result.ir is None
    assert diagnostic.code == "ONT001"
    assert diagnostic.location == Location("invalid.yaml")
    assert diagnostic.details["byte_offset"] == 3


def test_count_boundaries_and_required_false() -> None:
    result = check_source(
        source("""
        classes:
          m:A: {constraints: {m:p: {required: false, max: 2147483647}}}
          m:B: {extends: m:A, constraints: {m:p: {min: 2147483647}}}
        properties:
          m:p: {kind: data, range: integer}
    """)
    )
    assert result.ir is not None
    assert [(rule.minimum, rule.maximum) for rule in result.ir.constraints] == [
        (0, 2_147_483_647),
        (2_147_483_647, 2_147_483_647),
    ]


def test_long_inheritance_chain_is_independent_of_python_recursion_limit() -> None:
    classes = "\n".join(
        f"  m:C{n:04}: {{extends: m:C{n - 1:04}}}" for n in range(1, 1200)
    )
    body = f"""\
classes:
  m:C0000:
    constraints:
      m:p: {{min: 1}}
{classes}
properties:
  m:p: {{kind: data, domain: m:C0000, range: string}}
"""
    result = check_source(source(body))
    assert result.ir is not None
    assert len(result.ir.classes) == len(result.ir.constraints) == 1200
    assert result.ir.constraints[-1].minimum == 1


def test_inherited_origin_retains_each_intervening_redeclaration() -> None:
    result = check_source(
        source("""
        classes:
          m:A: {constraints: {m:p: {min: 1}}}
          m:B: {extends: m:A, constraints: {m:p: {max: 5}}}
          m:C: {extends: m:B, constraints: {m:p: {max: 4}}}
          m:D: {extends: m:C}
        properties:
          m:p: {kind: data, range: integer}
    """)
    )
    assert result.provenance is not None
    key = SemanticLocation("constraint", (NAMESPACE + "D", NAMESPACE + "p"), "minimum")
    field = result.provenance.origins[key]
    assert field.location.pointer == "/classes/m:A/constraints/m:p/min"
    assert [item.location.pointer for item in field.related] == [
        "/classes/m:B/constraints/m:p",
        "/classes/m:C/constraints/m:p",
        "/classes/m:D",
    ]
