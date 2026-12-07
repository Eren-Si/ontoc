# Security and compatibility

## Reporting a vulnerability

Use [GitHub private vulnerability reporting](https://github.com/Eren-Si/ontoc/security/advisories/new) for a suspected security vulnerability. Include the OntoC version, installation method, affected command, impact, and a minimal synthetic example if appropriate. Keep credentials, private ontologies and sensitive data out of the report. If private reporting is unavailable, contact a repository maintainer privately through their GitHub profile. Use [issues](https://github.com/Eren-Si/ontoc/issues) for ordinary bugs.

## Supported versions

Security fixes target the latest released 0.x minor line, starting with 0.1.x once 0.1.0 is published. The CI support matrix is Ubuntu and Windows on Python 3.12 and 3.13. Other configurations may install, with support assessed as validation expands.

The distribution, source language, semantic IR, diagnostics, manifest, and target contracts have independent version identifiers. Before 1.0, breaking changes may land in a 0.x minor release and are recorded in the changelog. Patch releases aim to preserve documented interfaces, with correctness and security changes called out if they change output. Rebuild with the same compiler version and dependency lock when comparing exact artifact bytes. Internal Python modules and development helpers are outside the compatibility policy.
