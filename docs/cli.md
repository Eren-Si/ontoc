# CLI reference

~~~text
ontoc --version
ontoc check SOURCE [--target TARGET ...] [--allow-omissions]
                   [--diagnostics text|json] [--normalization-budget N]
ontoc build SOURCE --target TARGET [--target TARGET ...] --out-dir DIR
                   [--allow-omissions] [--diagnostics text|json] [--normalization-budget N]
~~~

`SOURCE` is a local UTF-8 YAML file following the [source language](language-spec.md). `--version` prints the installed distribution version, which also appears as `compiler_version` in the [build manifest](manifest-spec.md).

- `check` without targets checks source syntax and semantics. With one or more targets, it also checks coverage and generated target names. It creates no artifacts.
- `build` requires a target and a new output path under an existing parent. Targets are `owl`, `shacl`, and `python`. Repeated targets are deduplicated and applied in canonical order.
- Strict mode rejects occurrences that no selected target covers. `--allow-omissions` requires target selection and changes uncovered occurrence errors to warnings. Unknown targets, invalid source, and generated-name errors remain blocking.
- Text mode prints diagnostics to stderr and success summaries to stdout. JSON mode emits a single versioned diagnostic object on stdout. Known CLI usage errors are outside that JSON contract.

| Exit | Result |
| --- | --- |
| 0 | Operation succeeded |
| 1 | Source, target, naming, or analysis budget error |
| 2 | Invalid command syntax or options |
| 3 | Input I/O, emission, or publication failure |
| 4 | Internal compiler failure |

See the [diagnostic registry](diagnostics-spec.md) for codes and details. Both commands default to a 100,000-unit normalization budget. A positive `--normalization-budget N` changes that budget. Source size is limited to 1 MiB and identifiers to 4,096 characters. Separate target-analysis limits cover 60,000 assessments and 16 MiB each of assessment text and diagnostic rows. Artifact payloads and the manifest each have a 64 MiB limit. See [exact accounting](compiler-spec.md#operational-limits).

## Local bundle publication

OntoC stages and verifies artifacts beside the destination before renaming the finished directory into place. Existing files, directories and symlinks block publication. A native lock serializes cooperating processes sharing a resolved parent directory. Lock waits time out after 10 seconds. The hidden `.ontoc-publish.lock` marker persists so writers can reuse a stable lock identity. Guarantees apply to cooperating local writers. External filesystem mutations, network filesystem locking, crash recovery and durable fsync are outside the contract. See the [publication specification](compiler-spec.md#determinism-and-publication).

For reproducible bytes use the same source bytes, compiler version, locked dependencies and semantic build options. Provenance paths can appear in diagnostics. The manifest records semantic identifiers and hashes without timestamps or local paths. Generated Python models require Python 3.12+ and Pydantic >=2.12.5,<3. See the [target mappings and limits](compiler-spec.md#backend-mappings).
