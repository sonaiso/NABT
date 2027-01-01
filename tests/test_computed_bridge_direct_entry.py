"""Direct-entry dependency checks; this does not run the full oracle replay."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "tools/interpretive_links_regression.py"

# Python's -c mode normally includes the working directory. Remove that aid and
# reproduce the search path of `PYTHONPATH=src python -B tools/<entry>.py`.
PROBE = r"""
import json
from pathlib import Path
import runpy
import sys

entry = Path(sys.argv[1]).resolve()
root = entry.parents[1]
tools_dir, src_dir = root / 'tools', root / 'src'
excluded = {root, tools_dir, src_dir}
retained = [item for item in sys.path
            if item and Path(item).resolve() not in excluded]
sys.path[:] = [str(tools_dir), str(src_dir), *retained]
before = list(sys.path)
root_present_before = any(Path(item).resolve() == root for item in before)
if root_present_before or any(name == 'tools' or name.startswith('tools.')
                              for name in sys.modules):
    raise RuntimeError('Direct-entry probe inherited repository import access')

namespace = runpy.run_path(str(entry), run_name='nabt_direct_entry_probe')
checked = namespace['check_dependencies']()
print(json.dumps({
    'evidence_kind': 'DIRECT_ENTRY_DEPENDENCY_CHECK_ONLY',
    'full_oracle_replay_performed': False,
    'root_present_before': root_present_before,
    'path_prefix_before': before[:2],
    'root_registered_after': any(Path(item).resolve() == root for item in sys.path),
    'dependency_freeze': namespace['DEPENDENCIES'].relative_to(root).as_posix(),
    'dependency_sha256': checked['sha256'],
    'dependency_file_count': len(checked['files']),
}))
"""


class ComputedBridgeDirectEntryTests(unittest.TestCase):
    def test_direct_entry_checks_dependencies_without_cwd_package_access(self):
        run = subprocess.run(
            [sys.executable, "-B", "-c", PROBE, str(ENTRY)],
            cwd=ROOT,
            env={**os.environ, "PYTHONPATH": "src"},
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        report = json.loads(run.stdout)
        self.assertEqual(report["evidence_kind"], "DIRECT_ENTRY_DEPENDENCY_CHECK_ONLY")
        self.assertIs(report["full_oracle_replay_performed"], False)
        self.assertIs(report["root_present_before"], False)
        self.assertEqual(report["path_prefix_before"],
                         [str(ROOT / "tools"), str(ROOT / "src")])
        self.assertIs(report["root_registered_after"], True)
        freeze = (ROOT / report["dependency_freeze"]).resolve()
        self.assertTrue(freeze.is_relative_to(ROOT))
        raw = freeze.read_bytes()
        self.assertEqual(report["dependency_sha256"], sha256(raw).hexdigest())
        self.assertEqual(report["dependency_file_count"], len(json.loads(raw)["files"]))
        self.assertGreater(report["dependency_file_count"], 0)


if __name__ == "__main__":
    unittest.main()
