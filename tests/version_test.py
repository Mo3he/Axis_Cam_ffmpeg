"""Offline regression tests for stable FFmpeg tags and draft decisions."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class VersionTest(unittest.TestCase):
    def setUp(self):
        self.work = ROOT / f".version-test-work-{os.getpid()}"
        self.work.mkdir()
        self.addCleanup(shutil.rmtree, self.work)
        (self.work / "ci").mkdir()
        (self.work / "app").mkdir()
        (self.work / "bin").mkdir()
        for name in ("resolve-version.sh", "apply-version.sh"):
            shutil.copy(ROOT / "ci" / name, self.work / "ci" / name)
        shutil.copy(ROOT / ".acap.json", self.work / ".acap.json")
        for arch in ("arm", "aarch64"):
            (self.work / arch).mkdir()
            shutil.copy(ROOT / arch / "Dockerfile", self.work / arch / "Dockerfile")
            dockerfile = self.work / arch / "Dockerfile"
            dockerfile.write_text(re.sub(r"(?m)^ARG FFMPEG_VERSION=.*$",
                                        "ARG FFMPEG_VERSION=9.0.3",
                                        dockerfile.read_text()))
        (self.work / "app/package.conf").write_text("VERSION=9.0.3\n")
        self.tool("gh", """if [ "$1" = api ]; then
printf '%s\\n' "$TEST_TAGS"
elif [ -n "$TEST_PUBLISHED" ] && [ "$3" = "$TEST_PUBLISHED" ]; then
echo false
else
exit 1
fi
""")
        self.tool("curl", """case "$*" in
*"/ffmpeg-9.1.tar.xz") printf 'upstream archive' ;;
*) exit 1 ;;
esac
""")
        self.env = dict(os.environ, PATH=f"{self.work / 'bin'}:{os.environ['PATH']}",
                        TEST_TAGS="n9.0.3\nn9.1\nn9.1-dev\nn9.2-dev\nv99.0.0",
                        TEST_PUBLISHED="", EVENT_NAME="schedule",
                        INPUT_VERSION="", INPUT_FORCE="false", GITHUB_OUTPUT="")

    def tool(self, name, body):
        path = self.work / "bin" / name
        path.write_text("#!/bin/sh\nset -eu\n" + body)
        path.chmod(0o755)

    def resolve(self, **env):
        result = subprocess.run(["bash", "ci/resolve-version.sh"], cwd=self.work,
                                env=dict(self.env, **env), check=True,
                                text=True, capture_output=True)
        return {key.strip(): value for key, value in
                (line.split(" : ", 1) for line in result.stdout.splitlines()
                 if " : " in line)}

    def assert_decision(self, version, build, release, **env):
        result = self.resolve(**env)
        self.assertEqual((result["target"], result["build"], result["release"]),
                         (version, build, release))

    def test_minor_release_keeps_upstream_and_normalizes_package(self):
        self.assert_decision("9.1.0", "true", "true")
        output = self.work / "outputs"
        self.assertEqual(self.resolve(GITHUB_OUTPUT=str(output))["upstream"], "9.1")
        self.assertIn("version=9.1.0\n", output.read_text())
        self.assertIn("upstream=9.1\n", output.read_text())

    def test_patch_tags_sort_numerically(self):
        self.assert_decision("9.1.10", "true", "true",
                             TEST_TAGS="n9.1\nn9.1.2\nn9.1.10\nn9.2-dev")

    def test_unchanged_normalized_version_skips_schedule(self):
        (self.work / "app/package.conf").write_text("VERSION=9.1.0\n")
        path = self.work / "arm/Dockerfile"
        path.write_text(path.read_text().replace("ARG FFMPEG_VERSION=9.0.3",
                                                "ARG FFMPEG_VERSION=9.1"))
        self.assert_decision("9.1.0", "false", "false")

    def test_manual_force_and_pull_request(self):
        self.assert_decision("9.0.4", "true", "true", INPUT_VERSION="v9.0.4")
        self.assert_decision("9.0.3", "true", "true", INPUT_FORCE="true",
                             TEST_TAGS="n9.0.3")
        self.assert_decision("9.1.0", "true", "false", EVENT_NAME="pull_request")

    def test_published_target_steps_suffix(self):
        self.assert_decision("9.1.0-1", "true", "true", TEST_PUBLISHED="v9.1.0")

    def test_apply_keeps_upstream_tarball_version(self):
        subprocess.run(["bash", "ci/apply-version.sh", "9.1.0", "9.1"],
                       cwd=self.work, env=self.env, check=True, capture_output=True)
        digest = hashlib.sha256(b"upstream archive").hexdigest()
        for arch in ("arm", "aarch64"):
            dockerfile = (self.work / arch / "Dockerfile").read_text()
            self.assertIn("ARG FFMPEG_VERSION=9.1\n", dockerfile)
            self.assertIn(f"ARG FFMPEG_SHA256={digest}\n", dockerfile)
        self.assertIn("VERSION=9.1.0\n", (self.work / "app/package.conf").read_text())


if __name__ == "__main__":
    unittest.main()
