"""Summarize an image scan and reconcile runtime and repository inventories."""
import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import unquote

evidence = Path("evidence")


def read(name):
    return json.loads((evidence / name).read_text())


def canonical(name):
    return re.sub(r"[-_.]+", "-", name).lower()


installed = {canonical(p["name"]): p["version"] for p in read("installed.json")}
graph = defaultdict(set)
for package in read("github-sbom.json")["sbom"]["packages"]:
    for ref in package.get("externalRefs", []):
        purl = ref["referenceLocator"]
        if purl.startswith("pkg:pypi/"):
            name, _, version = purl.removeprefix("pkg:pypi/").partition("@")
            graph[canonical(unquote(name))].add(unquote(version))

results = read("trivy.json")["Results"]
scanned = {p["Name"] for row in results if row.get("Type") == "python-pkg"
           for p in row.get("Packages", [])}
if not (graph and installed and scanned and any(
        row.get("Class") == "os-pkgs" and row.get("Packages") for row in results)):
    raise SystemExit("Missing Python, OS, or dependency graph inventory")

diff = {
    "installed_only": {n: installed[n] for n in sorted(installed.keys() - graph.keys())},
    "graph_only": {n: sorted(graph[n]) for n in sorted(graph.keys() - installed.keys())},
    "version_differences": {n: {"installed": installed[n], "graph": sorted(graph[n])}
                            for n in sorted(installed.keys() & graph.keys()) if installed[n] not in graph[n]},
    "installed_missing_from_scanner": sorted(installed.keys() - {canonical(n) for n in scanned}),
}
(evidence / "comparison.json").write_text(json.dumps(diff, indent=2))
counts = Counter(v["Severity"] for row in results for v in row.get("Vulnerabilities", []))
digest = (evidence / "digest").read_text().strip()
with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
    print("### Final image audit", f"Manifest `{digest}` at source `{os.environ['GITHUB_SHA']}`.", sep="\n\n", file=summary)
    print("\n| Severity | Package findings |\n|---|---:|", file=summary)
    for severity in ("CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"):
        print(f"| {severity} | {counts[severity]} |", file=summary)
    print(f"\nInstalled Python distributions: {len(installed)}. Graph names: {len(graph)}.", file=summary)
    for key, values in diff.items():
        print(f"- {key.replace('_', ' ')}: {len(values)}", file=summary)
    print("\nSee comparison.json for package differences and trivy.json for advisory IDs, installed versions and fixes. Graph-only packages may be CI dependencies.", file=summary)
with open(os.environ["GITHUB_OUTPUT"], "a") as output:
    urgent = counts["CRITICAL"] + counts["HIGH"] or diff["installed_missing_from_scanner"]
    print(f"urgent={str(bool(urgent)).lower()}", file=output)
