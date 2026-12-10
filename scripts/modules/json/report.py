"""Describe report.json structure"""

from dataclasses import dataclass, field, asdict
import json
import math
from pathlib import Path
import re
from zipfile import ZipFile

# report.json: { testcase: { "ipc": ipc } }
# {
#   "testcase1": { "ipc": 1.0 },
#   "testcase2": { "ipc": 0.5 },
#   ...
# }


@dataclass
class ReportJsonEntry:
    """Describe a single entry in report.json"""

    ipc: float | None = None
    score: float | None = None


@dataclass
class ReportJson:
    """Describe the entire report.json structure"""

    _data: dict[str, ReportJsonEntry] = field(default_factory=dict)

    @staticmethod
    def from_json(path: Path) -> "ReportJson":
        """Load data from a JSON file"""
        if not path.exists():
            return ReportJson()

        with open(path, "r", encoding="utf-8") as f:
            raw_data = json.load(f)
        version = raw_data["version"]

        match version:
            case 1:
                return ReportJson(
                    _data={
                        k: ReportJsonEntry(**v) for k, v in raw_data["data"].items()
                    },
                )
            case _:
                raise ValueError(f"Unsupported data version: {version}")

    def to_json(self, path: Path) -> None:
        """Save data to a JSON file"""
        path.parent.mkdir(parents=True, exist_ok=True)
        serialized = {
            testcase: {
                key: value for key, value in asdict(entry).items() if value is not None
            }
            for testcase, entry in self._data.items()
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(
                serialized,
                f,
                indent=2,
                separators=(",", ": "),
            )


class ReportTestJson(ReportJson):
    """Describe the report.json structure for Performance Test workflow"""

    def append(self, testcase: str, ipc: float) -> None:
        """Append a single testcase to report"""
        self._data[testcase] = ReportJsonEntry(ipc=ipc)

    def append_artifact_zip(self, artifact_zip: ZipFile) -> None:
        """Append multiple testcase from a artifact zip file"""
        for name in artifact_zip.namelist():
            if not name.startswith("ipc-") or name.startswith("ipc-fuzz-"):
                continue
            testcase = name.replace("ipc-", "")
            with artifact_zip.open(name) as f:
                ipc = float(f.read().decode("utf-8").strip())
            self.append(testcase, ipc)


class ReportRegressionJson(ReportJson):
    """Describe the report.json structure for Regression Workflow"""

    def append(self, testcase: str, score: float) -> None:
        """Append a single testcase to report"""
        if math.isfinite(score):
            self._data[testcase] = ReportJsonEntry(score=score)

    def append_score_txt(self, txt: str) -> str | None:
        """Append multiple testcase from a score.txt file"""
        failed = 0
        total = 0
        for line in txt.splitlines():
            # match "id.name time ref_time score coverage"
            m = re.match(
                r"^\s*((?:\d+\.)?\w+)\s+[\d\.NaN]+\s+[\d\.NaN]+\s+([\d\.NaN]+)\s+[\d\.NaN]+",
                line,
            )
            if m:
                testcase = m.group(1)
                score = float(m.group(2))
                self.append(testcase, score)
            # match Checkpoints : 545/1094
            m = re.match(r"^\s*Checkpoints\s*:\s*(\d+)/(\d+)", line)
            if m:
                success, total = int(m.group(1)), int(m.group(2))
                failed = total - success
        if failed > 0:
            return f"{failed} out of {total} checkpoints failed, score may be inaccurate"
        return None

    def append_artifact_zip(self, artifact_zip: ZipFile) -> str | None:
        """Append multiple testcase from a artifact zip file"""
        results = []
        for name in artifact_zip.namelist():
            if not (name.startswith("score") and name.endswith(".txt")):
                continue
            with artifact_zip.open(name) as f:
                txt = f.read().decode("utf-8").strip()
                if (result := self.append_score_txt(txt)) is not None:
                    results.append(result)
        if results:
            return "\n".join(results)
        return None


TRACE_METRIC_KEYS = (
    "ipc",
    "ci_ipc",
    "cpi",
    "host_kips",
    "branch_mpki",
    "commit_branch_mpki",
    "cond_mpki",
    "indirect_jump_mpki",
    "indirect_call_mpki",
    "return_mpki",
    "mbtb_taken_miss_mpki",
    "l1i_mpki",
    "l1d_mpki",
    "l2_inst_mpki",
    "l2_data_mpki",
    "l2_total_mpki",
    "l3_mpki",
    "icache_stall_ratio",
    "ftq_not_valid_ratio",
    "td_retiring",
    "td_frontend",
    "td_frontend_latency",
    "td_bad_spec",
    "td_backend",
    "td_core_bound",
    "td_mem_bound",
)


def _finite_trace_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        num = float(value)
    except OverflowError:
        return None
    return round(num, 6) if math.isfinite(num) else None


def _extract_trace_metrics(row: object) -> dict[str, float]:
    if not isinstance(row, dict):
        return {}
    extracted: dict[str, float] = {}
    for key in TRACE_METRIC_KEYS:
        if key not in row:
            continue
        num = _finite_trace_number(row[key])
        if num is not None:
            extracted[key] = num
    return extracted


@dataclass
class ReportTraceJson:
    """Describe per-commit trace microarchitectural metrics."""

    _data: dict[str, dict[str, float]] = field(default_factory=dict)

    def to_json(self, path: Path) -> None:
        """Save data to a JSON file."""
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(
                self._data,
                f,
                indent=2,
                separators=(",", ": "),
                allow_nan=False,
            )

    def append_metrics_summary(self, summary: object) -> str | None:
        """Ingest GEM5 CI metrics_summary.json (schema_version == 1)."""
        if not isinstance(summary, dict):
            raise ValueError("metrics_summary.json must be a JSON object")
        version = summary.get("schema_version")
        if isinstance(version, bool) or version != 1:
            raise ValueError(f"Unsupported trace summary schema: {version!r}")

        overall = _extract_trace_metrics(summary.get("overall"))
        ci_score = summary.get("ci_score")
        if isinstance(ci_score, dict):
            ci_ipc = _finite_trace_number(ci_score.get("ipc"))
            ci_br = _finite_trace_number(ci_score.get("branch_mpki"))
            if ci_ipc is not None:
                overall["ci_ipc"] = ci_ipc
            if ci_br is not None and "commit_branch_mpki" not in overall:
                overall["commit_branch_mpki"] = ci_br
        if overall:
            self._data["OVERALL"] = overall

        categories = summary.get("categories")
        if isinstance(categories, dict):
            for category, row in sorted(categories.items()):
                if not isinstance(category, str) or not category:
                    continue
                metrics = _extract_trace_metrics(row)
                if metrics:
                    self._data[f"CATEGORY({category})"] = metrics

        workloads = summary.get("workloads")
        if isinstance(workloads, dict):
            for workload, row in sorted(workloads.items()):
                if not isinstance(workload, str) or not workload:
                    continue
                metrics = _extract_trace_metrics(row)
                if metrics:
                    self._data[workload] = metrics

        if summary.get("complete") is False:
            scorable = summary.get("scorable_count")
            expected = summary.get("expected_count")
            if (
                isinstance(scorable, int)
                and not isinstance(scorable, bool)
                and isinstance(expected, int)
                and not isinstance(expected, bool)
            ):
                return f"partial {scorable}/{expected} traces"
            return "incomplete trace summary"
        return None

    def append_score_txt(self, txt: str) -> str | None:
        """Fallback parser for legacy trace score.txt artifacts."""
        overall: dict[str, float] = {}
        failed = 0
        for line in txt.splitlines():
            m = re.match(
                r"^\s*(\S+)\s+passed\s+(\S+)\s+(\S+)\s*$",
                line,
            )
            if m:
                name = m.group(1)
                try:
                    ipc = _finite_trace_number(float(m.group(2)))
                    br = _finite_trace_number(float(m.group(3)))
                except ValueError:
                    continue
                entry: dict[str, float] = {}
                if ipc is not None:
                    entry["ipc"] = ipc
                if br is not None:
                    entry["commit_branch_mpki"] = br
                if entry:
                    self._data[name] = entry
                continue
            m = re.match(
                r"^\s*Overall IPC\s*\([^)]*\):\s*(\S+)\s*$", line
            )
            if m:
                try:
                    ipc = _finite_trace_number(float(m.group(1)))
                except ValueError:
                    continue
                if ipc is not None:
                    overall["ci_ipc"] = ipc
                continue
            m = re.match(
                r"^\s*Overall branch MPKI\s*\([^)]*\):\s*(\S+)\s*$",
                line,
            )
            if m:
                try:
                    br = _finite_trace_number(float(m.group(1)))
                except ValueError:
                    continue
                if br is not None:
                    overall["commit_branch_mpki"] = br
                continue
            m = re.match(r"^\s*Failed traces:\s*(\d+)\s*$", line)
            if m:
                failed = int(m.group(1))
        if overall:
            self._data["OVERALL"] = overall
        if failed > 0:
            return f"{failed} trace(s) failed, score may be inaccurate"
        return None

    def append_artifact_zip(self, artifact_zip: ZipFile) -> str | None:
        """Prefer metrics_summary.json in trace artifacts, falling back to score.txt."""
        summary_members = [
            name
            for name in artifact_zip.namelist()
            if name == "metrics_summary.json"
            or name.endswith("/metrics_summary.json")
        ]
        if summary_members:
            with artifact_zip.open(summary_members[0]) as f:
                payload = json.loads(f.read().decode("utf-8"))
            return self.append_metrics_summary(payload)

        results = []
        for name in artifact_zip.namelist():
            if not (
                Path(name).name.startswith("score")
                and Path(name).name.endswith(".txt")
            ):
                continue
            with artifact_zip.open(name) as f:
                txt = f.read().decode("utf-8").strip()
                if (result := self.append_score_txt(txt)) is not None:
                    results.append(result)
        if results:
            return "\n".join(results)
        return None
