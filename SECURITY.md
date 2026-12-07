# Security policy

Report suspected vulnerabilities privately through GitHub private vulnerability reporting when enabled, or contact a maintainer privately. Avoid posting credentials, private data or exploit details in public issues.

IrrimPhysics is a local scientific computing application, not a sandbox for untrusted native engines, notebooks, datasets or scenario files. Explicit engine paths, external checkouts, scenario paths and output directories are trusted operator selections. Review upstream source changes before updating recorded Git submodule revisions.

The Security audit workflow scans available Git history with redacted findings, audits dependencies and runs static analysis and regression tests. All checked-in Python profiles must have committed hash locks. The lock resolver is an explicit maintenance tool; CI does not generate or silently substitute missing locks. Native engine and optional dependency environments require separate validation.
