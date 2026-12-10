"""Tests for GEM5 trace artifact ingestion into XiangShan-Dashboard."""

import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock
from zipfile import BadZipFile, ZIP_BZIP2, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from modules.config import CONFIG_BY_ID, UpdateConfig
from modules.json import ReportTraceJson
from modules.updater import GithubUpdater


def make_zip(files: dict[str, str]) -> ZipFile:
    buf = io.BytesIO()
    with ZipFile(buf, "w") as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    buf.seek(0)
    return ZipFile(buf, "r")


class TraceConfigTest(unittest.TestCase):
    def test_trace_configs_registered_and_paths(self) -> None:
        root = Path("/tmp/data")
        expected = {
            "trace-gem5-google-0.3c-xs-dev": (
                "gem5 Trace Performance Test(0.3c)",
                "score-trace-google-0.3c",
                "commits",
                "push",
                root / "trace/gem5/xs-dev/default/google-0.3c",
            ),
            "trace-gem5-cbp-0.3c-xs-dev": (
                "gem5 Trace Performance Test(0.3c)",
                "score-trace-cbp-0.3c",
                "commits",
                "push",
                root / "trace/gem5/xs-dev/default/cbp-0.3c",
            ),
            "trace-gem5-google-xs-dev": (
                "gem5 Weekly Performance Test",
                "score-trace-google",
                "runs",
                "schedule",
                root / "trace/gem5/xs-dev/default/google",
            ),
            "trace-gem5-cbp-xs-dev": (
                "gem5 Weekly Performance Test",
                "score-trace-cbp",
                "runs",
                "schedule",
                root / "trace/gem5/xs-dev/default/cbp",
            ),
        }
        for config_id, (wf, art, disc, ev, path) in expected.items():
            cfg = CONFIG_BY_ID[config_id]
            self.assertEqual(cfg.type_, "trace")
            self.assertEqual(cfg.workflow, wf)
            self.assertEqual(cfg.artifact_name, art)
            self.assertEqual(cfg.discovery, disc)
            self.assertEqual(cfg.event, ev)
            self.assertEqual(cfg.data_path(root), path)
            self.assertEqual(cfg.branch_path(root), root / "trace/gem5/xs-dev")

    def test_trace_config_rejects_compiler_or_missing_suite(self) -> None:
        with self.assertRaises(ValueError):
            UpdateConfig(
                "trace", "gem5", "GEM5", "wf", "score-trace-x", compiler="gcc", spec="x"
            )
        with self.assertRaises(ValueError):
            UpdateConfig("trace", "gem5", "GEM5", "wf", "score-trace-x")


class ReportTraceJsonTest(unittest.TestCase):
    def test_ingests_metrics_summary_json_and_prefers_over_score_txt(self) -> None:
        summary = {
            "schema_version": 1,
            "benchmark_type": "trace-cbp-0.3c",
            "complete": True,
            "scorable_count": 2,
            "expected_count": 2,
            "ci_score": {"ipc": 3.01, "branch_mpki": 2.45},
            "overall": {
                "ipc": 2.86,
                "cpi": 0.35,
                "branch_mpki": 2.43,
                "commit_branch_mpki": 2.45,
                "l1i_mpki": 1.12,
                "td_retiring": 0.357,
                "td_frontend": 0.12,
                "td_bad_spec": 0.04,
                "td_backend": 0.483,
                "td_core_bound": 0.25,
                "td_mem_bound": 0.233,
                "icache_stall_ratio": 0.0,
                "fsq_hungry_ratio": None,
                "ignored_internal": 999,
            },
            "categories": {
                "int": {"ipc": 2.5, "branch_mpki": 3.0},
            },
            "workloads": {
                "int_0": {"ipc": 2.5, "branch_mpki": 3.0, "l1i_mpki": 0.5},
                "fp_0": {"ipc": 3.2, "branch_mpki": 1.8, "l1i_mpki": 1.7},
            },
        }
        legacy_txt = (
            "trace-cbp-0.3c: measurement after warmup\n"
            "Trace Status IPC Branch MPKI\n"
            "int_0 passed 9.999999 9.999999\n"
            "Overall IPC (equal trace weights): 9.999999\n"
            "Overall branch MPKI (equal trace weights): 9.999999\n"
            "Failed traces: 0\n"
        )
        zf = make_zip(
            {
                "score.txt": legacy_txt,
                "metrics_summary.json": json.dumps(summary),
            }
        )
        report = ReportTraceJson()
        note = report.append_artifact_zip(zf)
        self.assertIsNone(note)
        self.assertEqual(report._data["OVERALL"]["ipc"], 2.86)
        self.assertEqual(report._data["OVERALL"]["ci_ipc"], 3.01)
        self.assertEqual(report._data["OVERALL"]["icache_stall_ratio"], 0.0)
        self.assertNotIn("fsq_hungry_ratio", report._data["OVERALL"])
        self.assertNotIn("ignored_internal", report._data["OVERALL"])
        self.assertEqual(report._data["CATEGORY(int)"]["ipc"], 2.5)
        self.assertEqual(report._data["int_0"]["ipc"], 2.5)
        self.assertEqual(report._data["fp_0"]["l1i_mpki"], 1.7)

    def test_partial_summary_returns_note_and_rejects_bad_schema(self) -> None:
        report = ReportTraceJson()
        note = report.append_metrics_summary(
            {
                "schema_version": 1,
                "complete": False,
                "scorable_count": 12,
                "expected_count": 13,
                "overall": {"ipc": 2.1},
                "workloads": {"arizona": {"ipc": 2.1}},
            }
        )
        self.assertEqual(note, "partial 12/13 traces")
        for bad in ({"schema_version": True}, {"schema_version": 2}, []):
            with self.assertRaises(ValueError):
                ReportTraceJson().append_metrics_summary(bad)

    def test_score_txt_fallback_parses_legacy_artifact(self) -> None:
        legacy_txt = (
            "trace-google-0.3c: measurement after warmup\n"
            "Trace                            Status            IPC  Branch MPKI\n"
            "arizona-128                      passed       2.100000     0.900000\n"
            "boston-256                       passed       2.300000     0.700000\n"
            "Overall IPC (equal workload weights): 2.200000\n"
            "Overall branch MPKI (equal workload weights): 0.800000\n"
            "Failed traces: 0\n"
        )
        zf = make_zip({"score.txt": legacy_txt})
        report = ReportTraceJson()
        note = report.append_artifact_zip(zf)
        self.assertIsNone(note)
        self.assertEqual(
            report._data["OVERALL"],
            {"ci_ipc": 2.2, "commit_branch_mpki": 0.8},
        )
        self.assertNotIn("ipc", report._data["OVERALL"])
        self.assertEqual(
            report._data["arizona-128"],
            {"ipc": 2.1, "commit_branch_mpki": 0.9},
        )

    def test_corrupt_zip_and_crc_errors_are_skipped_without_aborting_batch(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = CONFIG_BY_ID["trace-gem5-google-0.3c-xs-dev"]
            gh = MagicMock()
            sha_bad_dl = "b" * 40
            sha_bad_crc = "c" * 40
            sha_good = "a" * 40
            gh.commits.list_commits.return_value = [
                {
                    "sha": sha_bad_dl,
                    "commit": {
                        "message": "bad download",
                        "committer": {"date": "2026-12-08T10:02:00Z"},
                    },
                },
                {
                    "sha": sha_bad_crc,
                    "commit": {
                        "message": "bad crc",
                        "committer": {"date": "2026-12-08T10:01:00Z"},
                    },
                },
                {
                    "sha": sha_good,
                    "commit": {
                        "message": "good commit",
                        "committer": {"date": "2026-12-08T10:00:00Z"},
                    },
                },
            ]
            gh.actions.list_workflow_runs.side_effect = [
                {"workflow_runs": [{"id": 1003, "name": cfg.workflow, "conclusion": "success", "head_sha": sha_bad_dl}]},
                {"workflow_runs": [{"id": 1002, "name": cfg.workflow, "conclusion": "success", "head_sha": sha_bad_crc}]},
                {"workflow_runs": [{"id": 1001, "name": cfg.workflow, "conclusion": "success", "head_sha": sha_good}]},
            ]
            gh.actions.list_workflow_run_artifacts.side_effect = [
                {"artifacts": [{"id": 57, "name": cfg.artifact_name, "expired": False}]},
                {"artifacts": []},
                {"artifacts": [{"id": 56, "name": cfg.artifact_name, "expired": False}]},
                {"artifacts": []},
                {"artifacts": [{"id": 55, "name": cfg.artifact_name, "expired": False}]},
                {"artifacts": []},
            ]
            # Construct a valid ZIP and corrupt a byte inside the compressed payload to trigger CRC failure.
            raw_buf = io.BytesIO()
            with ZipFile(raw_buf, "w") as zf:
                zf.writestr("score_a.txt", "Overall IPC (equal trace weights): 2.0\n")
                zf.writestr("score_b.txt", "Overall IPC (equal trace weights): 3.0\n")
            corrupted_bytes = bytearray(raw_buf.getvalue())
            idx = corrupted_bytes.find(b"3.0")
            self.assertGreater(idx, 0)
            corrupted_bytes[idx] ^= 0xFF
            corrupt_multi_zip = ZipFile(io.BytesIO(corrupted_bytes), "r")

            # Construct a corrupt BZIP2 member (raises OSError: Invalid data stream).
            bz2_buf = io.BytesIO()
            with ZipFile(bz2_buf, "w", compression=ZIP_BZIP2) as zf:
                zf.writestr("metrics_summary.json", json.dumps({"schema_version": 1, "overall": {"ipc": 2.0}}))
            bz2_bytes = bytearray(bz2_buf.getvalue())
            bz2_idx = bz2_bytes.find(b"BZh")
            self.assertGreater(bz2_idx, 0)
            bz2_bytes[bz2_idx + 4] ^= 0xFF
            corrupt_bz2_zip = ZipFile(io.BytesIO(bz2_bytes), "r")

            good_zip = make_zip(
                {
                    "metrics_summary.json": json.dumps(
                        {
                            "schema_version": 1,
                            "complete": True,
                            "ci_score": {"ipc": 2.22, "branch_mpki": 0.82},
                            "overall": {
                                "ipc": 2.15,
                                "branch_mpki": 0.81,
                                "td_retiring": 0.27,
                            },
                            "workloads": {"arizona": {"ipc": 2.15}},
                        }
                    ),
                    "score.txt": "ignored when json exists\n",
                }
            )
            sha_bad_bz2 = "d" * 40
            gh.commits.list_commits.return_value.insert(
                2,
                {
                    "sha": sha_bad_bz2,
                    "commit": {
                        "message": "bad bz2",
                        "committer": {"date": "2026-12-08T10:00:30Z"},
                    },
                },
            )
            gh.actions.list_workflow_runs.side_effect = [
                {"workflow_runs": [{"id": 1004, "name": cfg.workflow, "conclusion": "success", "head_sha": sha_bad_dl}]},
                {"workflow_runs": [{"id": 1003, "name": cfg.workflow, "conclusion": "success", "head_sha": sha_bad_crc}]},
                {"workflow_runs": [{"id": 1002, "name": cfg.workflow, "conclusion": "success", "head_sha": sha_bad_bz2}]},
                {"workflow_runs": [{"id": 1001, "name": cfg.workflow, "conclusion": "success", "head_sha": sha_good}]},
            ]
            gh.actions.list_workflow_run_artifacts.side_effect = [
                {"artifacts": [{"id": 58, "name": cfg.artifact_name, "expired": False}]},
                {"artifacts": []},
                {"artifacts": [{"id": 57, "name": cfg.artifact_name, "expired": False}]},
                {"artifacts": []},
                {"artifacts": [{"id": 56, "name": cfg.artifact_name, "expired": False}]},
                {"artifacts": []},
                {"artifacts": [{"id": 55, "name": cfg.artifact_name, "expired": False}]},
                {"artifacts": []},
            ]
            gh.actions.download_artifact.side_effect = [
                BadZipFile("corrupt central directory"),
                corrupt_multi_zip,
                corrupt_bz2_zip,
                good_zip,
            ]
            GithubUpdater(gh, cfg, page_limit=1, data_root=root).run()
            self.assertFalse((cfg.data_path(root) / f"{sha_bad_dl}.json").exists())
            self.assertFalse((cfg.data_path(root) / f"{sha_bad_crc}.json").exists())
            self.assertFalse((cfg.data_path(root) / f"{sha_bad_bz2}.json").exists())
            out_file = cfg.data_path(root) / f"{sha_good}.json"
            self.assertTrue(out_file.is_file())
            stored = json.loads(out_file.read_text(encoding="utf-8"))
            self.assertEqual(stored["OVERALL"]["ipc"], 2.15)
            self.assertEqual(stored["OVERALL"]["ci_ipc"], 2.22)
            self.assertEqual(stored["OVERALL"]["td_retiring"], 0.27)
            self.assertTrue((root / "trace/branch.json").is_file())
            self.assertTrue((root / "trace/gem5/xs-dev/subset.json").is_file())

    def test_weekly_mixed_batch_order_independent_and_dedupes_same_sha(self) -> None:
        trace_cfg = CONFIG_BY_ID["trace-gem5-google-xs-dev"]
        spec_cfg = CONFIG_BY_ID["weekly-gem5-gcc-spec06-xs-dev"]
        for order in ([trace_cfg, spec_cfg], [spec_cfg, trace_cfg]):
            gh = MagicMock()
            gh.get.return_value = {
                "jobs": [
                    {
                        "id": 10,
                        "name": "align_test_spec06 / Run (spec06-rva23-novec-gcc16-1.0c)",
                        "conclusion": "failure",
                        "completed_at": "2026-12-08T10:10:00Z",
                    },
                    {
                        "id": 11,
                        "name": "trace_test_google / Run (trace-google)",
                        "conclusion": "failure",
                        "completed_at": "2026-12-08T10:10:00Z",
                    },
                ]
            }
            gh.get_raw.return_value = MagicMock(
                text="Summary: total=100 completed=99 failed=1\n"
            )
            artifacts = [
                {
                    "id": 1,
                    "name": spec_cfg.artifact_name,
                    "created_at": "2026-12-08T10:05:00Z",
                },
                {
                    "id": 2,
                    "name": trace_cfg.artifact_name,
                    "created_at": "2026-12-08T10:05:00Z",
                },
            ]
            updater = GithubUpdater(gh, order, page_limit=1)
            kept = updater._successful_job_artifacts(999, artifacts)
            self.assertEqual([a["name"] for a in kept], [spec_cfg.artifact_name])
            self.assertEqual(kept[0]["partial_note"], "partial 99/100")

        # Duplicate weekly runs on same SHA keep only the newest run.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            gh = MagicMock()
            sha = "d" * 40
            gh.actions.list_workflow_runs.return_value = {
                "workflow_runs": [
                    {"id": 200, "name": trace_cfg.workflow, "conclusion": "success", "head_sha": sha},
                    {"id": 100, "name": trace_cfg.workflow, "conclusion": "success", "head_sha": sha},
                ]
            }
            gh.commits.get_commit.return_value = {
                "sha": sha,
                "commit": {"message": "weekly", "committer": {"date": "2026-12-08T10:00:00Z"}},
            }
            gh.actions.list_workflow_run_artifacts.side_effect = [
                {"artifacts": [{"id": 20, "name": trace_cfg.artifact_name, "expired": False}]},
                {"artifacts": []},
            ]
            gh.actions.download_artifact.return_value = make_zip(
                {
                    "metrics_summary.json": json.dumps(
                        {"schema_version": 1, "complete": True, "overall": {"ipc": 2.5}, "workloads": {"a": {"ipc": 2.5}}}
                    )
                }
            )
            GithubUpdater(gh, trace_cfg, page_limit=1, data_root=root).run()
            run_list = json.loads((trace_cfg.data_path(root) / "list.json").read_text(encoding="utf-8"))
            self.assertEqual(run_list["runs"], ["200"])

            # Cross-batch newer run 300 on the same SHA replaces older run 200.
            gh.actions.list_workflow_runs.return_value = {
                "workflow_runs": [
                    {"id": 300, "name": trace_cfg.workflow, "conclusion": "success", "head_sha": sha},
                    {"id": 200, "name": trace_cfg.workflow, "conclusion": "success", "head_sha": sha},
                ]
            }
            gh.actions.list_workflow_run_artifacts.side_effect = [
                {"artifacts": [{"id": 30, "name": trace_cfg.artifact_name, "expired": False}]},
                {"artifacts": []},
            ]
            gh.actions.download_artifact.return_value = make_zip(
                {
                    "metrics_summary.json": json.dumps(
                        {"schema_version": 1, "complete": True, "overall": {"ipc": 2.9}, "workloads": {"a": {"ipc": 2.9}}}
                    )
                }
            )
            GithubUpdater(gh, trace_cfg, page_limit=1, data_root=root).run()
            run_list = json.loads((trace_cfg.data_path(root) / "list.json").read_text(encoding="utf-8"))
            self.assertEqual(run_list["runs"], ["300"])
            stored = json.loads((trace_cfg.data_path(root) / f"{sha}.json").read_text(encoding="utf-8"))
            self.assertEqual(stored["OVERALL"]["ipc"], 2.9)

    def test_out_of_order_push_trace_commit_is_not_skipped(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = CONFIG_BY_ID["trace-gem5-google-0.3c-xs-dev"]
            sha_new = "e" * 40
            sha_old = "f" * 40
            # Pre-populate newer commit sha_new.
            cfg.branch_path(root).mkdir(parents=True, exist_ok=True)
            (cfg.branch_path(root) / "metadata.json").write_text(
                json.dumps({"2000": {"hash": sha_new, "title": "new", "date": 1700000100}}),
                encoding="utf-8",
            )
            cfg.data_path(root).mkdir(parents=True, exist_ok=True)
            (cfg.data_path(root) / "list.json").write_text(
                json.dumps({"runs": ["2000"], "notes": {}}), encoding="utf-8"
            )
            gh = MagicMock()
            gh.commits.list_commits.return_value = [
                {"sha": sha_new, "commit": {"message": "new", "committer": {"date": "2026-12-08T10:05:00Z"}}},
                {"sha": sha_old, "commit": {"message": "old", "committer": {"date": "2026-12-08T10:00:00Z"}}},
            ]
            gh.actions.list_workflow_runs.return_value = {
                "workflow_runs": [
                    {"id": 1999, "name": cfg.workflow, "conclusion": "success", "head_sha": sha_old}
                ]
            }
            gh.actions.list_workflow_run_artifacts.side_effect = [
                {"artifacts": [{"id": 99, "name": cfg.artifact_name, "expired": False}]},
                {"artifacts": []},
            ]
            gh.actions.download_artifact.return_value = make_zip(
                {
                    "metrics_summary.json": json.dumps(
                        {"schema_version": 1, "complete": True, "overall": {"ipc": 2.3}, "workloads": {"a": {"ipc": 2.3}}}
                    )
                }
            )
            GithubUpdater(gh, cfg, page_limit=1, data_root=root).run()
            self.assertTrue((cfg.data_path(root) / f"{sha_old}.json").is_file())


if __name__ == "__main__":
    unittest.main()
