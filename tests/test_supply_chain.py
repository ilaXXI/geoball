import tempfile
import unittest
from pathlib import Path

from scripts.supply_chain import check_repository

SHA = "a" * 40
DIGEST = "b" * 64


class SupplyChainPolicyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.workflow = self.root / ".github/workflows/check.yml"
        self.workflow.parent.mkdir(parents=True)
        self.dockerfile = self.root / "services/demo/Dockerfile"
        self.dockerfile.parent.mkdir(parents=True)

    def check(self, workflow="", dockerfile=""):
        self.workflow.write_text(workflow, encoding="utf-8")
        self.dockerfile.write_text(dockerfile, encoding="utf-8")
        return check_repository(self.root)

    def test_pinned_actions_and_image(self):
        self.assertEqual(
            self.check(
                f"- uses: actions/checkout@{SHA} # v7.0.1\n",
                f"FROM python:3.13-slim@sha256:{DIGEST}\n",
            ),
            [],
        )

    def test_mutable_action_is_rejected(self):
        for reference in ("actions/checkout@v7", "actions/checkout", f"actions/checkout@{SHA}0"):
            with self.subTest(reference=reference):
                errors = self.check(f"- uses: {reference}\n")
                self.assertEqual(len(errors), 1)
                self.assertIn("check.yml:1", errors[0])

    def test_quotes_and_reusable_workflows(self):
        self.assertEqual(self.check(f'  uses: "owner/repo/.github/workflows/ci.yml@{SHA}"\n'), [])
        self.assertEqual(len(self.check("  uses: 'actions/checkout@v7'\n")), 1)

    def test_local_action_is_allowed(self):
        self.assertEqual(self.check("- uses: ./.github/actions/local\n"), [])

    def test_container_action_requires_digest(self):
        self.assertEqual(self.check(f"- uses: docker://alpine:3@sha256:{DIGEST}\n"), [])
        self.assertEqual(len(self.check("- uses: docker://alpine:3\n")), 1)

    def test_mutable_base_is_rejected(self):
        for image in ("python:3.13-slim", "python@sha256:123", "${BASE_IMAGE}"):
            with self.subTest(image=image):
                self.assertEqual(len(self.check(dockerfile=f"FROM {image}\n")), 1)

    def test_from_flags_and_comments(self):
        self.assertEqual(
            self.check(
                dockerfile=f"# FROM example\nFROM --platform=linux/amd64 python:3@sha256:{DIGEST}\n"
            ),
            [],
        )

    def test_multistage_uses_internal_stage(self):
        self.assertEqual(
            self.check(
                dockerfile=(
                    f"FROM python:3@sha256:{DIGEST} AS builder\n"
                    "FROM builder AS runtime\n"
                    "FROM scratch AS empty\n"
                )
            ),
            [],
        )

    def test_continuation_and_lowercase(self):
        self.assertEqual(
            self.check(dockerfile=f"from --platform=linux/amd64 \\\n  python:3@sha256:{DIGEST}\n"),
            [],
        )

    def test_root_dockerfile_is_checked(self):
        (self.root / "Dockerfile").write_text("FROM python:3\n", encoding="utf-8")
        self.assertEqual(len(self.check()), 1)

    def test_yaml_extension_and_line_number(self):
        (self.workflow.parent / "other.yaml").write_text(
            "steps:\n  - uses: actions/checkout@v7\n", encoding="utf-8"
        )
        self.assertIn("other.yaml:2", self.check()[0])

    def test_multiple_failures_are_reported(self):
        self.assertEqual(len(self.check("- uses: actions/checkout@v7\n", "FROM python:3\n")), 2)


if __name__ == "__main__":
    unittest.main()
