"""Vérifier les références immuables des workflows et des images de base."""

import re
import shlex
from pathlib import Path

ACTION_USE = re.compile(r"""^\s*(?:-\s*)?uses:\s*['"]?([^\s'"#]+)""")
ACTION_SHA = re.compile(r".+@[0-9a-f]{40}")
IMAGE_DIGEST = re.compile(r"[^@\s]+@sha256:[0-9a-f]{64}")


def docker_lines(path):
    pending = ""
    start = 1
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.lstrip().startswith("#"):
            continue
        if not pending:
            start = number
        continued = line.rstrip().endswith("\\")
        pending += line.rstrip().removesuffix("\\") + " "
        if not continued:
            yield start, pending
            pending = ""
    if pending:
        yield start, pending


def check_repository(root: Path) -> list[str]:
    errors = []
    workflows = root / ".github" / "workflows"
    for path in sorted([*workflows.glob("*.yml"), *workflows.glob("*.yaml")]):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            match = ACTION_USE.match(line)
            if not match:
                continue
            reference = match[1]
            if reference.startswith("./"):
                continue
            pinned = (
                IMAGE_DIGEST.fullmatch(reference.removeprefix("docker://"))
                if reference.startswith("docker://")
                else ACTION_SHA.fullmatch(reference)
            )
            if not pinned:
                errors.append(f"{path.relative_to(root)}:{number}: action sans référence immuable")

    dockerfiles = sorted((root / "services").rglob("Dockerfile"))
    if (root / "Dockerfile").exists():
        dockerfiles.append(root / "Dockerfile")
    for path in dockerfiles:
        stages = set()
        for number, line in docker_lines(path):
            if not re.match(r"\s*FROM\s", line, re.IGNORECASE):
                continue
            try:
                tokens = shlex.split(line, comments=True)
            except ValueError:
                errors.append(f"{path.relative_to(root)}:{number}: FROM invalide")
                continue
            index = 1
            while index < len(tokens) and tokens[index].startswith("--"):
                index += 1 if "=" in tokens[index] else 2
            image = tokens[index] if index < len(tokens) else ""
            if image.lower() != "scratch" and image.lower() not in stages:
                if not IMAGE_DIGEST.fullmatch(image):
                    errors.append(f"{path.relative_to(root)}:{number}: image sans digest SHA-256")
            if len(tokens) > index + 2 and tokens[index + 1].upper() == "AS":
                stages.add(tokens[index + 2].lower())
    return errors
