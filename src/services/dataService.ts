import type { ChartConfig } from "../config/tabs";
import { specVersionFromSubset } from "../config/spec";
import { normalizeReportPayload } from "./benchmarkService";
import {
  assertBranchList,
  assertReportPayload,
  assertBranchMetadata,
  assertRunList,
  assertSubsetList,
  compareRunIds,
  type NormalizedRun,
  type ReportPayload,
} from "../types/data";

async function fetchJson(path: string, signal?: AbortSignal): Promise<unknown> {
  const response = await fetch(path, { signal });
  if (!response.ok) {
    throw new Error(`failed to fetch ${path}: ${response.status}`);
  }
  return response.json();
}

export async function loadBranchList(tab: ChartConfig, signal?: AbortSignal) {
  const path = `${tab.datasetRoot}/branch.json`;
  const response = await fetch(path, { signal });
  if (response.status === 404 && tab.supportsMetricSelector) {
    return { default: "", branches: [] };
  }
  if (!response.ok) {
    throw new Error(`failed to fetch ${path}: ${response.status}`);
  }
  const payloadRaw = await response.json();
  return assertBranchList(payloadRaw);
}

export async function loadSubsetList(
  tab: ChartConfig,
  branch: string,
  signal?: AbortSignal,
) {
  const payloadRaw = await fetchJson(
    `${tab.datasetRoot}/${branch}/subset.json`,
    signal,
  );
  return assertSubsetList(payloadRaw);
}

function getDatasetPath(
  tab: ChartConfig,
  branch: string,
  subset?: string,
): string {
  if (subset) {
    return `${tab.datasetRoot}/${branch}/${subset}`;
  }
  return `${tab.datasetRoot}/${branch}`;
}

export async function loadRunIndex(
  tab: ChartConfig,
  branch: string,
  subset?: string,
  signal?: AbortSignal,
): Promise<NormalizedRun[]> {
  if (!subset) throw new Error("subset is required to load runs");
  const [metadataRaw, listRaw] = await Promise.all([
    fetchJson(`${tab.datasetRoot}/${branch}/metadata.json`, signal),
    fetchJson(`${getDatasetPath(tab, branch, subset)}/list.json`, signal),
  ]);
  const metadata = assertBranchMetadata(metadataRaw);
  const list = assertRunList(listRaw);
  return list.runs
    .map((runId) => {
      const entry = metadata[runId];
      if (!entry) throw new Error(`missing metadata for run ${runId}`);
      return {
        runId,
        hash: entry.hash,
        title: entry.title,
        dateMs: entry.date > 1e12 ? entry.date : entry.date * 1000,
        note: list.notes[runId],
        coverage: tab.coverage,
        specVersion: specVersionFromSubset(subset),
      };
    })
    .sort((a, b) => compareRunIds(a.runId, b.runId));
}

export async function loadReport(
  tab: ChartConfig,
  branch: string,
  hash: string,
  subset?: string,
  signal?: AbortSignal,
): Promise<ReportPayload> {
  const payloadRaw = await fetchJson(
    `${getDatasetPath(tab, branch, subset)}/${hash}.json`,
    signal,
  );
  const payload = assertReportPayload(payloadRaw);
  return tab.metricKey === "score"
    ? normalizeReportPayload(
        payload,
        subset ? specVersionFromSubset(subset) : undefined,
      )
    : payload;
}

export function formatDate(value: Date | number): string {
  const date = value instanceof Date ? value : new Date(value);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

export function formatPathLabel(value: string): string {
  return value.replace(/\//g, " · ");
}

export function formatSubsetLabel(value: string, drop_spec: boolean): string {
  const parts = value.split("/");
  const specIndex = parts.findIndex((part) => /^spec(?:06|17|26)$/i.test(part));
  if (drop_spec && specIndex >= 0) parts.splice(specIndex, 1);
  if (parts[0] === "default") parts.shift();
  return formatPathLabel(parts.join("/"));
}

export function getDateRange(
  startDate: string,
  endDate: string,
): { startMs: number; endMs: number } {
  const start = new Date(`${startDate}T00:00:00`).getTime();
  const end = new Date(`${endDate}T23:59:59`).getTime();
  return { startMs: start, endMs: end };
}
