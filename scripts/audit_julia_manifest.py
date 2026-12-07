"""Audit a Julia manifest against OSV's Julia ecosystem, including JLL packages."""
from pathlib import Path
import json
import re
import sys
import tomllib
from urllib.request import Request, build_opener, HTTPRedirectHandler

URL = "https://api.osv.dev/v1/querybatch"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Unexpected redirect from OSV")


def packages(path):
    manifest = tomllib.loads(path.read_text())
    if manifest["julia_version"] != "1.13.4":
        raise ValueError("Unexpected Julia runtime")
    result = []
    for name, entries in sorted(manifest["deps"].items()):
        for entry in entries:
            if entry.get("path") is not None:
                if name != "AGNI" or entry["path"] != ".":
                    raise ValueError("Unexpected path dependency")
                continue
            if "repo-url" in entry or "repo-rev" in entry:
                raise ValueError("Unexpected repository dependency")
            if entry.get("git-tree-sha1") is not None and not re.fullmatch(
                    r"[a-f0-9]{40}", entry["git-tree-sha1"]):
                raise ValueError("Invalid registry tree hash")
            if "version" in entry:
                result.append((name, entry["version"]))
    return result


def audit(path):
    entries = packages(path)
    query = {"queries": [{"package": {"ecosystem": "Julia", "name": name}, "version": version}
                         for name, version in entries]}
    request = Request(URL, data=json.dumps(query).encode(), headers={"Content-Type": "application/json"})
    with build_opener(NoRedirect()).open(request, timeout=90) as response:
        raw = response.read(16 * 1024**2 + 1)
    if len(raw) > 16 * 1024**2:
        raise ValueError("OSV response exceeded bound")
    results = json.loads(raw)["results"]
    if len(results) != len(entries):
        raise ValueError("Incomplete OSV response")
    findings = [{"package": name, "version": version, "advisories": [v["id"] for v in item["vulns"]]}
                for (name, version), item in zip(entries, results, strict=True) if item.get("vulns")]
    print(json.dumps({"queried": len(entries), "findings": findings}, indent=2))
    if findings:
        raise SystemExit("Julia manifest has known advisories")


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
