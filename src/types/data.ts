import type { SpecVersion } from "../config/spec";
import { isTraceMetricKey, type TraceMetricKey } from "../config/traceMetrics";

export type MetricKey = "ipc" | "score" | TraceMetricKey;

export interface MetadataEntry {
  hash: string;
  title: string;
  date: number;
}

export type BranchMetadata = Record<string, MetadataEntry>;

export interface RunList {
  runs: string[];
  notes: Record<string, string>;
}

const RUN_ID_PATTERN = /^(?:imported-)?\d+$/;

export function compareRunIds(a: string, b: string): number {
  const normalizedA = a.startsWith("imported-") ? a.slice(9) : a;
  const normalizedB = b.startsWith("imported-") ? b.slice(9) : b;
  return Number(normalizedA) - Number(normalizedB) || a.localeCompare(b);
}

export interface BranchList {
  default: string;
  branches: string[];
}

export interface SubsetList {
  default: string;
  subsets: string[];
}

export type ReportEntry = Partial<Record<MetricKey, number>>;
export type ReportPayload = Record<string, ReportEntry>;

export interface NormalizedRun {
  runId: string;
  hash: string;
  title: string;
  dateMs: number;
  note: string | undefined;
  coverage: string | null;
  specVersion: SpecVersion;
}

export function isMetricKey(key: string): key is MetricKey {
  return key === "ipc" || key === "score" || isTraceMetricKey(key);
}

export function assertBranchList(value: unknown): BranchList {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("branch.json must be an object with default and branches");
  }
  const obj = value as Record<string, unknown>;
  if (
    typeof obj.default !== "string" ||
    !Array.isArray(obj.branches) ||
    obj.branches.some((item) => typeof item !== "string") ||
    !obj.branches.includes(obj.default)
  ) {
    throw new Error(
      "branch.json must include a default contained in the branches array",
    );
  }
  return { default: obj.default, branches: obj.branches as string[] };
}

export function assertSubsetList(value: unknown): SubsetList {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("subset.json must be an object with default and subsets");
  }
  const obj = value as Record<string, unknown>;
  if (
    typeof obj.default !== "string" ||
    !Array.isArray(obj.subsets) ||
    obj.subsets.some((item) => typeof item !== "string") ||
    !obj.subsets.includes(obj.default)
  ) {
    throw new Error(
      "subset.json must include a default contained in the subsets array",
    );
  }
  return { default: obj.default, subsets: obj.subsets as string[] };
}

export function assertBranchMetadata(value: unknown): BranchMetadata {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("metadata.json must map run IDs to metadata");
  }
  for (const [runId, raw] of Object.entries(value)) {
    if (!RUN_ID_PATTERN.test(runId)) {
      throw new Error(
        `run_id must be numeric or imported-numeric string, got: ${runId}`,
      );
    }
    if (!raw || typeof raw !== "object") {
      throw new Error(`run ${runId} must be an object`);
    }
    const entry = raw as Record<string, unknown>;
    if (
      typeof entry.hash !== "string" ||
      typeof entry.title !== "string" ||
      typeof entry.date !== "number"
    ) {
      throw new Error(
        `run ${runId} must include string hash/title and number date`,
      );
    }
  }

  return value as BranchMetadata;
}

export function assertRunList(value: unknown): RunList {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("list.json must be an object");
  }
  const obj = value as Record<string, unknown>;
  if (
    !Array.isArray(obj.runs) ||
    obj.runs.some(
      (runId) => typeof runId !== "string" || !RUN_ID_PATTERN.test(runId),
    ) ||
    new Set(obj.runs).size !== obj.runs.length ||
    !obj.notes ||
    typeof obj.notes !== "object" ||
    Array.isArray(obj.notes)
  ) {
    throw new Error("list.json must contain unique run IDs and a notes object");
  }
  const runs = obj.runs as string[];
  for (const [runId, note] of Object.entries(obj.notes)) {
    if (!runs.includes(runId) || typeof note !== "string") {
      throw new Error(`invalid note for run ${runId}`);
    }
  }
  return value as RunList;
}

export function assertReportPayload(value: unknown): ReportPayload {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new Error(
      "report json must be an object mapping benchmark to metric object",
    );
  }

  const payload = value as Record<string, unknown>;
  for (const [benchmark, rawMetric] of Object.entries(payload)) {
    if (!benchmark) {
      throw new Error("benchmark key cannot be empty");
    }
    if (
      !rawMetric ||
      typeof rawMetric !== "object" ||
      Array.isArray(rawMetric)
    ) {
      throw new Error(`benchmark ${benchmark} must map to a metric object`);
    }

    const metricObj = rawMetric as Record<string, unknown>;
    const keys = Object.keys(metricObj);
    if (!keys.length) {
      throw new Error(
        `benchmark ${benchmark} must contain at least one metric`,
      );
    }

    for (const key of keys) {
      if (!isMetricKey(key)) {
        throw new Error(`unsupported metric key ${key}`);
      }
      const val = metricObj[key];
      if (typeof val !== "number" || !Number.isFinite(val)) {
        throw new Error(
          `metric ${key} for ${benchmark} must be a finite number`,
        );
      }
    }
  }

  return payload as ReportPayload;
}
