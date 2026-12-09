"""Commandes locales : tests, qualité et politique de chaîne logicielle."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from supply_chain import check_repository

ROOT = Path(__file__).resolve().parents[1]
SERVICES = ("catalog", "quiz")


def run(command, cwd, report=None):
    print(f"\n[{cwd.name}] {' '.join(command)}", flush=True)
    if report is None:
        result = subprocess.run(command, cwd=cwd, check=False)
    else:
        result = subprocess.run(
            command, cwd=cwd, check=False, capture_output=True, text=True, encoding="utf-8"
        )
        report.write_text(result.stdout, encoding="utf-8")
        if report.suffix == ".json":
            for error in json.loads(result.stdout or "[]"):
                location = error["location"]
                print(
                    f"{error['filename']}:{location['row']}:{location['column']}: "
                    f"{error['code']} {error['message']}"
                )
        else:
            print(result.stdout, end="")
        print(result.stderr, end="", file=sys.stderr)
    if result.returncode:
        raise SystemExit(1)


def test(service):
    report_dir = ROOT / "reports" / service
    report_dir.mkdir(parents=True, exist_ok=True)
    run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests",
            "--import-mode=importlib",
            "-o",
            "pythonpath=.",
            f"--junitxml={report_dir / 'tests.xml'}",
        ],
        ROOT / "services" / service,
    )


def lint_paths(cwd, targets, report_dir):
    report_dir.mkdir(parents=True, exist_ok=True)
    run(
        [sys.executable, "-m", "ruff", "check", *targets, "--output-format=json"],
        cwd,
        report_dir / "ruff.json",
    )
    run(
        [sys.executable, "-m", "ruff", "format", "--check", *targets],
        cwd,
        report_dir / "format.txt",
    )


def lint(service):
    lint_paths(ROOT / "services" / service, ["app", "tests"], ROOT / "reports" / service)


def lint_tools():
    lint_paths(ROOT, ["scripts", "tests"], ROOT / "reports" / "tools")


def test_policy():
    run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_supply_chain.py"],
        ROOT,
    )


def supply_chain_policy():
    errors = check_repository(ROOT)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        raise SystemExit(1)
    print("Politique de chaîne logicielle : OK", flush=True)


def main():
    commands = ["test", "lint", "verify", "supply-chain-policy", "test-policy", "lint-tools"]
    commands += [f"{action}-{service}" for action in ("test", "lint") for service in SERVICES]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=commands)
    command = parser.parse_args().command
    if command == "supply-chain-policy":
        supply_chain_policy()
        return
    if command == "test-policy":
        test_policy()
        return
    if command == "lint-tools":
        lint_tools()
        return
    if "-" in command:
        action, service = command.split("-", 1)
        (test if action == "test" else lint)(service)
        return
    if command in ("test", "verify"):
        for service in SERVICES:
            test(service)
        test_policy()
    if command in ("lint", "verify"):
        for service in SERVICES:
            lint(service)
        lint_tools()
    if command == "verify":
        supply_chain_policy()


if __name__ == "__main__":
    main()
