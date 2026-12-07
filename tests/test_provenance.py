from pathlib import Path
import subprocess
import tempfile
import unittest

from irrimphysics.provenance import engine_provenance, executable_provenance


def commit_fixture(path: Path, *, git_dir: Path | None = None) -> str:
    options = ["--separate-git-dir", str(git_dir)] if git_dir else []
    subprocess.run(["git", "init", "-q", *options, str(path)], check=True)
    subprocess.run(
        ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
         "commit", "--allow-empty", "-qm", path.name],
        cwd=path, check=True,
    )
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=path, text=True).strip()


class ProvenanceTests(unittest.TestCase):
    def test_empty_vendor_directory_is_not_parent_checkout(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            root_sha = commit_fixture(root)
            (root / "vendor" / "vplanet").mkdir(parents=True)
            result = engine_provenance(root)
            self.assertEqual(result["irrimphysics_commit"], root_sha)
            self.assertIsNone(result["vplanet_commit"])
            self.assertIsNone(result["rows_commit"])
            self.assertIsNone(result["dustphysics_commit"])

    def test_initialized_checkout_with_gitfile_uses_its_own_head(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "parent"
            root_sha = commit_fixture(root)
            vendor_sha = commit_fixture(
                root / "vendor" / "vplanet",
                git_dir=Path(temp) / "linked-git-dir",
            )
            result = engine_provenance(root)
            self.assertNotEqual(vendor_sha, root_sha)
            self.assertEqual(result["vplanet_commit"], vendor_sha)
            dust_sha = commit_fixture(root / "vendor" / "dustphysics")
            self.assertEqual(engine_provenance(root)["dustphysics_commit"], dust_sha)

    def test_fingerprints_actual_artifact_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            executable = Path(temp) / "vplanet"
            executable.write_bytes(b"abc")
            result = executable_provenance(executable)
            self.assertEqual(result["path"], str(executable.resolve()))
            self.assertEqual(result["sha256"],
                "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")

    def test_input_fingerprint_changes_with_bytes(self):
        from irrimphysics.provenance import file_provenance
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "mesa.csv"
            path.write_text("original")
            first = file_provenance(path)
            path.write_text("changed")
            self.assertNotEqual(first["sha256"], file_provenance(path)["sha256"])

    def test_python_provenance_records_running_environment(self):
        import platform
        import sys
        from importlib.metadata import version
        from irrimphysics.provenance import python_provenance
        result = python_provenance()
        self.assertEqual(result["version"], platform.python_version())
        self.assertEqual(result["executable"], sys.executable)
        self.assertEqual(result["distributions"]["pytest"], version("pytest"))
