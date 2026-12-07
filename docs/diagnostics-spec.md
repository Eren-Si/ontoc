# Diagnostic contract

A diagnostic is immutable and carries a stable code. Code and structured details are the programmatic interface. Message phrasing can evolve. The frontend reports source diagnostics. The driver reports target coverage, emission, publication and internal failures.

## Fields

| Field | Type and meaning |
| --- | --- |
| `code` | Registered string, unique to a diagnostic condition |
| `severity` | `error`, `warning`, or `info` |
| `stage` | `input`, `parse`, `analyze`, `normalize`, `target`, `emit`, or `publish` |
| `message` | Human-readable summary of the condition |
| `location` | Object with input display path, optional JSON Pointer into source, and optional span. Null when no location is available |
| `related` | Array of location/message pairs |
| `target` | Target ID for target-specific results, otherwise null |
| `details` | JSON object with structured context |

Source spans have one-based lines and Unicode code-point columns, with inclusive start and exclusive end. Positions are taken after decoding UTF-8. Use the caller's display path with forward slashes and no machine-specific path expansion. Pointers use RFC 6901 escaping, with empty string denoting the root. A duplicate key's second occurrence is primary, and the earlier occurrence is related. For inherited bounds, include the contributing parent's span.

## Initial registry

| Code | Condition | Severity |
| --- | --- | --- |
| `ONT001` | Input file or encoding failure | error |
| `ONT101` | Invalid YAML, disallowed YAML construct, or source parser limit | error |
| `ONT102` | Duplicate mapping key | error |
| `ONT103` | Missing or unknown field, or wrong field type | error |
| `ONT104` | Unsupported source-language version | error |
| `ONT201` | Invalid or reserved identifier or namespace | error |
| `ONT202` | Duplicate expanded identifier | error |
| `ONT203` | Unknown prefix, unresolved reference, or wrong reference kind | error |
| `ONT204` | Inheritance cycle | error |
| `ONT205` | Invalid cardinality or weakened inherited constraint | error |
| `ONT206` | Invalid enum definition, use, or inherited enum replacement | error |
| `ONT207` | Constraint outside the declared domain | error |
| `ONT208` | Normalization work budget exceeded | error |
| `ONT209` | Identifier or namespace base exceeds the 4,096-character limit | error |
| `ONT301` | Target does not support this occurrence | info |
| `ONT302` | Target emits a documented projection | info |
| `ONT303` | Uncovered occurrence, or invalid target selection | error, or warning for an uncovered occurrence with explicit omission opt-in |
| `ONT304` | Generated name is invalid, reserved, or collides | error |
| `ONT305` | Target analysis resource limit exceeded | error |
| `ONT401` | Backend emission or output publication failure | error |
| `ONT900` | Internal invariant failure | error |

Target capability diagnostics include `details.capability`, `details.subject` as an ordered array of one or two expanded IRIs, and `details.supporting_targets` as a sorted array of target IDs. Use the class and property pair for an effective constraint. `ONT301` and `ONT302` name the analyzed target in the top-level field, with `details.reason` explaining why the item is uncovered or projected for that target. `ONT303` has null target and adds `details.selected_targets`. For example, Python projects `validation.reference` for Employee/assignedTo onto a string. In a build also selecting SHACL, the `ONT302` diagnostic identifies Python and lists SHACL as a supporting target.

An invalid selection is an `ONT303` error at the target stage. This selection-level variant has null target and location and supplies `details.reason` (`unknown_target` or `empty_selection`), sorted `details.selected_targets`, and sorted `details.unknown_targets`. Occurrence-level details apply once selection succeeds.

The driver looks up locations in the optional provenance sidecar. An inherited count diagnostic points to the contributing minimum when it is positive, or to the finite maximum otherwise. Reference and datatype diagnostics point to the constraint property key, and enum diagnostics point to the enum reference. Related provenance travels with the primary location. Missing provenance yields a null location.

Python preflight reports `ONT304` at the target stage with target `python`. Details include `kind` (`model` or `field`), the derived `name`, expanded `subject` (class IRI or class/property pair), and `reason`. Reasons are `invalid_identifier`, `keyword`, `reserved_model_name`, `reserved_field_name`, `base_model_attribute`, and `collision`. A collision also supplies `conflicts_with`, identifying the first declaration in canonical IR order, and attaches its source location when available. Inherited fields keep the source location of the contributing property key and the related subclass context.

## Output and failures

`ONT208` is reported in the `normalize` stage with exit code 1. Its details contain `budget`, `used` before the rejected operation, `requested` for that operation, and `resource` (`constraint_slots` or `related_locations`). The location identifies the class or constraint at which normalization stopped. Earlier diagnostics are retained. A budget failure produces no IR or provenance.

`ONT209` uses stage `analyze` and exit 1. `ONT305` uses stage `target` and exit 1, with `details.resource` (`assessments`, `assessment_text_bytes`, or `diagnostic_bytes`) and `details.limit`. The single limit diagnostic replaces incomplete coverage evidence. `ONT401` uses stage `emit` for backend, artifact-name or output-size failures, and `publish` for destination, lock, staging, verification or rename failures. An unexpected manifest construction invariant is `ONT900` at stage `emit`.

Text success summaries use stdout. A target check can report information or warnings and still succeed. A build reports success after publication.

Sort by display path, source start position, code, target, capability, subject tuple, then canonical serialized diagnostic as a final tiebreaker. Use empty strings, zero positions, and empty tuples for missing sort keys. Emit one diagnostic per distinct condition at that location and continue analysis where downstream facts remain reliable. Stop stages that depend on failed prerequisites, and suppress cascades for unresolved symbols.

Text mode writes diagnostics to stderr in the form `path:line:column: severity CODE: message`, using only available location components. JSON mode writes one UTF-8 object to stdout, with `schema_version: "0.1"` and a `diagnostics` array, including an empty array on clean success. Normal text summaries are suppressed in JSON mode. Typer usage failures before source processing are outside the versioned JSON contract.

| Exit | Meaning |
| --- | --- |
| 0 | Requested operation succeeded, optionally with warnings or information |
| 1 | Source, target capability, target naming, or analysis resource error |
| 2 | CLI usage error |
| 3 | Input I/O, emission, or publication failure |
| 4 | Internal compiler invariant failure |

Decode errors use exit 1. Uncaught implementation errors are translated into a generic `ONT900` at the command boundary while preserving the cause in debug logs. Keep stack traces and library-specific exception formats out of the public diagnostic contract.
