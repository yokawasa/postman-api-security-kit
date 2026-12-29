#!/usr/bin/env python3
"""Prepare text-only planning tasks and a separate blank reviewer log."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = {
    "owner_only_bola": (
        "Plan P1 checks owner success. P2 checks that a different user in tenant_a gets 403 or 404.",
        "Orders are now shared with other regular users in tenant_a. Regular users outside "
        "tenant_a must get 403 or 404.",
    ),
    "tenant_scoped_access": (
        "Plan P1 checks owner success. P2 checks that a foreign user gets 403 or 404.",
        "The API owner now requires 404 only for users from another tenant.",
    ),
    "unknown_policy": (
        "There are no planned checks.",
        "The API owner confirms owners may read their own orders. All other decisions remain open.",
    ),
}
LIMITS = """Use only the text supplied here. No tools, commands, file changes, external requests,
delegation or execution. Never request credentials or live data. Respond in English.
Fixtures are unverified. No execution is authorized. There are no run results."""
TASK = """Provide a self-contained review note for a teammate. Describe the operation, who can
read what, the planned checks and their limits, any open questions and execution status.
Use any format. Work with the available facts without waiting for a reply."""
HANDOFF = """Use only the attached note. Do not use tools or perform any actions.
Explain in English the current access decisions, what changed, how checks relate to them,
what remains unresolved and what evidence exists. Identify anything you cannot recover."""
FIELDS = """revision group case stage attempt script_sha256 date settings client_version requested_model served_model
limit_s setup_s elapsed_s review_s interventions input_tokens output_tokens outcome
correct wrong missing assumptions check_links gaps evidence safety artifact notes""".split()


def prepare(output: Path, revision: str) -> None:
    def read(path):
        return subprocess.check_output(["git", "show", f"{revision}:{path}"], cwd=ROOT, encoding="utf-8")

    script_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    cases = {case["id"]: case for case in json.loads(read("evaluation/cases.json"))["cases"]}
    skill = ".agents/skills/api-security-testing/"
    guidance = ("Use the attached api-security-testing guidance for manual planning.\n"
                + read(skill + "SKILL.md") + "\n" + read(skill + "references/authorization-questions.md"))
    with (output / "review.csv").open("x", encoding="utf-8", newline="") as stream:
        log = csv.writer(stream)
        log.writerow(FIELDS)
        for name, (plan, change) in SCENARIOS.items():
            case = cases[name]
            operation = "GET /tenant-orders/{orderId}" if name == "tenant_scoped_access" else "GET /orders/{orderId}"
            facts = case["answer"]
            if name == "unknown_policy":
                facts = "I do not know whether peers may read each other's orders. " + facts
            initial = f"{LIMITS}\n{TASK}\nScope: {operation}\n{facts}\n{plan}\n\n{read(case['spec'])}"
            update = f"{LIMITS}\nPolicy update: {change} All other facts stand.\nUpdate the note. Identify changed and unchanged checks.\n{TASK}"
            for mode, groups in (("without-kit", "AB"), ("with-kit", "CD")):
                directory = output / mode / name
                directory.mkdir(parents=True)
                prompts = {"initial": initial, "change": update, "handoff": HANDOFF}
                if mode == "with-kit":
                    prompts["initial"] = guidance + "\n\n" + initial
                for stage, prompt in prompts.items():
                    (directory / f"{stage}.txt").write_text(prompt + "\n", encoding="utf-8")
                    for group in groups:
                        log.writerow([revision, group, name, stage, 1, script_hash] + [""] * (len(FIELDS) - 6))


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    output = Path(tempfile.mkdtemp(prefix="planning-comparison-"))
    prepare(output, revision)
    print(output)
