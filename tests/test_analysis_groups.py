import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mcp_gmx_vmd import analysis
from mcp_gmx_vmd.gromacs import Context, GromacsCmdResult
from mcp_gmx_vmd.models import AnalysisParams


class AnalysisGroupTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.ctx = Context(working_dir=work.name)
        self.files = dict(trajectory_file="md.xtc", structure_file="md.gro")
        for name in self.files.values():
            (Path(work.name) / name).touch()

    async def test_index_group_reaches_each_prompt(self):
        cases = [
            ("rmsd", {"selection": "Backbone"}, "rms", "Backbone\nBackbone\n"),
            ("rmsf", {"selection": "C-alpha"}, "rmsf", "C-alpha\n"),
            ("rmsd", {"selection": "0"}, "rms", "0\n0\n"),
            ("rmsf", {}, "rmsf", "protein\n"),
        ]
        for kind, options, command, expected in cases:
            with self.subTest(kind=kind, options=options):
                params = AnalysisParams(analysis_type=kind, **self.files, **options)
                output = self.ctx.working_dir / f"analysis_{kind}.xvg"
                output.write_text("@ title \"fixture\"\n0 0.1\n1 0.3\n")
                with patch.object(analysis, "run_gromacs_command") as run, \
                        patch.object(analysis, f"plot_{kind}"):
                    run.return_value = GromacsCmdResult(
                        success=True, stdout="", stderr="", return_code=0, command=command
                    )
                    result = await analysis.analyze_trajectory(self.ctx, params)
                run.assert_awaited_once()
                self.assertEqual(run.await_args.args[1], command)
                self.assertEqual(run.await_args.args[3], expected)
                self.assertAlmostEqual(result.statistics["mean"], 0.2)

    async def test_invalid_group_does_not_launch_gromacs(self):
        for group in ("  ", "Protein\nBackbone", "1 2"):
            with self.subTest(group=group), patch.object(analysis, "run_gromacs_command") as run:
                params = AnalysisParams(analysis_type="rmsd", selection=group, **self.files)
                with self.assertRaisesRegex(analysis.AnalysisError, "selection"):
                    await analysis.analyze_trajectory(self.ctx, params)
                run.assert_not_awaited()
