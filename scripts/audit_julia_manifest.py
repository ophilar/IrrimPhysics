"""Fail closed on Julia manifest provenance errors or OSV vulnerability matches."""
import json
from pathlib import Path
import re
import sys
import tomllib
from urllib.request import Request, build_opener, HTTPRedirectHandler

# Bundled modules for the reviewed Julia 1.13.4 runtime.
STDLIB = set("""ArgTools Artifacts Base64 CompilerSupportLibraries_jll Dates Distributed Downloads FileWatching InteractiveUtils JuliaSyntaxHighlighting LazyArtifacts LibCURL LibCURL_jll LibGit2 LibGit2_jll LibSSH2_jll Libdl LinearAlgebra Logging Markdown Mmap MozillaCACerts_jll NetworkOptions OpenBLAS_jll OpenLibm_jll OpenSSL_jll PCRE2_jll Pkg Printf REPL Random SHA Serialization SharedArrays Sockets SparseArrays StyledStrings SuiteSparse_jll TOML Tar Test UUIDs Unicode Zlib_jll Zstd_jll libblastrampoline_jll nghttp2_jll p7zip_jll""".split())


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Unexpected OSV redirect")


def inventory(path):
    manifest = tomllib.loads(path.read_text(encoding="utf-8"))
    if manifest["julia_version"] != "1.13.4":
        raise ValueError("Julia runtime version mismatch")
    queries = []
    for name, entries in manifest["deps"].items():
        if not re.fullmatch(r"[A-Za-z0-9_]+", name) or len(entries) != 1:
            raise ValueError(f"Unexpected manifest entry: {name}")
        item = entries[0]
        if name == "AGNI":
            if item.get("path") != "." or item.get("version") != "1.15.2":
                raise ValueError("Expected recorded AGNI project")
            continue
        if any(k in item for k in ("path", "repo-url", "repo-rev")):
            raise ValueError(f"Unreviewed source override: {name}")
        if "git-tree-sha1" in item:
            if not re.fullmatch(r"[a-f0-9]{40}", item["git-tree-sha1"]) or item.get("registries") != "General":
                raise ValueError(f"Unexpected registered source: {name}")
        elif name not in STDLIB:
            raise ValueError(f"Missing source fingerprint: {name}")
        version = item["version"]
        queries.append({"package": {"ecosystem": "Julia", "name": name}, "version": version})
    if not queries:
        raise ValueError("Empty manifest")
    queries.append({"package": {"ecosystem": "Julia", "name": "Julia"}, "version": manifest["julia_version"]})
    return queries


def query_osv(queries):
    opener = build_opener(NoRedirect())
    request = Request("https://api.osv.dev/v1/querybatch", data=json.dumps({"queries": queries}).encode(),
                      headers={"Content-Type": "application/json"}, method="POST")
    with opener.open(request, timeout=90) as response:
        raw = response.read(16 * 1024**2 + 1)
    if len(raw) > 16 * 1024**2:
        raise ValueError("OSV response too large")
    results = json.loads(raw)["results"]
    if len(results) != len(queries):
        raise ValueError("Incomplete OSV response")
    return results


def audit(path):
    queries = inventory(path)
    findings = []
    for start in range(0, len(queries), 50):
        batch = queries[start:start + 50]
        for query, result in zip(batch, query_osv(batch), strict=True):
            if result.get("next_page_token"):
                raise ValueError("OSV response requires additional pages")
            for vuln in result.get("vulns", []):
                findings.append((query["package"]["name"], query["version"], vuln["id"]))
    for name, version, advisory in findings:
        print(f"{name} {version}: {advisory}")
    print(f"Checked {len(queries)} Julia runtime/package entries, {len(findings)} advisory matches")
    if findings:
        raise SystemExit("Resolve Julia advisory matches before approving the lock")


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
