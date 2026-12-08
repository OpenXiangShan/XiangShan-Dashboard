"""Update dashboard data from GitHub artifacts or local results."""

import calendar
import heapq
import json
import logging
import lzma
import re
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import count
from pathlib import Path
from zipfile import BadZipFile, ZipFile
import zlib

from requests import RequestException

from modules.config import UpdateConfig
from modules.github import GitHub
from modules.json import (
    MetadataJson,
    ReportRegressionJson,
    ReportTestJson,
    ReportTraceJson,
    RunListJson,
)


DATA_PATH = Path(__file__).parent.parent.parent / "data"


def workflow_events(config: UpdateConfig, include_manual: bool) -> tuple[str, ...]:
    """Return the workflow events to query for a configuration."""
    if not include_manual or config.event == "workflow_dispatch":
        return (config.event,)
    return (config.event, "workflow_dispatch")


def workflow_runs_for_commit(
    gh: GitHub,
    config: UpdateConfig,
    sha: str,
    *,
    all_workflows: bool = False,
    include_manual: bool = False,
) -> list[dict]:
    runs = []
    for event in workflow_events(config, include_manual):
        for page in count(1):
            result = gh.actions.list_workflow_runs(
                config.owner,
                config.repo_name,
                branch=config.branch,
                event=event,
                status="completed",
                head_sha=sha,
                per_page=100,
                page=page,
            )["workflow_runs"]
            runs.extend(result)
            if len(result) < 100:
                break
    if include_manual:
        # GitHub returns each event stream newest first. Restore that ordering
        # after combining streams so the selected run is deterministic.
        runs.sort(key=lambda run: run["id"], reverse=True)
    return (
        runs
        if all_workflows
        else [run for run in runs if run["name"] == config.workflow]
    )


def append_commit(
    metadata: MetadataJson,
    run_list: RunListJson,
    run_id: int,
    sha: str,
    commit: dict,
    note: str | None = None,
) -> None:
    metadata.add(
        run_id,
        sha,
        commit["commit"]["message"].splitlines()[0],
        int(
            calendar.timegm(
                time.strptime(
                    commit["commit"]["committer"]["date"], "%Y-%m-%dT%H:%M:%SZ"
                )
            )
        ),
    )
    run_list.add(run_id, note)


def add_to_index(path: Path, key: str, value: str) -> None:
    if path.exists():
        with path.open("r", encoding="utf-8") as source:
            index = json.load(source)
    else:
        index = {"default": value, key: []}
    if value in index[key]:
        return
    index[key].append(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as output:
        json.dump(index, output, indent=2, separators=(",", ": "))


def register_dataset(config: UpdateConfig, root: Path) -> None:
    branch_path = config.branch_path(root)
    branch = branch_path.relative_to(root / config.type_).as_posix()
    subset = config.data_path(root).relative_to(branch_path).as_posix()
    add_to_index(root / config.type_ / "branch.json", "branches", branch)
    add_to_index(branch_path / "subset.json", "subsets", subset)


@dataclass
class UpdateTarget:
    config: UpdateConfig
    metadata: MetadataJson
    run_list: RunListJson


class GithubUpdater:
    """Fetch and store results from completed GitHub workflow runs."""

    def __init__(
        self,
        gh: GitHub,
        config: UpdateConfig | Sequence[UpdateConfig],
        page_limit: int = 3,
        data_root: Path = DATA_PATH,
    ) -> None:
        self.gh = gh
        self.configs = (config,) if isinstance(config, UpdateConfig) else tuple(config)
        if not self.configs:
            raise ValueError("At least one update config is required")
        self.config = self.configs[0]
        if any(config.batch_key != self.config.batch_key for config in self.configs):
            raise ValueError(
                "Batch configs must share repository, branch, event, and discovery"
            )
        self.page_limit = page_limit
        self.data_root = data_root

    def run(self, include_failure: bool = False, include_manual: bool = False) -> None:
        metadata_by_path: dict[Path, MetadataJson] = {}
        targets: list[UpdateTarget] = []
        for config in self.configs:
            metadata_path = config.branch_path(self.data_root) / "metadata.json"
            if metadata_path not in metadata_by_path:
                metadata_by_path[metadata_path] = MetadataJson.from_json(metadata_path)
            targets.append(
                UpdateTarget(
                    config,
                    metadata_by_path[metadata_path],
                    RunListJson.from_json(
                        config.data_path(self.data_root) / "list.json"
                    ),
                )
            )
        if self.config.discovery == "commits":
            self._update_by_commits(targets, include_failure, include_manual)
        else:
            self._update_by_runs(targets, include_failure, include_manual)
        saved_metadata: set[Path] = set()
        for target in targets:
            if not target.run_list.runs:
                continue
            config = target.config
            metadata_path = config.branch_path(self.data_root) / "metadata.json"
            if metadata_path not in saved_metadata:
                target.metadata.to_json(metadata_path)
                saved_metadata.add(metadata_path)
            target.run_list.to_json(
                config.data_path(self.data_root) / "list.json"
            )
            register_dataset(config, self.data_root)

    def _get_artifacts(self, run_id: int) -> list[dict]:
        artifacts = []
        for page in count(1):
            result = self.gh.actions.list_workflow_run_artifacts(
                self.config.owner,
                self.config.repo_name,
                run_id,
                page=page,
            )["artifacts"]
            if not result:
                break
            artifacts.extend(result)
        return artifacts

    def _successful_job_artifacts(self, run_id: int, artifacts: list[dict]) -> list[dict]:
        """Keep successful jobs and weekly partial scores missing fewer than 10 points."""
        jobs = self.gh.get(
            f"repos/{self.config.owner}/{self.config.repo_name}/actions/runs/{run_id}/jobs",
            params={"per_page": 100},
        )["jobs"]
        artifact_types = {
            name: cfg.type_
            for cfg in self.configs
            for name in (cfg.artifact_name, *cfg.artifact_aliases)
        }
        def completed_at(job):
            return max([job["completed_at"] or ""] + [
                step["completed_at"] or "" for step in job.get("steps", [])
            ])

        kept = []
        for artifact in artifacts:
            # The uploading job is the first matching job to finish after the upload
            owners = [
                job
                for job in jobs
                if (m := re.search(r"\(([^)]+)\)$", job["name"]))
                and artifact["name"].endswith("-" + m.group(1))
                and completed_at(job) >= artifact["created_at"]
            ]
            owner = min(owners, key=completed_at, default=None)
            target_type = artifact_types.get(artifact["name"], self.config.type_)
            if owner is not None and owner["conclusion"] == "success":
                kept.append(artifact)
            elif (
                owner is not None
                and target_type == "weekly"
                and owner["conclusion"] in ("failure", "cancelled")
            ):
                try:
                    log = self.gh.get_raw(
                        f"repos/{self.config.owner}/{self.config.repo_name}/actions/jobs/{owner['id']}/logs"
                    ).text
                except RequestException:
                    logging.warning("  -> Cannot verify partial job %s, skip", owner["id"])
                    continue
                counts = re.findall(r"Summary: total=(\d+).*?completed=(\d+) failed=\d+", log)
                if not counts:
                    counts = [(t, c) for c, t in re.findall(r"Checkpoints\s*:\s*(\d+)/(\d+)", log)]
                if counts:
                    total, completed = map(int, counts[-1])
                    if total > 0 and 0 <= total - completed < 10:
                        artifact["partial_note"] = f"partial {completed}/{total}"
                        kept.append(artifact)
            else:
                logging.warning("  -> %s not from a successful job, skip", artifact["name"])
        return kept

    def _update_by_commits(
        self,
        targets: list[UpdateTarget],
        include_failure: bool = False,
        include_manual: bool = False,
    ) -> None:
        pending = targets.copy()
        for page in count(1):
            commits = self.gh.commits.list_commits(
                self.config.owner,
                self.config.repo_name,
                sha=self.config.branch,
                page=page,
                per_page=10,
            )
            if not commits:
                break

            for commit in commits:
                sha = commit["sha"]
                logging.info("Checking commit %s", sha)
                pending = [
                    target
                    for target in pending
                    if target.config.type_ == "trace"
                    or not target.run_list.exists(target.metadata, sha)
                ]
                if not pending:
                    break
                active = [
                    target
                    for target in pending
                    if not target.run_list.exists(target.metadata, sha)
                ]
                if not active:
                    continue

                runs = workflow_runs_for_commit(
                    self.gh,
                    self.config,
                    sha,
                    all_workflows=True,
                    include_manual=include_manual,
                )
                if not runs:
                    logging.info("  -> No workflow related, skip")
                    continue
                artifacts_by_run: dict[int, list[dict]] = {}
                for target in active:
                    matching = [
                        run for run in runs if run["name"] == target.config.workflow
                    ]
                    if not matching:
                        continue
                    if len(matching) > 1:
                        logging.warning(
                            "  -> Multiple workflow runs found, using the first one"
                        )
                    run = matching[0]
                    partial = (
                        run["conclusion"] != "success"
                        and target.config.repo == "gem5"
                        and target.config.type_ == "trace"
                    )
                    if run["conclusion"] != "success" and not (
                        include_failure or partial
                    ):
                        logging.warning("  -> Workflow run failed, skip")
                        continue
                    if run["id"] not in artifacts_by_run:
                        run_artifacts = self._get_artifacts(run["id"])
                        if run["conclusion"] != "success" and not include_failure:
                            run_artifacts = self._successful_job_artifacts(
                                run["id"], run_artifacts
                            )
                        artifacts_by_run[run["id"]] = run_artifacts
                    artifacts = artifacts_by_run[run["id"]]
                    self._store_run(target, run, sha, commit, artifacts)

            if not pending or len(commits) < 10 or page >= self.page_limit:
                break

    def _iter_event_runs(self, event: str) -> Iterator[dict]:
        for page in range(1, self.page_limit + 1):
            runs = self.gh.actions.list_workflow_runs(
                self.config.owner,
                self.config.repo_name,
                branch=self.config.branch,
                event=event,
                status="completed",
                page=page,
                per_page=10,
            )["workflow_runs"]
            yield from runs
            if len(runs) < 10:
                break

    def _iter_runs(self, include_manual: bool = False) -> Iterator[dict]:
        """Yield completed runs for all requested events, newest first."""
        streams = [
            self._iter_event_runs(event)
            for event in workflow_events(self.config, include_manual)
        ]
        if len(streams) == 1:
            yield from streams[0]
            return

        seen: set[int] = set()
        for run in heapq.merge(*streams, key=lambda run: run["id"], reverse=True):
            if run["id"] not in seen:
                seen.add(run["id"])
                yield run

    def _update_by_runs(
        self,
        targets: list[UpdateTarget],
        include_failure: bool = False,
        include_manual: bool = False,
    ) -> None:
        commits_by_sha: dict[str, dict] = {}
        for run in self._iter_runs(include_manual):
            logging.info("Checking workflow run %s", run["id"])
            matching = [
                target for target in targets if target.config.workflow == run["name"]
            ]
            if not matching:
                continue
            # gem5 weekly runs often have a few failed jobs; keep the rest
            partial = run["conclusion"] != "success" and self.config.repo == "gem5"
            if run["conclusion"] != "success" and not (include_failure or partial):
                logging.warning("  -> Workflow run failed, skip")
                continue
            sha = run["head_sha"]
            matching = [
                target
                for target in matching
                if str(run["id"]) not in target.run_list.runs
                and not (
                    target.config.type_ == "trace"
                    and any(
                        target.metadata.data[rid].hash == sha
                        and int(rid.removeprefix("imported-")) >= run["id"]
                        for rid in target.run_list.runs
                    )
                )
            ]
            if not matching:
                continue

            if sha not in commits_by_sha:
                commits_by_sha[sha] = self.gh.commits.get_commit(
                    self.config.owner, self.config.repo_name, sha
                )
            artifacts = self._get_artifacts(run["id"])
            if partial:
                artifacts = self._successful_job_artifacts(run["id"], artifacts)
            for target in matching:
                self._store_run(target, run, sha, commits_by_sha[sha], artifacts)

    def _store_run(
        self,
        target: UpdateTarget,
        run: dict,
        sha: str,
        commit: dict,
        available_artifacts: list[dict],
    ) -> None:
        config = target.config
        if config.type_ == "test":
            artifacts = [
                artifact
                for artifact in available_artifacts
                if artifact["name"].startswith(config.artifact_name)
            ]
        else:
            for name in (config.artifact_name, *config.artifact_aliases):
                artifacts = [
                    artifact
                    for artifact in available_artifacts
                    if artifact["name"] == name and not artifact.get("expired")
                ]
                if artifacts:
                    break
        if not artifacts:
            logging.info("  -> No artifact, skip")
            return
        logging.info("  -> Found %d artifacts", len(artifacts))

        if config.type_ == "test":
            report = ReportTestJson()
            for artifact in artifacts:
                logging.info("  -> Download %s ...", artifact["name"])
                body = self.gh.actions.download_artifact(
                    config.owner, config.repo_name, artifact["id"]
                )
                if isinstance(body, bytes):
                    testcase = artifact["name"][len(config.artifact_name) :]
                    report.append(testcase, float(body.decode("utf-8").strip()))
                elif isinstance(body, ZipFile):
                    extra = [
                        name
                        for name in body.namelist()
                        if not name.startswith(config.artifact_name)
                    ]
                    if extra:
                        logging.warning(
                            "  -> Artifact %s contains non-ipc files: %s, ignore",
                            artifact["name"],
                            extra,
                        )
                    report.append_artifact_zip(body)
                else:
                    logging.warning("    -> unknown file type, ignore")
            note = None
        elif config.type_ == "trace":
            report = ReportTraceJson()
            note = None
            for artifact in artifacts:
                logging.info("  -> Download %s ...", artifact["name"])
                candidate = ReportTraceJson()
                try:
                    body = self.gh.actions.download_artifact(
                        config.owner, config.repo_name, artifact["id"]
                    )
                    if isinstance(body, bytes):
                        text = body.decode("utf-8").strip()
                        if text.startswith("{"):
                            cand_note = candidate.append_metrics_summary(
                                json.loads(text)
                            )
                        else:
                            cand_note = candidate.append_score_txt(text)
                    elif isinstance(body, ZipFile):
                        extra = [
                            name
                            for name in body.namelist()
                            if not (
                                Path(name).name == "metrics_summary.json"
                                or (
                                    Path(name).name.startswith("score")
                                    and Path(name).name.endswith(".txt")
                                )
                            )
                        ]
                        if extra:
                            logging.warning(
                                "  -> Artifact %s contains unexpected files: %s, ignore",
                                artifact["name"],
                                extra,
                            )
                        cand_note = candidate.append_artifact_zip(body)
                    else:
                        logging.warning("    -> unknown file type, ignore")
                        continue
                except (
                    BadZipFile,
                    EOFError,
                    OSError,
                    zlib.error,
                    lzma.LZMAError,
                    RequestException,
                    ValueError,
                    KeyError,
                    UnicodeDecodeError,
                    RecursionError,
                ) as exc:
                    logging.warning(
                        "  -> Invalid trace artifact %s: %s, skip",
                        artifact["name"],
                        exc,
                    )
                    continue
                if not candidate._data:
                    continue
                report._data.update(candidate._data)
                note = artifact.get("partial_note", cand_note)
            if not report._data:
                return
            # Replace any older run ID recorded for the same SHA on trace suites.
            stale_ids = [
                rid
                for rid in target.run_list.runs
                if target.metadata.data[rid].hash == sha and rid != str(run["id"])
            ]
            for rid in stale_ids:
                target.run_list.runs.remove(rid)
                target.run_list.notes.pop(rid, None)
        else:
            report = ReportRegressionJson()
            note = None
            for artifact in artifacts:
                logging.info("  -> Download %s ...", artifact["name"])
                body = self.gh.actions.download_artifact(
                    config.owner, config.repo_name, artifact["id"]
                )
                if isinstance(body, bytes):
                    note = report.append_score_txt(body.decode("utf-8").strip())
                elif isinstance(body, ZipFile):
                    extra = [
                        name
                        for name in body.namelist()
                        if not (name.startswith("score") and name.endswith(".txt"))
                    ]
                    if extra:
                        logging.warning(
                            "  -> Artifact %s contains score files: %s, ignore",
                            artifact["name"],
                            extra,
                        )
                    note = report.append_artifact_zip(body)
                else:
                    logging.warning("    -> unknown file type, ignore")
                note = artifact.get("partial_note", note)
            if not report._data:
                return

        append_commit(target.metadata, target.run_list, run["id"], sha, commit, note)
        report.to_json(config.data_path(self.data_root) / f"{sha}.json")


class LocalUpdater:
    """Import local results and fetch their metadata from GitHub."""

    def __init__(
        self,
        gh: GitHub,
        config: UpdateConfig,
        local_path: Path,
        data_root: Path = DATA_PATH,
    ) -> None:
        self.gh = gh
        self.config = config
        self.local_path = local_path
        self.data_root = data_root
        self.data_path = config.data_path(data_root)
        self.branch_path = config.branch_path(data_root)

    def run(self) -> None:
        if self.config.type_ == "test":
            if not self.local_path.is_dir():
                raise ValueError(f"Invalid local data dir: {self.local_path}")
        elif self.config.type_ == "trace":
            if not self.local_path.is_file():
                raise ValueError(f"Invalid local data file: {self.local_path}")
        else:
            if not self.local_path.is_file():
                raise ValueError(f"Invalid local data file: {self.local_path}")
            if self.config.repo == "gem5":
                raise NotImplementedError(
                    "Local update for gem5 regression is not implemented yet"
                )

        metadata = MetadataJson.from_json(self.branch_path / "metadata.json")
        run_list = RunListJson.from_json(self.data_path / "list.json")
        sha = input("Please input the commit hash for this data: ")
        commit = self.gh.commits.get_commit(
            self.config.owner, self.config.repo_name, sha
        )
        runs = workflow_runs_for_commit(self.gh, self.config, sha)
        if not runs:
            logging.info(
                "No workflow run found for this commit; enter the run id manually"
            )
            run_id_text = input(
                "Please input the workflow run id for this data, enter to abort: "
            )
            if not run_id_text:
                logging.info("No workflow run id provided, abort")
                return
            run_id = int(run_id_text)
        else:
            if len(runs) > 1:
                logging.warning("Multiple workflow runs found, using the first one")
            run_id = runs[0]["id"]

        if self.config.type_ == "test":
            report = ReportTestJson()
            for file in self.local_path.iterdir():
                if file.is_file() and file.name.startswith(self.config.artifact_name):
                    logging.info("  -> Processing %s ...", file.name)
                    testcase = file.name[len(self.config.artifact_name) :]
                    with file.open("r", encoding="utf-8") as result:
                        report.append(testcase, float(result.read().strip()))
            note = None
        elif self.config.type_ == "trace":
            report = ReportTraceJson()
            if self.local_path.suffix == ".zip":
                with ZipFile(self.local_path) as archive:
                    note = report.append_artifact_zip(archive)
            elif self.local_path.suffix == ".json":
                payload = json.loads(self.local_path.read_text(encoding="utf-8"))
                note = report.append_metrics_summary(payload)
            else:
                note = report.append_score_txt(
                    self.local_path.read_text(encoding="utf-8").strip()
                )
        else:
            report = ReportRegressionJson()
            with self.local_path.open("r", encoding="utf-8") as result:
                note = report.append_score_txt(result.read().strip())

        append_commit(metadata, run_list, run_id, sha, commit, note)
        report.to_json(self.data_path / f"{sha}.json")
        metadata.to_json(self.branch_path / "metadata.json")
        run_list.to_json(self.data_path / "list.json")
        register_dataset(self.config, self.data_root)
