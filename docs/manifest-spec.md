# Build manifest 0.1

Every published bundle includes one `manifest.json`. This manifest records what the selected targets cover and identifies the bytes written. Coverage is defined against the [OntoC semantic subset](compiler-spec.md). Each target has a separate semantic contract and its own per-occurrence assessments.

## Schema

The root is a JSON object with these fields.

| Field | Type | Meaning |
| --- | --- | --- |
| `schema_version` | string | `"0.1"` |
| `compiler_version` | string | Installed `ontoc` distribution version |
| `source_sha256` | string | SHA-256 of the exact input bytes consumed by the frontend, including line endings and any comments |
| `ir_version` | string | Semantic IR schema version |
| `semantic_ir_sha256` | string | SHA-256 of the [canonical IR](ir-spec.md), independent of YAML formatting and provenance |
| `targets` | array of objects | Each object has a string `id` and string `contract_version`. Sorted by ID |
| `omission_policy` | string | `"strict"` or `"allow-omissions"` |
| `assessments` | array of objects | One record per occurrence per selected target. Sorted by capability string, subject tuple, then target ID |
| `artifacts` | array of objects | Each object has a string `path` and string `sha256`. Sorted by path |

Each assessment has a string `target`, string `capability`, `subject` array of one or two expanded IRIs, string `classification` (`supported`, `projected`, or `unsupported`), and string `reason` (empty when the target supplies no reason). Paired subjects place the class IRI first and property IRI second. Assessment rows carry semantic identifiers only.

All digests have 64 lowercase hexadecimal characters. Artifact paths are portable flat filenames relative to the bundle directory. The manifest itself is excluded from the artifact array and has no internal self-digest.

## Encoding and reproducibility

Use UTF-8 without BOM, lexicographically sorted object keys, compact separators, JSON string escaping with Unicode characters encoded directly, and exactly one final LF. Arrays use the ordering specified above. Absolute paths, source positions, timestamps, timings, machine data, and staging identifiers are excluded.

Identical source bytes, package version, locked dependencies and semantic build options produce the same bundle bytes on the configurations verified by CI. The source digest changes when file bytes change. The semantic IR digest and emitted artifact bytes remain stable across source formatting changes that preserve the normalized IR. Compilation aborts if the encoded manifest exceeds 64 MiB.
