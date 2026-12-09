#!/usr/bin/env python3
"""Offline DNF5 receipt triage only. Never executes DNF, SSH, or a transaction."""
import argparse
import json
from pathlib import Path
import re
import sys

PROTECTED = frozenset({"cri-o", "cri-tools", "kubelet", "kubeadm", "kubectl"})
ROW = re.compile(r"^[ \t]+([A-Za-z0-9_+.@-]+)\s+([A-Za-z0-9_]+)\s+((?:\d+:)?\d\S*)\s+")
OLD_ROW = re.compile(r"^[ \t]+replacing\s+([A-Za-z0-9_+.@-]+)\s+([A-Za-z0-9_]+)\s+((?:\d+:)?\d\S*)\s+")
HEADINGS = {"Downgrading:": "downgrade", "Upgrading:": "upgrade",
            "Installing:": "install", "Installing dependencies:": "install",
            "Installing weak dependencies:": "install", "Removing:": "remove",
            "Removing dependent packages:": "remove", "Replacing:": "replace"}


def check(text, allowed=()):
    """Fail closed on incomplete receipts, drift, protected changes, skips, removals."""
    errors = []
    hashes = re.findall(r"^RPM_(BEFORE|AFTER) ([0-9a-f]{64})  -$", text, re.M)
    if len(hashes) != 2 or [x[0] for x in hashes] != ["BEFORE", "AFTER"]:
        errors.append("Missing, duplicate, or out-of-order RPM inventory hashes")
    elif hashes[0][1] != hashes[1][1]:
        errors.append("Installed RPM inventory changed")
    inventory_counts = []
    for label in ("RPM_BEFORE", "RPM_AFTER"):
        if re.findall(r"^" + label + r"_EXIT=(\d+)$", text, re.M) != ["0"]:
            errors.append("Successful RPM enumeration not established: " + label)
        counts = re.findall(r"^" + label + r"_COUNT=(\d+)$", text, re.M)
        if len(counts) != 1 or int(counts[0]) <= 0:
            errors.append("Nonempty RPM inventory not established: " + label)
        else:
            inventory_counts.append(int(counts[0]))
    if len(inventory_counts) == 2 and inventory_counts[0] != inventory_counts[1]:
        errors.append("RPM inventory counts changed")
    exits = re.findall(r"^SOLVER_EXIT=(\d+)$", text, re.M)
    if exits != ["1"] or "Operation aborted by the user." not in text:
        errors.append("Expected exactly one intentionally declined --assumeno solver")
    if text.count("No offline transaction is stored.") != 1:
        errors.append("Offline state is absent or not confirmed empty")
    if re.search(r"^\s*(Problem(?: \d+)?:|.*cannot install)", text, re.M):
        errors.append("Dependency/problem diagnostics require manual review")
    if "Skipping packages" in text:
        errors.append("Skipped/conflicting/broken candidates are not acceptable")
    summaries = list(re.finditer(r"^Transaction Summary:$", text, re.M))
    if len(summaries) != 1:
        errors.append("Expected exactly one transaction summary")
    summary = {}
    if len(summaries) == 1:
        summary = {k: int(v) for k, v in re.findall(
            r"^ (Installing|Upgrading|Replacing|Downgrading|Skipping|Removing):\s+(\d+) packages?$",
            text[summaries[0].end():], re.M)}
        if not {"Installing", "Upgrading", "Replacing"}.issubset(summary):
            errors.append("Incomplete transaction counts")
        if summary.get("Skipping", 0) or summary.get("Removing", 0):
            errors.append("Transaction skips or removes packages")
    section = None
    downgrades = []
    replacement_ids = set()
    row_counts = {"install": 0, "upgrade": 0, "downgrade": 0, "remove": 0, "replace": 0}
    for line in text.splitlines():
        if line in HEADINGS:
            section = HEADINGS[line]
            continue
        if line == "Transaction Summary:" or line.startswith(("Upgrading groups:",
                "Upgrading environmental groups:", "Installing groups:", "Skipping packages")):
            section = None
        if line.lstrip().startswith("replacing "):
            old = OLD_ROW.match(line)
            if old is None or section not in {"install", "upgrade", "downgrade", "replace"}:
                errors.append("Malformed or unscoped replacement row")
            else:
                replacement_ids.add(old.groups())
                if old.group(1) in PROTECTED:
                    errors.append("Protected package would be replaced/obsoleted: " + old.group(1))
            continue
        match = ROW.match(line)
        if not match:
            continue
        name, arch, evr = match.groups()
        if section in row_counts:
            row_counts[section] += 1
        if section is None:
            errors.append("Unrecognized action context for " + name)
        if name in PROTECTED:
            errors.append("Protected Kubernetes/runtime package would change: " + name)
        if section == "remove":
            errors.append("Package removal requires separate scope: " + name)
        if section == "downgrade":
            item = {"name": name, "arch": arch, "target_evr": evr}
            downgrades.append(item)
            if item not in allowed:
                errors.append("Unreviewed exact downgrade: " + name + " " + evr)
    for action, label in [("install", "Installing"), ("upgrade", "Upgrading"),
                          ("remove", "Removing")]:
        if row_counts[action] != summary.get(label, 0):
            errors.append(label + " rows/count disagree")
    if len(replacement_ids) != summary.get("Replacing", 0):
        errors.append("Unique replacement identities/count disagree")
    if len(downgrades) != summary.get("Downgrading", 0):
        errors.append("Downgrade rows/count disagree")
    return {"triage_pass": not errors, "execution_authorized": False,
            "summary": summary, "downgrades": downgrades, "errors": errors}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--downgrade-policy", type=Path,
                        help="Reviewed exact targets; this does NOT grant execution authority")
    args = parser.parse_args(argv)
    try:
        if args.receipt.stat().st_size > 8 * 1024 * 1024:
            raise ValueError("Receipt exceeds 8 MiB limit")
        allowed = []
        if args.downgrade_policy:
            policy = json.loads(args.downgrade_policy.read_text())
            if not isinstance(policy, dict) or set(policy) != {"schema", "release", "allowed_downgrades"}:
                raise ValueError("Unexpected downgrade-policy fields")
            if policy["schema"] != 1 or policy["release"] != 45:
                raise ValueError("Unsupported policy schema/release")
            allowed = policy["allowed_downgrades"]
            if not isinstance(allowed, list) or any(not isinstance(x, dict) or
                    set(x) != {"name", "arch", "target_evr"} or
                    any(not isinstance(v, str) or not v for v in x.values()) for x in allowed):
                raise ValueError("Malformed exact-target allowlist")
            if any(x["name"] in PROTECTED for x in allowed):
                raise ValueError("Protected packages cannot be downgrade exceptions")
        result = check(args.receipt.read_text(), allowed)
    except (OSError, ValueError) as exc:
        print(json.dumps({"triage_pass": False, "execution_authorized": False,
                          "errors": [str(exc)]}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["triage_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
