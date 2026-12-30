"""Render an offline, local coverage report. Never read a runtime environment."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote

from coverage_html import render as html_report
from generate_postman import assertion_names, generate
from security_profile import ROLE_TEMPLATE, FIELD_TEMPLATES, LIST_TEMPLATE
from plan_applicability import parse_yaml
from run_security_tests import artifact_digest, summary
from skill_workflow import propose, read_answers

ROOT = Path(__file__).resolve().parents[1]
NEXT = {
    "generated": "Check the separate execution summary and review any failures.",
    "blocked": "Resolve the missing prerequisites with the reviewer.",
    "unsupported": "Review manually. No compatible template was rendered.",
    "not_applicable": "Keep the reviewed exclusion separate from results.",
    "unbound": "Clarify policy before selecting a binding.",
}
COUNTS = ("total", "passed", "failed", "errors", "skipped")


def require(condition):
    if not condition:
        raise ValueError("Inconsistent evidence")


def execution(manifest, collection, run):
    if run is None:
        return {"status": "unknown", "assertions": None,
                "next": "No execution summary supplied."}
    require(manifest["generated_scenarios"] > 0 and
            run.get("generation_sha256") == artifact_digest(manifest, collection))
    counts = run["executed_assertions"]
    code = run["cli_exit_code"]
    require(type(code) is int)
    if counts is not None:
        require(set(counts) == set(COUNTS) and all(type(v) is int and v >= 0 for v in counts.values()))
        require(counts["total"] > 0 and counts["total"] == sum(counts[k] for k in COUNTS[1:]))
    expected = summary(manifest, code, counts)
    for key in ("execution_status", "catalog_version", "catalog_total",
                "generated_scenarios", "generated_requests"):
        require(type(run[key]) is type(expected[key]) and run[key] == expected[key])
    status = expected["execution_status"]
    if status == "passed":
        require(run.get("report_error") is None)
    guidance = {
        "passed": "Review untested operations. Passing assertions do not establish API security.",
        "failed": "Inspect CLI failures, skipped checks, fixtures and owner baseline before triage.",
        "incomplete": "Recover a usable execution summary before interpreting results.",
    }
    return {"status": status, "assertions": counts, "next": guidance[status]}


def check_answers(spec, profile, answers, manifest, collection):
    """Compare one exact offline proposal without publishing any actor or resource labels."""
    require(propose(spec, answers, ROOT) == profile)
    package = generate(spec, profile, ROOT)
    require(package["coverage-manifest.json"] == manifest and package["security.collection.json"] == collection)
    return answers["policy"]


def rule_evidence(plans, bindings, run):
    outcomes = (run or {}).get("assertion_outcomes")
    if outcomes is not None:
        counts = run["executed_assertions"]
        require(isinstance(outcomes, list) and counts and not run.get("report_error")
                and len(outcomes) == counts["total"] == counts["passed"] + counts["failed"]
                and outcomes.count("passed") == counts["passed"]
                and outcomes.count("failed") == counts["failed"]
                and run["cli_exit_code"] == int(bool(counts["failed"])))
        requests = sorted((req for b in bindings for req in b["requests"]),
                          key=lambda r: (r["folder_index"], r["request_index"]))
        offset = 0
        for req in requests:
            size = len(req["assertions"])
            req["outcomes"] = outcomes[offset:offset + size]
            offset += size
        require(offset == len(outcomes))

    rows = []
    seen = set()
    linked = set()
    require(isinstance(plans, list))
    for plan in plans:
        ident, decision = plan["rule_id"], plan["decision"]
        require(re.fullmatch(r"rule-[0-9a-f]{24}", ident) and ident not in seen)
        seen.add(ident)
        require(decision in ("allow", "deny", "unknown", "conditional", "filtered"))
        checks = []
        confirmed = False
        for check in plan["checks"]:
            index, leg = check["binding_index"], check["leg"]
            require(type(index) is int and 0 <= index < len(bindings))
            binding = bindings[index]
            require(binding["operation"] == plan["operation"] and leg in ("baseline", "denial", "shared_read", "list_scope", "field_visibility", "manual"))
            expected = "allow" if leg in ("baseline", "shared_read") else binding["rule"]["decision"]
            reviewed = binding["rule"]["review_state"] == "confirmed" and expected == decision
            confirmed |= reviewed
            result = "unknown"
            if binding["status"] == "generated":
                require(reviewed and leg != "manual" and (index, leg) not in linked)
                linked.add((index, leg))
                owner = binding["requests"][0]
                legs = ("list_scope",) if binding["test_id"] == LIST_TEMPLATE else ("baseline", "denial", "shared_read")
                fields = binding["test_id"] in FIELD_TEMPLATES
                if fields:
                    legs = ("baseline", "field_visibility")
                require(leg in legs)
                position = legs.index(leg)
                require(position < len(binding["requests"]))
                request = binding["requests"][position]
                if fields or binding["test_id"] == ROLE_TEMPLATE or len(binding["requests"]) != 2:
                    require(request["rule_id"] == ident)
                request["rule_id"] = ident
                if outcomes and leg == "list_scope":
                    shape, tenant, ids = request["outcomes"]
                    if shape == "passed":
                        result = "failed" if "failed" in (tenant, ids) else "passed"
                elif outcomes and leg == "field_visibility":
                    records, protection, visible = request["outcomes"]
                    if owner["outcomes"] == ["passed"]:
                        if protection == "failed":
                            result = "failed"
                        elif records == "passed":
                            result = visible
                elif outcomes and (leg == "baseline" or owner["outcomes"] == ["passed"]):
                    result = "failed" if "failed" in request["outcomes"] else "passed"
            checks.append({"binding_index": index, "leg": leg, "result": result})
        results = {c["result"] for c in checks}
        result = "failed" if "failed" in results else (
            "passed" if results == {"passed"} else "unknown")
        rows.append({"rule_id": ident, "decision": decision, "confirmed": confirmed,
                     "checks": checks, "result": result})
    for i, binding in enumerate(bindings):
        if binding["requests"]:
            required = "list_scope" if binding["test_id"] == LIST_TEMPLATE else "denial"
            if binding["test_id"] in FIELD_TEMPLATES:
                required = "field_visibility"
                require((i, "baseline") in linked)
            if binding["test_id"] == ROLE_TEMPLATE:
                require((i, "baseline") in linked)
            require((i, required) in linked)
            if len(binding["requests"]) == 3:
                require((i, "baseline") in linked and (i, "shared_read") in linked)
    return {"confirmed": sum(r["confirmed"] for r in rows),
            "fully_observed": sum(bool(r["checks"]) and all(c["result"] != "unknown" for c in r["checks"])
                                  for r in rows),
            "rules": rows}


def build(manifest, collection, run=None, policy=None):
    outcomes = manifest["outcomes"]
    ids = {row["test_id"] for row in outcomes}
    require(all(re.fullmatch(r"[A-Z0-9]+(?:-[A-Z0-9]+)+-[0-9]{3,}", name) for name in ids))
    for field in ("total_catalog_tests", "generated_scenarios", "generated_requests"):
        require(type(manifest[field]) is int)
    require(ids and len(ids) == manifest["total_catalog_tests"])
    candidates = set(manifest["structural_candidate_ids"])
    templates = set(manifest["supported_test_ids"])
    require(candidates <= ids and templates <= ids)
    for field in ("structural_candidate_ids", "supported_test_ids"):
        require(isinstance(manifest[field], list) and len(set(manifest[field])) == len(manifest[field]))
    counts = Counter(row["status"] for row in outcomes)
    require(set(counts) <= NEXT.keys())
    traces = manifest["generation_traceability"]
    require(len(traces) == len(collection["item"]) == counts["generated"] == manifest["generated_scenarios"])
    bindings, unbound, seen = [], set(), set()
    n = 0
    for row in outcomes:
        ident, status = row["test_id"], row["status"]
        if status == "unbound":
            require(ident not in unbound and "operation" not in row)
            unbound.add(ident)
            continue
        op, rule = row["operation"], row["rule"]
        key = (ident, op["method"], op["path"])
        require(key not in seen and re.fullmatch("[A-Z]+", op["method"]) and op["path"].startswith("/"))
        seen.add(key)
        require(rule["decision"] in ("deny", "allow", "invariant", "filtered") and
                rule["review_state"] in ("proposed", "confirmed", "not_applicable"))
        require(type(rule["binding_index"]) is int and isinstance(rule["allowed_statuses"], list)
                and all(type(v) is int and 100 <= v <= 599 for v in rule["allowed_statuses"]))
        require((status == "not_applicable") == (rule["review_state"] == "not_applicable"))
        require(status == "blocked" or rule["review_state"] != "proposed")
        missing = sorted({s.partition(":")[0] for s in row.get("unmet_requirements", [])})
        require(bool(missing) == (status == "blocked"))
        require(all(re.fullmatch("[a-z_]+", s) for s in missing))
        entry = {"test_id": ident, "operation": op["method"] + " " + op["path"],
                 "rule": {k: rule[k] for k in ("binding_index", "review_state", "decision", "allowed_statuses")},
                 "status": status, "missing": missing, "next": NEXT[status], "requests": []}
        if status == "generated":
            trace = traces[n]
            folder = collection["item"][n]
            fields = ident in FIELD_TEMPLATES
            listing = ident == LIST_TEMPLATE
            require(ident in templates and trace["test_id"] == ident and trace["operation"] == op
                    and rule["review_state"] == trace["profile_review_state"] == "confirmed"
                    and rule["decision"] == trace["expected_decision"] == ("filtered" if listing or fields else "deny")
                    and trace["collection_folder"] == folder["name"])
            size = len(folder["item"])
            require(len(trace["requests"]) == size and size in ((1,) if listing else (2, 3)))
            if ident == ROLE_TEMPLATE:
                require("rule_plans" in manifest and op["method"] == "GET" and
                        bool(rule["allowed_statuses"]) and set(rule["allowed_statuses"]) <= {403, 404})
            if fields or ident == ROLE_TEMPLATE:
                require(size == 2)
            if listing or fields:
                require("rule_plans" in manifest and rule["allowed_statuses"] == [200] and op["method"] == "GET")
            if size == 3:
                require(ident == "AUTHZ-TENANT-001" and "rule_plans" in manifest)
            for i, (request, item) in enumerate(zip(trace["requests"], folder["item"])):
                require(request["name"] == item["name"] and request["url"] == item["request"]["url"]
                        and request["method"] == item["request"]["method"] == op["method"])
                require(isinstance(request["name"], str))
                titles = request["assertions"]
                require(titles == [name for event in item["event"] if event["listen"] == "test"
                                   for name in assertion_names(event["script"]["exec"])])
                require(isinstance(titles, list) and titles and all(isinstance(t, str) for t in titles))
                entry["requests"].append({"folder_index": n, "request_index": i,
                                          "name": request["name"], "assertions": titles})
                require(len(titles) == (3 if listing else (1, 3 if fields else 2, 1)[i]))
                if fields or ident == ROLE_TEMPLATE or size != 2:
                    entry["requests"][-1]["rule_id"] = request.get("rule_id")
            n += 1
        bindings.append(entry)
    bindings.sort(key=lambda b: b["rule"]["binding_index"])
    require(all(b["rule"]["binding_index"] == i for i, b in enumerate(bindings)))
    require(not unbound.intersection(b["test_id"] for b in bindings))
    request_count = sum(len(b["requests"]) for b in bindings)
    require(manifest["generated_requests"] == request_count)
    report = {
        "catalog": {"definitions": len(ids), "structural_candidates": sorted(candidates),
                    "templates": sorted(templates), "unbound": sorted(unbound)},
        "binding_counts": {s: counts[s] for s in NEXT if s != "unbound"},
        "generated_requests": request_count, "matched_answer_policy": policy, "bindings": bindings,
        "execution": execution(manifest, collection, run),
        "scenario_results": {"executed": None, "passed": None, "failed": None},
    }
    if "rule_plans" in manifest:
        report["rule_evidence"] = rule_evidence(manifest["rule_plans"], bindings, run)
    return report


def markdown(report):
    cat, run = report["catalog"], report["execution"]
    lines = ["# API authorization coverage", "", "| Scope | Count |", "| --- | ---: |",
             f"| Catalog definitions | {cat['definitions']} |",
             f"| Definitions with structural candidates | {len(cat['structural_candidates'])} |",
             f"| Template IDs | {len(cat['templates'])} |",
             f"| Unbound definitions | {len(cat['unbound'])} |"]
    for status, count in report["binding_counts"].items():
        lines.append(f"| Bindings - {status} | {count} |")
    lines += [f"| Generated requests | {report['generated_requests']} |", "",
              "## Execution", "", f"Run status **{run['status']}**. {run['next']}", "",
              "Executed, passed and failed scenarios are **unknown**. JUnit counts assertions only.", ""]
    a = run["assertions"]
    if a is None:
        lines.append("Assertion results unavailable.")
    else:
        lines += ["| Reported | Passed | Failed | Errors | Skipped |", "| ---: | ---: | ---: | ---: | ---: |",
                  "| " + " | ".join(str(a[k]) for k in COUNTS) + " |"]
    if "rule_evidence" in report:
        data = report["rule_evidence"]
        lines += ["", "## Rule evidence", "",
                  f"Fully observed {data['fully_observed']} of {data['confirmed']} confirmed rules.", ""]
        for row in data["rules"]:
            scope = "confirmed" if row["confirmed"] else "unconfirmed"
            lines.append(f"- `{row['rule_id']}` {row['decision']} ({scope}) - {row['result']}")
    lines += ["", "## Profile and generated checks", "",
              "Matched answer policy " + (report["matched_answer_policy"] or "unverified") + ".", ""]
    for b in report["bindings"]:
        rule = b["rule"]
        operation = quote(b["operation"], safe="/{} -._:,'")
        lines += [f"### {b['test_id']} - `{operation}`", "",
                  f"- `bindings[{rule['binding_index']}]` - {rule['review_state']} - {rule['decision']}"]
        if rule["allowed_statuses"]:
            lines.append("- Allowed responses " + ", ".join(map(str, rule["allowed_statuses"])))
        lines.append(f"- **{b['status']}** - {b['next']}")
        if b["missing"]:
            lines.append("- Missing " + ", ".join(b["missing"]))
        for req in b["requests"]:
            name = quote(req["name"], safe=" ().-/:,'")
            lines.append(f"- Collection item {req['folder_index']}, request {req['request_index']} - `{name}`")
            if "rule_id" in req:
                lines.append(f"  - Rule `{req['rule_id']}`")
            lines.extend("  - `" + quote(t, safe=" ().-/:,'") + "`" for t in req["assertions"])
        lines.append("")
    lines += ["## Remaining scope", "", "Structural matches do not establish authorization policy.",
              "Review unbound candidates with the API owner. No framework compliance is implied.", ""]
    pending = sorted(set(cat["unbound"]).intersection(cat["structural_candidates"]))
    lines.append("- Supported templates - " + ", ".join(cat["templates"]))
    lines.append("- Unbound structural candidates - " + (", ".join(pending) or "none"))
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--execution", type=Path)
    parser.add_argument("--format", choices=("markdown", "json", "html"), default="markdown")
    for name in ("answers", "spec", "profile"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args(argv)
    try:
        manifest = json.loads((args.package / "coverage-manifest.json").read_text(encoding="utf-8"))
        collection = json.loads((args.package / "security.collection.json").read_text(encoding="utf-8"))
        run = json.loads(args.execution.read_text(encoding="utf-8")) if args.execution else None
        require(not args.execution or isinstance(run, dict))
        policy = None
        if any((args.answers, args.spec, args.profile)):
            require(all((args.answers, args.spec, args.profile)))
            policy = check_answers(parse_yaml(args.spec), parse_yaml(args.profile),
                                   read_answers(args.answers), manifest, collection)
        report = build(manifest, collection, run, policy)
        if args.format == "html":
            print(html_report(report))
        elif args.format == "json":
            print(json.dumps(report, indent=2))
        else:
            print(markdown(report))
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, RecursionError):
        print("Cannot verify report inputs. Check the package, matching run and optional draft inputs. "
              "Regenerate older artifacts with the current tools.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
