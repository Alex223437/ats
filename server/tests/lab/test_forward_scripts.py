"""deploy/forward.sh and deploy/mirror.sh against local repositories and a stand-in for
docker: every record has to reach GitHub, also after an outage and a commit from elsewhere."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

DEPLOY = Path(__file__).resolve().parents[3] / "deploy"
pytestmark = pytest.mark.skipif(
    not (DEPLOY.is_dir() and shutil.which("flock") and shutil.which("git")),
    reason="needs the deploy scripts, git and flock",
)
# Answers for the image and "runs" the strategies by writing the record of $DAY.
DOCKER = """#!/usr/bin/env bash
if [ "$1" = image ]; then echo sha256:abc; exit 0; fi
if [ -n "${FAIL:-}" ]; then echo "no network"; exit 1; fi
mkdir -p "$RECORDS"; echo "{\\"day\\": \\"$DAY\\"}" > "$RECORDS/$DAY.json"
"""


class Server:
    def __init__(self, root: Path, script: str, kind: str):
        self.github, self.clone, self.elsewhere = (root / n for n in ("github", "clone", "home"))
        self.root, self.script, self.records = root, script, self.clone / kind / "2027"
        self.env = {
            **os.environ,
            "PATH": f"{root / 'bin'}:{os.environ['PATH']}",
            "GIT_CONFIG_GLOBAL": str(root / "gitconfig"),
            "RECORDS": str(self.records),
        }
        (root / "gitconfig").write_text("[init]\n\tdefaultBranch = main\n")
        self.git(root, "init", "-q", "--bare", "github")
        self.git(root, "clone", "-q", "github", "home")
        self.commit_elsewhere("start")
        self.git(root, "clone", "-q", "github", "clone")
        (root / "bin").mkdir()
        (root / "bin" / "docker").write_text(DOCKER)
        (root / "bin" / "docker").chmod(0o755)
        (root / "deploy").mkdir()
        shutil.copy(DEPLOY / script, root / "deploy")
        (root / "deploy" / ".env").write_text(
            "FORWARD_IMAGE=image\nMIRROR_IMAGE=image\nFORWARD_REGISTRY=frozen/x\n"
            f"FORWARD_DIR={self.clone}\n"
        )

    def git(self, where: Path, *args: str) -> str:
        done = subprocess.run(["git", *args], cwd=where, env=self.env, check=True, text=True,
                              capture_output=True)  # fmt: skip
        return done.stdout.strip()

    def commit_elsewhere(self, message: str) -> None:
        (self.elsewhere / "README.md").write_text(message)
        self.git(self.elsewhere, "add", ".")
        who = ("-c", "user.name=me", "-c", "user.email=me@example.com")
        self.git(self.elsewhere, *who, "commit", "-q", "-m", message)
        self.git(self.elsewhere, "push", "-q", "origin", "main")

    def run(self, day: str, **env: str) -> int:
        command = ["bash", str(self.root / "deploy" / self.script)]
        done = subprocess.run(command, env={**self.env, "DAY": day, **env}, capture_output=True)
        return done.returncode

    def published(self) -> list[str]:
        files = self.git(self.github, "ls-tree", "-r", "--name-only", "main").splitlines()
        return [Path(name).stem for name in files if name.endswith(".json")]


@pytest.mark.parametrize(("script", "kind"), [("forward.sh", "journal"), ("mirror.sh", "mirror")])
def test_an_outage_and_a_commit_from_elsewhere_do_not_cut_the_records_off(tmp_path, script, kind):
    server = Server(tmp_path, script, kind)
    assert server.run("2027-01-13") == 0
    assert server.published() == ["2027-01-13"]

    # GitHub is away for one run; before the next one somebody edits the README there.
    away = tmp_path / "away"
    server.github.rename(away)
    assert server.run("2027-01-14") != 0
    away.rename(server.github)
    server.git(server.elsewhere, "pull", "-q")
    server.commit_elsewhere("README by hand")

    assert server.run("2027-01-15") == 0
    assert server.published() == ["2027-01-13", "2027-01-14", "2027-01-15"]
    assert "README by hand" in server.git(server.github, "log", "--format=%s", "main")
    assert server.run("2027-01-15") == 0  # the repeated run has nothing to add
    assert len(server.published()) == 3


def test_a_failed_run_is_reported_and_the_next_one_writes_the_record(tmp_path):
    server = Server(tmp_path, "forward.sh", "journal")
    assert server.run("2027-01-13", FAIL="1") == 1
    assert server.published() == []
    assert server.run("2027-01-13") == 0
    assert server.git(server.github, "log", "-1", "--format=%s", "main") == "Journal 2027-01-13"
