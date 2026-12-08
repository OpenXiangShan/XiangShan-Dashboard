import { reactive } from "vue";
import { version as appVersion } from "../../package.json";
import { isTraceMetricKey, type TraceMetricKey } from "../config/traceMetrics";

export type QuickRangePreset =
  "lastWeek" | "lastMonth" | "last3Months" | "lastTenRuns" | "allRuns";
export type QuickBenchmarkPreset = "default" | "all" | "geomean" | "int" | "fp";

export interface DashboardSettings {
  selectedBranch: string;
  startDateStr: string;
  endDateStr: string;
  quickRangePreset: QuickRangePreset | null;
  quickBenchmarkPreset: QuickBenchmarkPreset | null;
  selectedBenchmarks: string[];
  selectedTabId: string;
  selectedSubset: string;
  selectedMetric: TraceMetricKey;
}

const settingsKey = "xs-dashboard-settings";
const settingsVersionKey = `${settingsKey}-version`;

function createDefaultSettings(): DashboardSettings {
  return {
    selectedBranch: "",
    startDateStr: "",
    endDateStr: "",
    quickRangePreset: null,
    quickBenchmarkPreset: null,
    selectedBenchmarks: [],
    selectedTabId: "score-weekly",
    selectedSubset: "",
    selectedMetric: "ipc",
  };
}

export function useDashboardSettings() {
  const state = reactive<DashboardSettings>(createDefaultSettings());

  function clear() {
    localStorage.clear();
    Object.assign(state, createDefaultSettings());
  }

  function load() {
    try {
      if (localStorage.getItem(settingsVersionKey) !== appVersion) {
        clear();
        return;
      }
      const saved = localStorage.getItem(settingsKey);
      if (!saved) return;
      const parsed = JSON.parse(saved) as Partial<DashboardSettings>;
      Object.assign(state, parsed);
      if (!parsed.selectedMetric || !isTraceMetricKey(parsed.selectedMetric)) {
        state.selectedMetric = "ipc";
      }
    } catch (err) {
      console.warn("Failed to load settings", err);
      clear();
    }
  }

  function save() {
    localStorage.setItem(settingsKey, JSON.stringify(state));
    localStorage.setItem(settingsVersionKey, appVersion);
  }

  return {
    state,
    load,
    save,
  };
}
