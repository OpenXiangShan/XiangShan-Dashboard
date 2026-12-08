import {
  Chart,
  LineController,
  LineElement,
  PointElement,
  LinearScale,
  CategoryScale,
  Title,
  Tooltip,
  Legend,
  type ChartDataset,
  type ChartEvent,
} from "chart.js";
import type { ChartConfig } from "../config/tabs";
import {
  getSpecGeomeanName,
  type SpecCategory,
  type SpecVersion,
} from "../config/spec";
import {
  formatMetricAxisLabel,
  formatScaledMetricValue,
  getTraceMetricDef,
} from "../config/traceMetrics";
import type { MetricKey, NormalizedRun, ReportPayload } from "../types/data";
import { formatDate } from "../services/dataService";
import { isSpecBenchmark } from "./useBenchmarkSelection";

Chart.register(
  LineController,
  LineElement,
  PointElement,
  LinearScale,
  CategoryScale,
  Title,
  Tooltip,
  Legend,
);

function colorForIndex(i: number): string {
  const hue = (i * 47) % 360;
  return `hsl(${hue}, 72%, 52%)`;
}

function withAlpha(color: string, alpha: number): string {
  const hslMatch = color.match(/^hsl\(([^)]+)\)$/);
  if (hslMatch) {
    return `hsla(${hslMatch[1]}, ${alpha})`;
  }
  const hslaMatch = color.match(/^hsla\(([^,]+),([^,]+),([^,]+),[^)]+\)$/);
  if (hslaMatch) {
    return `hsla(${hslaMatch[1]},${hslaMatch[2]},${hslaMatch[3]},${alpha})`;
  }
  return color;
}

type HighlightDataset = ChartDataset<"line"> & {
  _baseColor?: string;
  _baseBorderWidth?: number;
  _basePointRadius?: number;
  _basePointHoverRadius?: number;
};

function applyLegendHighlight(chart: Chart, highlightedIndex: number | null) {
  const datasets = chart.data.datasets as HighlightDataset[];
  datasets.forEach((dataset, idx) => {
    const baseColor = dataset._baseColor ?? String(dataset.borderColor);
    const baseBorderWidth = dataset._baseBorderWidth ?? 2;
    const basePointRadius = dataset._basePointRadius ?? 3;
    const basePointHoverRadius = dataset._basePointHoverRadius ?? 5;

    if (highlightedIndex === null) {
      dataset.borderColor = baseColor;
      dataset.backgroundColor = baseColor;
      dataset.borderWidth = baseBorderWidth;
      dataset.pointRadius = basePointRadius;
      dataset.pointHoverRadius = basePointHoverRadius;
      dataset.hidden = false;
      return;
    }

    const isActive = idx === highlightedIndex;
    const alpha = isActive ? 1 : 0.18;
    dataset.borderColor = withAlpha(baseColor, alpha);
    dataset.backgroundColor = withAlpha(baseColor, alpha);
    dataset.borderWidth = isActive
      ? baseBorderWidth + 1
      : Math.max(1, baseBorderWidth - 1);
    dataset.pointRadius = isActive
      ? basePointRadius + 1
      : Math.max(1, basePointRadius - 1);
    dataset.pointHoverRadius = isActive
      ? basePointHoverRadius + 1
      : Math.max(2, basePointHoverRadius - 2);
    dataset.hidden = false;
  });
  chart.update();
}

function pointStyleFor(
  name: string,
  specVersion: SpecVersion,
): "circle" | "triangle" | "star" | "rect" {
  name = name.replace(/^\d+\./, ""); // remove numeric prefix
  if (name.startsWith("GEOMEAN") || name === "OVERALL") return "star";
  if (name.startsWith("CATEGORY(")) return "rect";
  if (isSpecBenchmark(name, specVersion, "int")) return "rect";
  if (isSpecBenchmark(name, specVersion, "fp")) return "triangle";
  return "circle";
}

function computeGeomean(
  payload: ReportPayload,
  metricKey: MetricKey,
  specVersion?: SpecVersion,
  category?: SpecCategory,
): number | null {
  const filtered = Object.entries(payload).filter(([name]) =>
    specVersion && category
      ? isSpecBenchmark(name, specVersion, category)
      : !name.startsWith("legacy"),
  );
  if (!filtered.length) return null;

  const values = filtered
    .map(([, entry]) => entry?.[metricKey] ?? null)
    .filter((v): v is number => typeof v === "number" && v > 0);

  if (!values.length) return null;
  const logSum = values.reduce((acc, v) => acc + Math.log(v), 0);
  return Math.exp(logSum / values.length);
}

function resolveValue(
  payload: ReportPayload | undefined,
  benchmark: string,
  metricKey: MetricKey,
  specVersion: SpecVersion,
  scale: number,
): number | null {
  if (!payload) return null;
  if (benchmark === "GEOMEAN") {
    const val = computeGeomean(payload, metricKey);
    return val === null ? null : val * scale;
  }
  if (benchmark === getSpecGeomeanName(specVersion, "int")) {
    const val = computeGeomean(payload, metricKey, specVersion, "int");
    return val === null ? null : val * scale;
  }
  if (benchmark === getSpecGeomeanName(specVersion, "fp")) {
    const val = computeGeomean(payload, metricKey, specVersion, "fp");
    return val === null ? null : val * scale;
  }
  const value = payload[benchmark]?.[metricKey];
  return typeof value === "number" && Number.isFinite(value)
    ? value * scale
    : null;
}

export function renderMetricChart(args: {
  canvas: HTMLCanvasElement;
  chart: Chart | null;
  tab: ChartConfig;
  metricKey: MetricKey;
  runs: NormalizedRun[];
  selectedBenchmarks: string[];
  selectedBranch: string;
  runDataByHash: Record<string, ReportPayload>;
  geomeanMissing: Record<number, Record<string, string[]>>;
  specVersion: SpecVersion;
  t: (key: string) => string;
}): Chart | null {
  const {
    canvas,
    chart,
    tab,
    metricKey,
    runs,
    selectedBenchmarks,
    selectedBranch,
    runDataByHash,
    geomeanMissing,
    specVersion,
    t,
  } = args;

  if (chart) {
    chart.destroy();
  }
  canvas.style.cursor = "";

  if (!runs.length || !selectedBenchmarks.length) {
    return null;
  }

  const labels = runs.map((run) =>
    tab.axisMode === "date" ? formatDate(run.dateMs) : run.runId,
  );
  const isSinglePoint = labels.length === 1;
  const traceMetric = tab.supportsMetricSelector
    ? getTraceMetricDef(metricKey)
    : undefined;
  const scale = traceMetric?.scale ?? 1;
  const metricLabel = tab.supportsMetricSelector
    ? formatMetricAxisLabel(metricKey)
    : metricKey === "ipc"
      ? "IPC"
      : "Score";

  const datasets: ChartDataset<"line">[] = selectedBenchmarks.map(
    (name, idx) => {
      const color = colorForIndex(idx);
      const isPrimary = name.startsWith("GEOMEAN") || name === "OVERALL";
      const isCategory = name.startsWith("CATEGORY(");
      const borderWidth = isPrimary ? 4 : isCategory ? 2.5 : 2;
      const pointRadius = isPrimary ? 6 : isCategory ? 4 : 3;
      const pointHoverRadius = isPrimary ? 9 : isCategory ? 6 : 5;
      return {
        label: name,
        data: runs.map((run) =>
          resolveValue(
            runDataByHash[run.hash],
            name,
            metricKey,
            specVersion,
            scale,
          ),
        ),
        borderColor: color,
        backgroundColor: color,
        tension: 0,
        spanGaps: !tab.supportsMetricSelector,
        pointRadius,
        pointHoverRadius,
        borderWidth,
        pointStyle: pointStyleFor(name, specVersion),
        _baseColor: color,
        _baseBorderWidth: borderWidth,
        _basePointRadius: pointRadius,
        _basePointHoverRadius: pointHoverRadius,
      };
    },
  );

  function urlAtEvent(event: ChartEvent, chart: Chart): string | undefined {
    if (!event.native) return;
    const [point] = chart.getElementsAtEventForMode(
      event.native,
      "nearest",
      { intersect: true },
      false,
    );
    if (!point) return;
    const hash = runs[point.index].hash;
    switch (tab.id) {
      case "ipc-commit":
        return `https://github.com/OpenXiangShan/XiangShan/commit/${encodeURIComponent(hash)}`;
      case "score-nightly":
      case "score-weekly": {
        const prevHash = runs[point.index - 1]?.hash;
        const repo = selectedBranch.startsWith("gem5") ? "gem5" : "XiangShan";
        if (!prevHash) return;
        return `https://github.com/OpenXiangShan/${repo}/compare/${encodeURIComponent(prevHash)}...${encodeURIComponent(hash)}`;
      }
      case "trace-perf": {
        const prevHash = runs[point.index - 1]?.hash;
        if (!prevHash) {
          return `https://github.com/OpenXiangShan/GEM5/commit/${encodeURIComponent(hash)}`;
        }
        return `https://github.com/OpenXiangShan/GEM5/compare/${encodeURIComponent(prevHash)}...${encodeURIComponent(hash)}`;
      }
    }
  }

  return new Chart(canvas, {
    type: "line",
    data: { labels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 0 },
      interaction: { mode: "nearest", intersect: false },
      onClick: (event, _elements, chart) => {
        const url = urlAtEvent(event, chart);
        if (url) window.open(url, "_blank", "noopener,noreferrer");
      },
      onHover: (event, _elements, chart) => {
        chart.canvas.style.cursor = urlAtEvent(event, chart) ? "pointer" : "";
      },
      scales: {
        x: {
          offset: isSinglePoint,
          title: {
            display: true,
            text: tab.axisMode === "date" ? t("dateAxis") : t("runIdAxis"),
          },
          ticks: { maxRotation: 25, minRotation: 25 },
        },
        y: {
          title: { display: true, text: metricLabel },
          beginAtZero: false,
        },
      },
      plugins: {
        legend: {
          labels: { boxWidth: 12, color: "#1c1f2a" },
          onClick: (_event, legendItem, legend) => {
            const targetIndex = legendItem.datasetIndex;
            if (typeof targetIndex !== "number") return;
            const c = legend.chart as Chart & {
              _highlightedDatasetIndex?: number | null;
            };
            const current = c._highlightedDatasetIndex ?? null;
            c._highlightedDatasetIndex =
              current === targetIndex ? null : targetIndex;
            applyLegendHighlight(c, c._highlightedDatasetIndex);
          },
        },
        tooltip: {
          callbacks: {
            title: (items) => runs[items[0].dataIndex]?.title || "",
            label: (item) => {
              const rawY = item.parsed.y;
              const formatted =
                tab.supportsMetricSelector && typeof rawY === "number"
                  ? formatScaledMetricValue(metricKey, rawY)
                  : item.formattedValue;
              return `${item.dataset.label}: ${metricLabel} ${formatted}`;
            },
            afterLabel: (item) => {
              const run = runs[item.dataIndex];
              if (!run) return [];
              const lines = [
                `${t("commit")}: ${run.hash}`,
                `${t("runId")}: ${run.runId}`,
                `${t("date")}: ${formatDate(run.dateMs)}`,
              ];

              if (run.coverage) {
                lines.push(`${t("coverage")}: ${run.coverage}`);
              }

              if (run.note) {
                lines.push(`${t("note")}: ${run.note}`);
              }

              const geomeanName = item.dataset?.label;
              const missing =
                geomeanMissing?.[item.dataIndex]?.[geomeanName ?? ""];
              if (Array.isArray(missing) && missing.length) {
                lines.push(
                  t("geomeanMissingWarning").replace("{0}", missing.join(", ")),
                );
              }
              return lines;
            },
          },
        },
      },
    },
  });
}
