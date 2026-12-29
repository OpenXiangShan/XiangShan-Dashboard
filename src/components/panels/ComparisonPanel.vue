<template>
  <div
    ref="exportRoot"
    class="comparison-layout"
    :class="{ 'comparison-stacked': isNarrow }"
  >
    <section class="panel-surface panel-shell">
      <div class="panel-header">
        <h2 class="panel-title comparison-title">
          <span class="title-part">
            {{ t("comparisonTitle").replace("{0}", specVersion) }}({{
              coverage
            }})
          </span>{{ " " }}
          <span class="panel-subtitle title-part">
            <span class="title-part">
              <span class="title-part">
                <template v-for="(part, index) in sourceALabel" :key="index">
                  <template v-if="index">{{ " · " }}</template>
                  <span class="title-part">{{ part }}</span>
                </template>
              </span>{{ " " }}<strong>vs</strong>
            </span>{{ " " }}
            <span class="title-part">
              <template v-for="(part, index) in sourceBLabel" :key="index">
                <template v-if="index">{{ " · " }}</template>
                <span class="title-part">{{ part }}</span>
              </template>
            </span>
          </span>
        </h2>
      </div>
      <div v-if="warnings.length" class="comparison-warnings">
        <div v-for="warning in warnings" :key="warning">{{ warning }}</div>
      </div>
      <div v-if="!benchmarkCount" class="empty">
        {{ t("comparisonNoData") }}
      </div>
      <div v-else-if="mode === 'bar'" class="comparison-charts">
        <div
          class="chart-groups"
          :style="{ '--zero-position': `${barScale.zero}%` }"
        >
          <div v-for="column in columns" :key="column.category">
            <section
              v-for="{ id, rows } in column.sections"
              :key="id"
              class="comparison-section"
              :aria-label="id === 'geomean' ? t('geomean') : id"
            >
              <div class="chart-row chart-header">
                <span v-if="id === 'geomean'">{{ t("geomean") }}</span>
                <span v-else>
                  {{ t("comparisonBenchmark")
                  }}<span class="benchmark-category">({{ id }})</span>
                </span>
                <span class="chart-axis" aria-hidden="true">
                  <span
                    v-for="tick in barScale.ticks"
                    :key="tick.position"
                    class="chart-tick"
                    :style="{ left: `${tick.position}%` }"
                  >
                    <span>{{ tick.label }}</span>
                  </span>
                </span>
                <span class="chart-value">{{ t("comparisonDiffPct") }}</span>
              </div>
              <ul class="chart-rows" role="list">
                <li
                  v-for="row in rows"
                  :key="row.name"
                  class="chart-row"
                  :class="{ 'chart-geomean': id === 'geomean' }"
                >
                  <span class="chart-benchmark">{{ row.name }}</span>
                  <span class="chart-track" aria-hidden="true">
                    <span
                      v-if="row.diffPct && Number.isFinite(row.diffPct)"
                      class="chart-bar"
                      :class="{ 'chart-bar-negative': row.diffPct < 0 }"
                      :style="{ width: barWidth(row.diffPct) }"
                    ></span>
                  </span>
                  <span class="chart-value">{{
                    formatPct(finiteDiffPct(row.diffPct))
                  }}</span>
                </li>
              </ul>
            </section>
          </div>
        </div>
      </div>
      <div v-else class="comparison-tables">
        <div
          v-for="column in columns"
          :key="column.category"
          class="table-group"
        >
          <div class="table-wrap">
            <table
              v-for="{ id, rows } in column.sections"
              :key="id"
              class="comparison-section"
            >
              <thead>
                <tr>
                  <th v-if="id === 'geomean'">{{ t("geomean") }}</th>
                  <th v-else>
                    {{ t("comparisonBenchmark")
                    }}<span class="benchmark-category">({{ id }})</span>
                  </th>
                  <th>{{ t("comparisonSourceA") }}</th>
                  <th>{{ t("comparisonSourceB") }}</th>
                  <th>{{ t("comparisonDiff") }}</th>
                  <th>{{ t("comparisonDiffPct") }}</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="row in rows"
                  :key="row.name"
                  :class="{ 'geomean-row': id === 'geomean' }"
                >
                  <td>{{ row.name }}</td>
                  <td>{{ format(row.a, id === "geomean") }}</td>
                  <td>{{ format(row.b, id === "geomean") }}</td>
                  <td :style="conditionalStyle(row.diff, maxAbsDiff)">
                    {{ format(row.diff, id === "geomean") }}
                  </td>
                  <td :style="conditionalStyle(row.diffPct, maxAbsDiffPct)">
                    {{ formatPct(row.diffPct) }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onScopeDispose, ref } from "vue";
import { toPng } from "html-to-image";
import { SPEC_BENCHMARK_GROUPS } from "../../config/spec";
import type { SpecCategory, SpecVersion } from "../../config/spec";
import {
  formatDate,
  formatPathLabel,
  formatSubsetLabel,
} from "../../services/dataService";
import type { ReportPayload } from "../../types/data";
import type {
  ComparisonMode,
  ComparisonSort,
  ComparisonSource,
} from "../../types/comparison";
import {
  EXPORT_LAYOUT_WIDTH,
  EXPORT_PIXEL_RATIO,
} from "../../constants/export";

interface ComparisonRow {
  name: string;
  a: number | null;
  b: number | null;
  diff: number | null;
  diffPct: number | null;
}

interface ComparisonSection {
  id: SpecCategory | "geomean";
  rows: ComparisonRow[];
}

const props = defineProps<{
  t: (key: string) => string;
  sources: ComparisonSource[];
  coverage: string;
  specVersion: SpecVersion;
  mode: ComparisonMode;
  sort: ComparisonSort;
}>();

const exportRoot = ref<HTMLElement | null>(null);
const narrowViewport = window.matchMedia("(max-width: 1360px)");
const isNarrow = ref(narrowViewport.matches);

function onViewportChange(event: MediaQueryListEvent) {
  isNarrow.value = event.matches;
}

narrowViewport.addEventListener("change", onViewportChange);
onScopeDispose(() => {
  narrowViewport.removeEventListener("change", onViewportChange);
});

const sources = computed(() => props.sources);
const sourceALabel = computed(() => sourceLabelParts(sources.value[0]));
const sourceBLabel = computed(() => sourceLabelParts(sources.value[1]));
const benchmarkGroups: readonly SpecCategory[] = ["int", "fp"];
const benchmarkSections = computed(() =>
  benchmarkGroups.map((id) => ({ id, rows: buildRows(id) })),
);
const benchmarkRows = computed(() =>
  benchmarkSections.value.flatMap(({ rows }) => rows),
);
const benchmarkCount = computed(() => benchmarkRows.value.length);
const geomeanRows = computed(() => [
  ...benchmarkSections.value.map(({ id, rows }) => makeGeomeanRow(id, rows)),
  makeGeomeanRow("suite", benchmarkRows.value),
]);
const allRows = computed(() => [
  ...benchmarkRows.value,
  ...geomeanRows.value,
]);
const columns = computed(() => {
  const benchmarkContent = benchmarkSections.value.map(({ id, rows }) => ({
    id,
    rows: sortBenchmarks(rows),
  }));
  const summary: ComparisonSection = { id: "geomean", rows: geomeanRows.value };
  if (isNarrow.value) {
    return [{ category: "stacked", sections: [...benchmarkContent, summary] }];
  }

  const [int, fp] = benchmarkContent;
  const shorterCategory = int.rows.length <= fp.rows.length ? int.id : fp.id;
  return benchmarkContent.map((section) => ({
    category: section.id,
    sections: section.id === shorterCategory ? [section, summary] : [section],
  }));
});
const maxAbsDiff = computed(() => maxAbsolute(allRows.value, "diff"));
const maxAbsDiffPct = computed(() => maxAbsolute(allRows.value, "diffPct"));
const barScale = computed(() => {
  const values = allRows.value.map(
    ({ diffPct }) => finiteDiffPct(diffPct) ?? 0,
  );
  const min = Math.min(0, ...values);
  const max = Math.max(0, ...values);
  const unit = Math.max(-min, max) || 1;
  const hasDiff = min !== max;
  const negative = hasDiff ? -min / unit : 1;
  const positive = hasDiff ? max / unit : 1;

  const intervals = 4;
  let negativeIntervals = Math.round(
    (negative / (negative + positive)) * intervals,
  );
  if (negative > 0 && positive > 0) {
    negativeIntervals = Math.min(intervals - 1, Math.max(1, negativeIntervals));
  }
  const positiveIntervals = intervals - negativeIntervals;
  const requiredStep = Math.max(
    negative / Math.max(1, negativeIntervals),
    positive / Math.max(1, positiveIntervals),
  );
  const targetStep = requiredStep * unit || unit;
  const magnitude = 10 ** Math.floor(Math.log10(targetStep)) || targetStep;
  const factor =
    [1, 2, 2.5, 5, 10].find((value) => value * magnitude >= targetStep) ?? 10;
  const step = Math.max(requiredStep, factor * (magnitude / unit));
  const span = intervals * step;
  const zero = (negativeIntervals / intervals) * 100;
  const ticks = Array.from({ length: intervals + 1 }, (_, index) => {
    const value = (index - negativeIntervals) * step * unit;
    return {
      position: (index / intervals) * 100,
      label: `${Number(value.toPrecision(3))}%`,
    };
  });

  return { zero, unit, span, ticks };
});
const warnings = computed(() => {
  const result: string[] = [];
  const a = sources.value[0];
  const b = sources.value[1];
  const aCoverage = sourceCoverage(a);
  const bCoverage = sourceCoverage(b);

  for (const source of [a, b]) {
    if (source?.clipboardError) result.push(source.clipboardError);
  }

  for (const source of [a, b]) {
    if (source?.runId === "custom" && !source.clipboard?.coverage) {
      result.push(
        props
          .t("comparisonCoverageMissing")
          .replace("{0}", source.id.toUpperCase()),
      );
    }
  }
  if (aCoverage && bCoverage && !sameCoverage(aCoverage, bCoverage)) {
    result.push(
      props
        .t("comparisonCoverageMismatch")
        .replace("{0}", aCoverage)
        .replace("{1}", bCoverage),
    );
  }

  const aVersion = sourceSpecVersion(a);
  const bVersion = sourceSpecVersion(b);
  if (aVersion && bVersion && aVersion !== bVersion) {
    result.push(
      props
        .t("comparisonSpecMismatch")
        .replace("{0}", aVersion)
        .replace("{1}", bVersion),
    );
  }

  const aRun = a.runs.find((item) => item.runId === a.runId);
  const bRun = b.runs.find((item) => item.runId === b.runId);
  for (const [run, source] of [
    [aRun, a],
    [bRun, b],
  ] as const) {
    const note = source.runId === "custom" ? source.clipboard?.note : run?.note;
    if (note) {
      result.push(
        props
          .t("comparisonNote")
          .replace("{0}", source.id.toUpperCase())
          .replace("{1}", note),
      );
    }
  }

  return result;
});

function buildRows(category: SpecCategory): ComparisonRow[] {
  const a = sources.value[0]?.payload || {};
  const b = sources.value[1]?.payload || {};
  const names = SPEC_BENCHMARK_GROUPS[props.specVersion][category].benchmarks;

  return names.map((name) =>
    makeRow(name, metric(a[name]), metric(b[name])),
  );
}

function sortBenchmarks(rows: ComparisonRow[]): ComparisonRow[] {
  const sorted = [...rows];
  if (props.sort === "diff") {
    sorted.sort((a, b) => {
      const aDiff = finiteDiffPct(a.diffPct) ?? -Infinity;
      const bDiff = finiteDiffPct(b.diffPct) ?? -Infinity;
      return aDiff === bDiff ? 0 : bDiff - aDiff;
    });
  } else {
    sorted.sort((a, b) => a.name.localeCompare(b.name));
  }

  return sorted;
}

function makeGeomeanRow(name: string, rows: ComparisonRow[]): ComparisonRow {
  return makeRow(
    name,
    geometricMean(rows.map((row) => row.a)),
    geometricMean(rows.map((row) => row.b)),
  );
}

function finiteDiffPct(value: number | null): number | null {
  return Number.isFinite(value) ? value : null;
}

function makeRow(
  name: string,
  av: number | null,
  bv: number | null,
): ComparisonRow {
  const diff = av !== null && bv !== null ? bv - av : null;
  return {
    name,
    a: av,
    b: bv,
    diff,
    diffPct: diff !== null && av ? (diff / av) * 100 : null,
  };
}

function geometricMean(values: Array<number | null>): number | null {
  const valid = values.filter(
    (value): value is number => value !== null && value > 0,
  );
  return valid.length
    ? Math.exp(
        valid.reduce((sum, value) => sum + Math.log(value), 0) / valid.length,
      )
    : null;
}

function metric(entry: ReportPayload[string] | undefined): number | null {
  if (!entry) return null;
  const value = entry.score ?? entry.ipc;
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function sourceLabelParts(source?: ComparisonSource): string[] {
  if (!source) return [];
  if (source.runId === "custom") {
    const label = props.t("comparisonClipboard");
    return source.clipboard?.commit && source.clipboard.date
      ? [label, source.clipboard.commit, source.clipboard.date]
      : [label];
  }
  const run = source.runs.find((item) => item.runId === source.runId);
  return run && source.dataset
    ? [
        formatPathLabel(source.dataset.branch),
        formatSubsetLabel(source.dataset.subset, true),
        formatDate(run.dateMs),
        run.hash.slice(0, 8),
        run.runId,
      ]
        .flatMap((part) => part.split(" · "))
        .filter(Boolean)
    : [source.label];
}

function sourceCoverage(source?: ComparisonSource): string | undefined {
  if (!source) return undefined;
  if (source.runId === "custom") return source.clipboard?.coverage;
  return (
    source.runs.find((item) => item.runId === source.runId)?.coverage ||
    undefined
  );
}

function sourceSpecVersion(source?: ComparisonSource): SpecVersion | undefined {
  if (!source) return undefined;
  if (source.runId === "custom") return source.clipboard?.specVersion;
  return source.runs.find((item) => item.runId === source.runId)?.specVersion;
}

function sameCoverage(a: string, b: string): boolean {
  const aValue = Number.parseFloat(a);
  const bValue = Number.parseFloat(b);
  return Number.isFinite(aValue) && Number.isFinite(bValue)
    ? aValue === bValue
    : a === b;
}

function maxAbsolute(rows: ComparisonRow[], key: "diff" | "diffPct"): number {
  return rows.reduce((max, row) => Math.max(max, Math.abs(row[key] ?? 0)), 0);
}

function conditionalStyle(value: number | null, max: number) {
  if (value === null || value === 0 || max === 0) return undefined;
  const ratio = Math.min(Math.abs(value) / max, 1);
  const target = value < 0 ? MAX_NEGATIVE_COLOR : MAX_POSITIVE_COLOR;
  const color = target.map((channel) =>
    Math.round(255 + (channel - 255) * ratio),
  );
  return { backgroundColor: `rgb(${color.join(", ")})` };
}

const MAX_POSITIVE_COLOR = [99, 190, 123] as const;
const MAX_NEGATIVE_COLOR = [248, 105, 107] as const;

function format(value: number | null, isGeomean = false) {
  return value === null ? "—" : value.toFixed(isGeomean ? 6 : 3);
}

function formatPct(value: number | null) {
  return value === null ? "—" : `${value >= 0 ? "+" : ""}${value.toFixed(3)}%`;
}

function barWidth(value: number): string {
  const { unit, span } = barScale.value;
  return `${(Math.abs(value) / unit / span) * 100}%`;
}

async function exportPng(): Promise<string> {
  const source = exportRoot.value;
  if (!source) throw new Error("comparison panel is not mounted");

  const clone = source.cloneNode(true) as HTMLElement;
  const width = EXPORT_LAYOUT_WIDTH;
  const renderHost = document.createElement("div");
  renderHost.style.position = "fixed";
  renderHost.style.left = "-100000px";
  renderHost.style.top = "0";
  renderHost.style.width = `${width}px`;
  renderHost.style.height = "auto";
  renderHost.style.overflow = "visible";

  clone.style.position = "static";
  clone.style.width = `${width}px`;
  clone.style.height = "auto";
  clone.style.minHeight = "0";
  clone.style.backgroundColor = "#ffffff";
  clone.style.borderRadius = "var(--radius-card)";
  clone.style.overflow = "hidden";

  // html-to-image snapshots inline-block dimensions as pixels.
  // Inline title text can reflow with the fonts used to render the SVG.
  clone
    .querySelectorAll<HTMLElement>(".comparison-title .title-part")
    .forEach((part) => {
      part.style.display = "inline";
    });

  clone.querySelectorAll<HTMLElement>(".comparison-layout").forEach((node) => {
    node.style.height = "auto";
    node.style.minHeight = "0";
    node.style.overflow = "visible";
  });
  clone.querySelectorAll<HTMLElement>(".panel-shell").forEach((node) => {
    node.style.height = "auto";
    node.style.minHeight = "0";
    node.style.flex = "none";
    node.style.overflow = "visible";
  });
  clone.querySelectorAll<HTMLElement>(".comparison-tables").forEach((node) => {
    node.style.height = "auto";
    node.style.flex = "none";
  });
  clone
    .querySelectorAll<HTMLElement>(
      ".table-group, .table-wrap, .comparison-charts",
    )
    .forEach((node) => {
      node.style.height = "auto";
      node.style.minHeight = "0";
      node.style.flex = "none";
      node.style.overflow = "visible";
    });

  renderHost.appendChild(clone);
  document.body.appendChild(renderHost);
  try {
    const height = Math.ceil(clone.getBoundingClientRect().height);
    if (!height) throw new Error("comparison panel has no visible content");
    return await toPng(clone, {
      width,
      height,
      pixelRatio: EXPORT_PIXEL_RATIO,
      cacheBust: true,
    });
  } finally {
    renderHost.remove();
  }
}

defineExpose({ exportPng });
</script>

<style scoped>
.comparison-layout {
  --comparison-cell-padding-block: 6px;
  display: flex;
  min-width: 0;
  min-height: 0;
  flex: 1;
  height: 100%;
}
.comparison-title {
  width: 100%;
  min-width: 0;
}
.comparison-title .title-part {
  display: inline-block;
  inline-size: max-content;
  max-inline-size: 100%;
}
.comparison-title .panel-subtitle {
  margin-left: 0;
}
.comparison-tables,
.comparison-charts {
  min-height: 0;
  margin: 0 18px 18px;
}
.comparison-section {
  font-size: 13px;
  line-height: normal;
}
.comparison-section + .comparison-section {
  margin-top: calc(1lh + 2 * var(--comparison-cell-padding-block) + 1px);
}
.comparison-tables {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
  flex: 1;
  height: 0;
}
.table-group {
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.comparison-charts {
  flex: 1 1 auto;
  overflow: auto;
  container-type: inline-size;
}
.chart-groups {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
  min-width: 43rem;
}
.chart-rows {
  margin: 0;
  padding: 0;
  list-style: none;
}
.chart-row {
  display: grid;
  grid-template-columns: 9rem minmax(0, 1fr) 5.5rem;
  align-items: center;
  gap: 8px;
}
.chart-header {
  position: sticky;
  top: 0;
  z-index: 2;
  background: var(--panel);
}
.chart-axis,
.chart-track {
  position: relative;
  align-self: stretch;
}
.chart-axis {
  container-type: inline-size;
}
.chart-tick {
  position: absolute;
  bottom: 0;
  width: 1px;
  height: 4px;
  background: #788497;
}
.chart-tick span {
  position: absolute;
  bottom: calc(100% + 2px);
  left: 50%;
  transform: translateX(-50%);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
  letter-spacing: normal;
  white-space: nowrap;
}
@container (max-width: 9rem) {
  .chart-tick span {
    font-size: 10px;
    line-height: 1;
  }
  .chart-tick:nth-child(even) span {
    bottom: calc(100% + 12px);
  }
}
.chart-track::after {
  content: "";
  position: absolute;
  inset-block: 0 -1px;
  left: clamp(0px, var(--zero-position), calc(100% - 1px));
  width: 1px;
  background: #788497;
}
.chart-bar {
  position: absolute;
  top: 50%;
  left: var(--zero-position);
  height: 12px;
  transform: translateY(-50%);
  border-radius: 0 3px 3px 0;
  background: #3b9962;
}
.chart-bar-negative {
  right: calc(100% - var(--zero-position));
  left: auto;
  border-radius: 3px 0 0 3px;
  background: #d45b62;
}
.comparison-warnings {
  margin: -4px 0 12px;
  padding: 9px 12px;
  border: 1px solid #f3cf77;
  border-radius: 8px;
  background: #fff8e5;
  color: #7a5510;
  font-size: 13px;
  font-weight: 700;
}
.comparison-warnings > div + div {
  margin-top: 4px;
}
.table-wrap {
  overflow: auto;
  flex: 1;
  min-height: 0;
  container: comparison-table / inline-size;
}
table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
}
table,
.chart-row {
  font-weight: 600;
}
th,
td,
.chart-row > :first-child,
.chart-value {
  padding: var(--comparison-cell-padding-block) 10px;
  white-space: nowrap;
}
th,
td,
.chart-row {
  line-height: 1lh;
  border-bottom: 1px solid #edf0f5;
}
th,
td,
.chart-value {
  text-align: right;
}
th:first-child,
td:first-child {
  text-align: left;
}
th,
.chart-header {
  color: var(--muted);
  font-size: 12px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
th {
  position: sticky;
  top: 0;
  background: #fff;
  z-index: 1;
}
.benchmark-category {
  text-transform: none;
}
td:first-child,
.chart-benchmark {
  font-weight: 700;
}
.geomean-row td,
.chart-geomean > span {
  font-weight: 800;
}
.empty {
  flex: 1;
  display: grid;
  place-items: center;
  color: var(--muted);
  font-weight: 700;
  min-height: 280px;
}
.comparison-stacked .comparison-tables,
.comparison-stacked .chart-groups {
  grid-template-columns: minmax(0, 1fr);
}
.comparison-stacked .chart-groups {
  min-width: 0;
}
@container comparison-table (max-width: 32rem) {
  th,
  td {
    padding-inline: 6px;
  }
  th,
  td:first-child {
    white-space: normal;
    overflow-wrap: anywhere;
  }
}
@container comparison-table (max-width: 23rem) {
  th,
  td {
    padding-inline: 4px;
    white-space: normal;
    overflow-wrap: anywhere;
  }
}
@container (max-width: 21rem) {
  .comparison-stacked .chart-row {
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 0 8px;
  }
  .comparison-stacked .chart-row > :first-child {
    white-space: normal;
    overflow-wrap: anywhere;
  }
  .comparison-stacked .chart-axis,
  .comparison-stacked .chart-track {
    grid-row: 2;
    grid-column: 1 / -1;
    min-height: 18px;
    margin-inline: 24px;
  }
  .comparison-stacked .chart-axis {
    min-height: 27px;
  }
  .comparison-stacked .chart-value {
    grid-row: 1;
    grid-column: 2;
  }
}
</style>
