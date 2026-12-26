#!/usr/bin/env python3
"""
Unit verification suite for Systole Python operational tooling.
Tests IEEE 11073 payload synthesis, waveform generator stability, and PhysioNet conversion.
"""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.systole_bridge import TelemetryGenerator, OID_HEART_RATE, OID_ABP_SYS
from tools.physionet_converter import convert_to_systole_stream, parse_physionet_csv


class TestSystoleTools(unittest.TestCase):
    """Test suite for operational Python telemetry scripts."""

    def test_synthetic_stream_rejects_durations_that_cannot_emit_a_frame(self):
        script = Path(__file__).resolve().with_name("systole_bridge.py")
        for duration in ("0", "-1", "0.001", "nan", "inf", "1e308"):
            with self.subTest(duration=duration):
                result = subprocess.run([sys.executable, str(script), "--duration=" + duration],
                                        text=True, capture_output=True, timeout=10)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("--duration", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertFalse(result.stdout)
        good = subprocess.run([sys.executable, str(script), "--duration=0.02"],
                              text=True, capture_output=True, timeout=10)
        self.assertEqual(good.returncode, 0, good.stdout + good.stderr)
        self.assertIn("Streaming 1 frames", good.stdout)

    def test_synthetic_database_validates_options_before_opening_output(self):
        script = Path(__file__).resolve().with_name("generate_synthetic_database.py")
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "output.jsonl"
            output.write_text("existing output", encoding="utf-8")
            for flag in ("--records=0", "--records=4", "--duration=nan",
                         "--duration=0.001", "--rate=0", "--rate=inf"):
                with self.subTest(flag=flag):
                    result = subprocess.run([sys.executable, str(script), flag,
                                             "--output", str(output)], capture_output=True, text=True, timeout=10)
                    self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertEqual(output.read_text(encoding="utf-8"), "existing output")
            result = subprocess.run([sys.executable, str(script), "--records=1", "--duration=0.02",
                                     "--output", str(output)], capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("4 samples across 1 records", result.stdout)
            self.assertEqual(len(output.read_text(encoding="utf-8").splitlines()), 4)

    def test_telemetry_generator_step(self):
        """Verify waveform generator synthesizes valid scalar bounds."""
        gen = TelemetryGenerator(sample_rate_hz=200.0)
        # Advance 200 samples (1 second)
        samples = [gen.step() for _ in range(200)]
        self.assertEqual(len(samples), 200)

        # Ensure physiological ranges
        max_abp = max(s["abp_mmhg"] for s in samples)
        min_abp = min(s["abp_mmhg"] for s in samples)
        self.assertGreater(max_abp, 110.0)
        self.assertLess(max_abp, 135.0)
        self.assertGreater(min_abp, 70.0)
        self.assertLess(min_abp, 90.0)

    def test_cli_help_succeeds_without_build_tools_and_bad_commands_fail(self):
        cli = Path(__file__).resolve().with_name("systolectl")
        for arg in ("help", "--help", "-h"):
            with self.subTest(arg=arg):
                result = subprocess.run([str(cli), arg], capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("Usage: systolectl", result.stdout)
                self.assertEqual(result.stderr, "")
        invalid = subprocess.run([str(cli), "unknown"], capture_output=True, text=True, timeout=10)
        self.assertNotEqual(invalid.returncode, 0)
        self.assertEqual(invalid.stdout, "")
        self.assertIn("Unknown command: unknown", invalid.stderr)
        self.assertIn("Usage: systolectl", invalid.stderr)
        missing = subprocess.run([str(cli)], capture_output=True, text=True, timeout=10)
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("Usage: systolectl", missing.stderr)

    def test_fixed_commands_do_not_discard_extra_options(self):
        cli = Path(__file__).resolve().with_name("systolectl")
        with tempfile.TemporaryDirectory() as tmp:
            tools = Path(tmp)
            marker = tools / "called"
            for name in ("elm", "elm-test", "make"):
                stub = tools / name
                stub.write_text('#!/bin/sh\ntouch "$CALL_MARKER"\nexit 95\n', encoding="utf-8")
                stub.chmod(0o755)
            env = dict(os.environ, PATH=f"{tools}:{os.environ['PATH']}", CALL_MARKER=str(marker))
            for command in ("build", "test", "verify", "--help"):
                with self.subTest(command=command):
                    if marker.exists():
                        marker.unlink()
                    result = subprocess.run(
                        [str(cli), command, "--typo"], env=env, capture_output=True, text=True, timeout=10,
                    )
                    self.assertFalse(marker.exists(), result.stdout + result.stderr)
                    self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                    self.assertIn(f"{command} does not accept extra arguments", result.stderr)
                    self.assertEqual(result.stdout, "")

    def test_documented_bench_and_serve_commands_dispatch(self):
        cli = Path(__file__).resolve().with_name("systolectl")
        help_result = subprocess.run([str(cli), "--help"], capture_output=True, text=True, timeout=10)
        self.assertEqual(help_result.returncode, 0, help_result.stdout + help_result.stderr)
        self.assertIn("bench", help_result.stdout)
        self.assertIn("serve", help_result.stdout)
        with tempfile.TemporaryDirectory() as tmp:
            tools = Path(tmp)
            make = tools / "make"
            make.write_text('#!/bin/sh\nprintf \'%s\\n\' "$*" >> "$CALL_MARKER"\n', encoding="utf-8")
            make.chmod(0o755)
            marker = tools / "make-called"
            env = dict(os.environ, PATH=f"{tools}:{os.environ['PATH']}", CALL_MARKER=str(marker))
            for command, expected in (("bench", "bench"), ("serve", "serve")):
                if marker.exists():
                    marker.unlink()
                result = subprocess.run([str(cli), command], env=env, capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(marker.read_text(encoding="utf-8").strip(), expected)
                extra = subprocess.run(
                    [str(cli), command, "--typo"], env=env, capture_output=True, text=True, timeout=10,
                )
                self.assertEqual(extra.returncode, 2, extra.stdout + extra.stderr)
                self.assertIn(f"{command} does not accept extra arguments", extra.stderr)

    def test_build_invokes_make_for_c_fastpath(self):
        cli = Path(__file__).resolve().with_name("systolectl")
        with tempfile.TemporaryDirectory() as tmp:
            tools = Path(tmp)
            # Replace tool calls to isolate shell dispatch from the Elm SDK.
            for name, body in {
                "elm": 'test "$1" = make',
                "make": 'test "$*" = "-C c_fastpath all" && touch "$CALL_MARKER"',
            }.items():
                tool = tools / name
                tool.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
                tool.chmod(0o755)
            marker = tools / "make-called"
            env = dict(os.environ, PATH=f"{tools}:{os.environ['PATH']}",
                       CALL_MARKER=str(marker))
            result = subprocess.run([str(cli), "build"], cwd=tools, env=env,
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(marker.exists(), "C fastpath make was not called")

    def test_ieee11073_scan_report_format(self):
        """Verify IEEE 11073 APDU report conforms to specification."""
        gen = TelemetryGenerator(sample_rate_hz=100.0)
        report = gen.build_ieee11073_scan_report(1)

        self.assertEqual(report["type"], "PRST")
        self.assertEqual(report["reportNumber"], 1)
        self.assertTrue(len(report["numerics"]) >= 7)

        oids = [n["oid"] for n in report["numerics"]]
        self.assertIn(OID_HEART_RATE, oids)
        self.assertIn(OID_ABP_SYS, oids)

    def test_physionet_converter_rejects_incomplete_or_conflicting_modes(self):
        cli = Path(__file__).resolve().with_name("physionet_converter.py")
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for args in ([], ["--input", "input.csv"], ["--output", "out.jsonl"],
                         ["--synthetic", "--input", "input.csv"]):
                with self.subTest(args=args):
                    result = subprocess.run(
                        [sys.executable, str(cli), *args], cwd=directory,
                        capture_output=True, text=True, timeout=10,
                    )
                    self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                    self.assertIn("error:", result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertEqual(list(directory.iterdir()), [])

            help_result = subprocess.run(
                [sys.executable, str(cli), "--help"], cwd=directory,
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(help_result.returncode, 0)
            self.assertIn("usage:", help_result.stdout)

            synthetic_result = subprocess.run(
                [sys.executable, str(cli), "--synthetic"], cwd=directory,
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(synthetic_result.returncode, 0, synthetic_result.stderr)
            self.assertEqual(len((directory / "benchmark_record.jsonl").read_text().splitlines()), 200)

    def test_physionet_nonfinite_records_never_replace_output(self):
        cli = Path(__file__).resolve().with_name("physionet_converter.py")
        with tempfile.TemporaryDirectory() as path:
            source = Path(path) / "in.csv"
            output = Path(path) / "out.jsonl"
            output.write_text("existing", encoding="utf-8")
            for row in ("nan,1,2", "0,inf,2", "0,1,-inf", "1e308,1,2"):
                with self.subTest(row=row):
                    source.write_text("elapsed_time,MLII,V5\n" + row + "\n", encoding="utf-8")
                    result = subprocess.run([sys.executable, str(cli), "--input", str(source),
                                             "--output", str(output)], capture_output=True, text=True, timeout=10)
                    self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                    self.assertIn("finite", result.stderr)
                    self.assertEqual(output.read_text(), "existing")
            with self.assertRaisesRegex(ValueError, "finite"):
                convert_to_systole_stream([{"timestamp_sec": 0, "lead_ii": float("nan")}], output)
            self.assertEqual(output.read_text(), "existing")

    def test_physionet_converter_synthetic(self):
        """Verify synthetic PhysioNet conversion generates valid JSONL lines."""
        records = [
            {"timestamp_sec": 0.005 * i, "lead_ii": 1.2 * (i % 20 == 0)}
            for i in range(50)
        ]
        with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            convert_to_systole_stream(records, tmp_path)
            self.assertTrue(os.path.exists(tmp_path))
            with open(tmp_path, "r", encoding="utf-8") as f:
                lines = f.readlines()
            self.assertEqual(len(lines), 50)
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)


if __name__ == "__main__":
    unittest.main()
