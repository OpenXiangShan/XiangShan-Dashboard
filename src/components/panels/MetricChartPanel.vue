<template>
  <div ref="exportRoot" class="panel-surface panel-shell chart-panel">
    <div class="panel-header">
      <h2 class="panel-title">
        {{ t(tab.titleKey) }}
        <span v-if="summary" class="panel-subtitle">{{ summary }}</span>
      </h2>
    </div>
    <div v-if="latestTraceSnapshot" class="trace-summary-strip">
      <div class="trace-kpis">
        <span class="trace-kpi-chip trace-kpi-commit">
          {{ t("traceLatestSummary") }} {{ latestTraceSnapshot.shortHash }}
        </span>
        <span
          v-for="kpi in latestTraceSnapshot.kpis"
          :key="kpi.label"
          class="trace-kpi-chip"
        >
          <strong>{{ kpi.label }}</strong> {{ kpi.value }}
        </span>
      </div>
      <div v-if="latestTraceSnapshot.topdown.length" class="topdown-row">
        <span class="topdown-label">{{ t("traceTopdownTitle") }}</span>
        <div
          class="topdown-bar"
          role="img"
          :aria-label="t('traceTopdownTitle')"
        >
          <div
            v-for="seg in latestTraceSnapshot.topdown"
            :key="seg.key"
            class="topdown-seg"
            :style="{ width: `${seg.widthPct}%`, backgroundColor: seg.color }"
            :title="`${t(seg.labelKey)}: ${seg.pctText}`"
          ></div>
        </div>
        <div class="topdown-legend">
          <span
            v-for="seg in latestTraceSnapshot.topdown"
            :key="seg.key"
            class="topdown-legend-item"
          >
            <span
              class="topdown-dot"
              :style="{ backgroundColor: seg.color }"
            ></span>
            {{ t(seg.labelKey) }} {{ seg.pctText }}
          </span>
        </div>
      </div>
    </div>
    <div class="chart-wrap" v-if="hasData">
      <canvas ref="canvasRef"></canvas>
      <div v-if="loading" class="loading-overlay">
        {{ noDataText }}
      </div>
    </div>
    <div class="empty" v-else>
      {{ noDataText }}
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  computed,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  watch,
} from "vue";
import type { Chart } from "chart.js";
import { toPng } from "html-to-image";
import type { ChartConfig } from "../../config/tabs";
import type { SpecVersion } from "../../config/spec";
import type { MetricKey, NormalizedRun, ReportPayload } from "../../types/data";
import { renderMetricChart } from "../../composables/useMetricChart";
import {
  EXPORT_LAYOUT_HEIGHT,
  EXPORT_LAYOUT_WIDTH,
  EXPORT_PIXEL_RATIO,
} from "../../constants/export";

const props = defineProps<{
  tab: ChartConfig;
  metricKey: MetricKey;
  runs: NormalizedRun[];
  selectedBenchmarks: string[];
  runDataByHash: Record<string, ReportPayload>;
  loading: boolean;
  noDataText: string;
  geomeanMissing: Record<number, Record<string, string[]>>;
  specVersion: SpecVersion;
  selectedBranch: string;
  summary: string;
  t: (key: string) => string;
}>();

const canvasRef = ref<HTMLCanvasElement | null>(null);
const exportRoot = ref<HTMLElement | null>(null);
let chart: Chart | null = null;
let renderGeneration = 0;

const hasData = computed(() => {
  if (!props.runs.length || !props.selectedBenchmarks.length) return false;
  if (!props.tab.supportsMetricSelector) return true;
  return props.runs.some((run) => {
    const payload = props.runDataByHash[run.hash];
    if (!payload) return false;
    return props.selectedBenchmarks.some((name) => {
      const value = payload[name]?.[props.metricKey];
      return typeof value === "number" && Number.isFinite(value);
    });
  });
});

const latestTraceSnapshot = computed(() => {
  if (!props.tab.supportsMetricSelector || !props.runs.length) return null;
  const latestRun = props.runs[props.runs.length - 1];
  const overall = props.runDataByHash[latestRun.hash]?.OVERALL;
  if (!overall) return null;

  const kpis: Array<{ label: string; value: string }> = [];
  if (typeof overall.ipc === "number") {
    kpis.push({ label: "IPC", value: overall.ipc.toFixed(4) });
  }
  if (
    typeof overall.ci_ipc === "number" &&
    (typeof overall.ipc !== "number" ||
      Math.abs(overall.ci_ipc - overall.ipc) > 1e-5)
  ) {
    kpis.push({ label: "CI IPC", value: overall.ci_ipc.toFixed(4) });
  }
  if (typeof overall.branch_mpki === "number") {
    kpis.push({
      label: "Branch MPKI",
      value: overall.branch_mpki.toFixed(3),
    });
  } else if (typeof overall.commit_branch_mpki === "number") {
    kpis.push({
      label: "Commit Branch MPKI",
      value: overall.commit_branch_mpki.toFixed(3),
    });
  }
  if (typeof overall.l1i_mpki === "number") {
    kpis.push({ label: "L1I MPKI", value: overall.l1i_mpki.toFixed(3) });
  }
  if (typeof overall.l2_inst_mpki === "number") {
    kpis.push({
      label: "L2I MPKI",
      value: overall.l2_inst_mpki.toFixed(3),
    });
  }

  const rawTopdown: Array<{
    key: string;
    labelKey: string;
    value: number;
    color: string;
  }> = [];
  if (typeof overall.td_retiring === "number") {
    rawTopdown.push({
      key: "retiring",
      labelKey: "tdRetiring",
      value: Math.max(0, overall.td_retiring),
      color: "#2f9e66",
    });
  }
  if (typeof overall.td_frontend === "number") {
    rawTopdown.push({
      key: "frontend",
      labelKey: "tdFrontend",
      value: Math.max(0, overall.td_frontend),
      color: "#3a7ff6",
    });
  }
  if (typeof overall.td_bad_spec === "number") {
    rawTopdown.push({
      key: "bad_spec",
      labelKey: "tdBadSpec",
      value: Math.max(0, overall.td_bad_spec),
      color: "#e6a23c",
    });
  }
  if (
    typeof overall.td_core_bound === "number" &&
    typeof overall.td_mem_bound === "number"
  ) {
    rawTopdown.push({
      key: "core",
      labelKey: "tdCoreBound",
      value: Math.max(0, overall.td_core_bound),
      color: "#d45b62",
    });
    rawTopdown.push({
      key: "mem",
      labelKey: "tdMemBound",
      value: Math.max(0, overall.td_mem_bound),
      color: "#8b5cf6",
    });
  } else if (typeof overall.td_backend === "number") {
    rawTopdown.push({
      key: "backend",
      labelKey: "tdBackend",
      value: Math.max(0, overall.td_backend),
      color: "#d45b62",
    });
  }

  const total = rawTopdown.reduce((acc, item) => acc + item.value, 0);
  const scaleDenom = total > 1 ? total : 1;
  const topdown =
    total > 0
      ? rawTopdown.map((item) => ({
          ...item,
          widthPct: (item.value / scaleDenom) * 100,
          pctText: `${(item.value * 100).toFixed(1)}%`,
        }))
      : [];

  return {
    shortHash: latestRun.hash.slice(0, 8),
    kpis,
    topdown,
  };
});

async function redraw() {
  const currentGeneration = ++renderGeneration;

  if (!hasData.value) {
    if (chart) {
      chart.destroy();
      chart = null;
    }
    return;
  }

  await nextTick();
  if (currentGeneration !== renderGeneration) return;
  if (!hasData.value || !canvasRef.value) return;

  chart = renderMetricChart({
    canvas: canvasRef.value,
    chart,
    tab: props.tab,
    metricKey: props.metricKey,
    runs: props.runs,
    selectedBenchmarks: props.selectedBenchmarks,
    selectedBranch: props.selectedBranch,
    runDataByHash: props.runDataByHash,
    geomeanMissing: props.geomeanMissing,
    specVersion: props.specVersion,
    t: props.t,
  });
}

onMounted(redraw);
watch(
  () => [
    props.tab.id,
    props.metricKey,
    props.runs,
    props.selectedBenchmarks,
    props.runDataByHash,
    props.geomeanMissing,
    props.specVersion,
  ],
  redraw,
  { deep: true },
);

onBeforeUnmount(() => {
  renderGeneration += 1;
  if (chart) chart.destroy();
  chart = null;
});

async function exportPng(): Promise<string> {
  const source = exportRoot.value;
  if (!source || !hasData.value) {
    throw new Error(props.t("exportNoData"));
  }

  const clone = source.cloneNode(true) as HTMLElement;
  const renderHost = document.createElement("div");
  renderHost.style.position = "fixed";
  renderHost.style.left = "-100000px";
  renderHost.style.top = "0";
  renderHost.style.width = `${EXPORT_LAYOUT_WIDTH}px`;
  renderHost.style.height = `${EXPORT_LAYOUT_HEIGHT}px`;
  renderHost.style.overflow = "visible";

  clone.style.position = "static";
  clone.style.width = `${EXPORT_LAYOUT_WIDTH}px`;
  clone.style.height = `${EXPORT_LAYOUT_HEIGHT}px`;
  clone.style.minHeight = "0";
  clone.style.backgroundColor = "#ffffff";
  clone.style.borderRadius = "var(--radius-card)";
  clone.style.overflow = "hidden";

  const sourceCanvas = source.querySelector("canvas");
  const cloneCanvas = clone.querySelector("canvas");
  if (sourceCanvas && cloneCanvas) {
    const image = document.createElement("img");
    image.src = sourceCanvas.toDataURL("image/png");
    image.alt = "";
    image.style.display = "block";
    image.style.width = "100%";
    image.style.height = "100%";
    cloneCanvas.replaceWith(image);
  }

  renderHost.appendChild(clone);
  document.body.appendChild(renderHost);
  try {
    return await toPng(clone, {
      width: EXPORT_LAYOUT_WIDTH,
      height: EXPORT_LAYOUT_HEIGHT,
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
.chart-panel {
  min-height: 380px;
  height: 100%;
}

.trace-summary-strip {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin: 0 18px 10px;
  padding: 10px 12px;
  background: #f7faff;
  border: 1px solid #e1e8f5;
  border-radius: 10px;
  font-size: 12px;
}

.trace-kpis {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.trace-kpi-chip {
  padding: 3px 8px;
  border-radius: 6px;
  background: #ffffff;
  border: 1px solid #e3e9f4;
  color: #273043;
  font-variant-numeric: tabular-nums;
}

.trace-kpi-commit {
  background: #e6efff;
  border-color: #cfe0ff;
  color: #2563eb;
  font-weight: 700;
}

.topdown-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.topdown-label {
  font-weight: 700;
  color: #4b5565;
}

.topdown-bar {
  display: flex;
  flex: 1 1 200px;
  min-width: 140px;
  max-width: 360px;
  height: 10px;
  border-radius: 999px;
  overflow: hidden;
  background: #e5eaf3;
}

.topdown-seg {
  height: 100%;
}

.topdown-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  color: #374151;
  font-variant-numeric: tabular-nums;
}

.topdown-legend-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.topdown-dot {
  width: 8px;
  height: 8px;
  border-radius: 999px;
  display: inline-block;
}

.chart-wrap {
  position: relative;
  height: auto;
  width: 100%;
  flex: 1;
  min-height: 0;
}

.loading-overlay {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #5b6070;
  font-weight: 600;
  text-align: center;
  word-break: break-all;
  padding: 0 16px;
  background: rgb(255 255 255 / 82%);
}

.empty {
  width: 100%;
  flex: 1;
  min-height: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #5b6070;
  font-weight: 600;
  text-align: center;
  word-break: break-all;
  padding: 0 16px;
}
</style>
