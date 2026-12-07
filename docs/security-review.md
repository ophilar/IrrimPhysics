# Security review — 2026-12-07

Baseline: [run 47836372886](https://github.com/ophilar/IrrimPhysics/actions/runs/47836372886) on 671800142c70eda75bdb8a8fa171953b90bd73ec passed all eight jobs. The integrated Linux x86_64/Python 3.12 native profile passed 169 tests (two skipped); the Git-history scan reported no findings. Python dependency audits reported no known vulnerabilities at that time. REBOUND 5.2.3 and publisher-attested REBOUNDx 5.1.0 executed a native integration smoke test. VPLanet 2.5.36 and ExoPlaSim 3.4.2 built from recorded sources and imported successfully. This is not a full scientific simulation or proof of absolute security.

## Dependency policy

Use current compatible stable releases, with explicit version/hash updates and fresh vulnerability and regression checks. All seven pre-existing Python profiles now have committed locks. Local and manual execution use the same locked installer; recorded Git submodules are checked before local native Python builds. The existing six engine gitlinks matched their upstream branch heads when reviewed. FastChem is now also pinned to the reviewed upstream revision. The previous auto-cloning installer, which could overwrite an installation and edit shell startup files, is no longer invoked. GitHub actions are pinned to the latest observed release SHAs. Julia 1.13.4 and Rust 1.100.1 are recorded toolchains; Ubuntu compiler and OS packages follow the distribution security repositories.

## Remaining qualification boundaries

- AGNI/SOCRATES/FastChem complete build and simulation remain unverified. AGNI upstream Julia dependency manifest and publisher data archives require independent lock/hash review; the upstream data acquisition path still downloads data.
- Independently selected external scientific engines and their dependencies are trusted operator inputs, not covered by the seven Python locks. Native solvers and notebooks are not sandboxed. ROWS notebook execution is limited to a clean recorded checkout; static analysis reports the three existing execution sites.
- Windows/WSL runtime and full scientific equivalence remain to be checked. Python 3.12 is the currently verified wheel environment. Other interpreters/platforms need their own locks.
- Repository hosting controls and AIRA private measurement ledger readback remain unverified.

Do not report complete hardening until those boundaries are resolved.

## AGNI follow-up

The consolidated Python security gate passed all eight jobs in [47837147665](https://github.com/ophilar/IrrimPhysics/actions/runs/47837147665). AGNI lock candidate generation is separated from scientific execution: [47837877258](https://github.com/ophilar/IrrimPhysics/actions/runs/47837877258) resolves the Julia manifest and fetches the publisher's versioned data, checking publisher transfer checksums and producing SHA-256 candidates. Runtime preparation requires committed reviewed lock files and refuses to resolve missing dependencies implicitly. Until both candidates are reviewed and committed, AGNI execution is explicitly blocked. The upstream build is invoked with its no-data argument to prevent a second unverified download. The AGNI data installer restricts redirects, download size and archive paths; configuration generation quotes native TOML strings and validates physical input and epoch identifiers. Other native engines remain available.

### Julia security admission result

The actual Julia 1.13.4 manifest (artifact 16066509626) was generated successfully, but [OSV review 47838635716](https://github.com/ophilar/IrrimPhysics/actions/runs/47838635716) queried 233 package versions and returned 94 advisory matches across 11 JLL packages. Do not promote this manifest. The General registry head was checked: FFMPEG 9.1.0+0, MbedTLS 2.28.1010+0, Qt6Base 6.10.2+2, Qt6Declarative 6.10.2+2, Qt6Svg 6.10.2+0 and libinput 1.30.4+0 are already the latest observed registered releases. Newer releases exist for LibCURL, OpenSSL, PCRE2, XML2 and Zlib, but compatibility with the bundled Julia runtime and all AGNI transitive dependencies has not been established. A newer version alone does not imply that advisories are fixed. No advisory is suppressed. AGNI remains gated until the upstream/native dependency closure can pass security admission; the Python-only and other qualified native paths are independent. Data lock candidate acquisition is still separate and requires review before promotion.

The original data candidate workflow completed: artifact 16068651294 contains 99 files from nine versioned Zenodo records (526,432,939 source bytes), verified against publisher sizes/MD5 and independently SHA-256 hashed. Candidate JSON SHA-256: `85c1400baf4915b0755db372765e68c6621c71e12d6d0072b235830834d96993`. The repeated Julia audit (47838818997) confirmed 94 advisory matches across 234 queried runtime/package entries. Direct Python AGNI coupling now requires reviewed locks and matching installed Julia manifest and spectral files, and executes with an isolated Julia load/depot path and startup files disabled. Preparation rechecks the Julia advisory gate before building.
