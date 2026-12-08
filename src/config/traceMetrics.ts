export type TraceMetricGroup = "performance" | "branch" | "cache" | "topdown";

export interface TraceMetricDef {
  key: TraceMetricKey;
  label: string;
  group: TraceMetricGroup;
  unit: string;
  scale: number;
  decimals: number;
}

export const TRACE_METRIC_KEYS = [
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
] as const;

export type TraceMetricKey = (typeof TRACE_METRIC_KEYS)[number];

const TRACE_METRIC_KEY_SET = new Set<string>(TRACE_METRIC_KEYS);

export function isTraceMetricKey(key: string): key is TraceMetricKey {
  return TRACE_METRIC_KEY_SET.has(key);
}

export const TRACE_METRICS: readonly TraceMetricDef[] = [
  {
    key: "ipc",
    label: "IPC",
    group: "performance",
    unit: "",
    scale: 1,
    decimals: 4,
  },
  {
    key: "ci_ipc",
    label: "CI Score IPC",
    group: "performance",
    unit: "",
    scale: 1,
    decimals: 4,
  },
  {
    key: "cpi",
    label: "CPI",
    group: "performance",
    unit: "",
    scale: 1,
    decimals: 4,
  },
  {
    key: "host_kips",
    label: "Host KIPS",
    group: "performance",
    unit: "KIPS",
    scale: 1,
    decimals: 1,
  },
  {
    key: "branch_mpki",
    label: "Branch MPKI",
    group: "branch",
    unit: "MPKI",
    scale: 1,
    decimals: 3,
  },
  {
    key: "commit_branch_mpki",
    label: "Commit Branch MPKI",
    group: "branch",
    unit: "MPKI",
    scale: 1,
    decimals: 3,
  },
  {
    key: "cond_mpki",
    label: "Cond Branch MPKI",
    group: "branch",
    unit: "MPKI",
    scale: 1,
    decimals: 3,
  },
  {
    key: "indirect_jump_mpki",
    label: "Indirect Jump MPKI",
    group: "branch",
    unit: "MPKI",
    scale: 1,
    decimals: 3,
  },
  {
    key: "indirect_call_mpki",
    label: "Indirect Call MPKI",
    group: "branch",
    unit: "MPKI",
    scale: 1,
    decimals: 3,
  },
  {
    key: "return_mpki",
    label: "Return MPKI",
    group: "branch",
    unit: "MPKI",
    scale: 1,
    decimals: 3,
  },
  {
    key: "mbtb_taken_miss_mpki",
    label: "mBTB Taken Miss MPKI",
    group: "branch",
    unit: "MPKI",
    scale: 1,
    decimals: 3,
  },
  {
    key: "l1i_mpki",
    label: "L1I MPKI",
    group: "cache",
    unit: "MPKI",
    scale: 1,
    decimals: 3,
  },
  {
    key: "l1d_mpki",
    label: "L1D MPKI",
    group: "cache",
    unit: "MPKI",
    scale: 1,
    decimals: 3,
  },
  {
    key: "l2_inst_mpki",
    label: "L2 Inst MPKI",
    group: "cache",
    unit: "MPKI",
    scale: 1,
    decimals: 3,
  },
  {
    key: "l2_data_mpki",
    label: "L2 Data MPKI",
    group: "cache",
    unit: "MPKI",
    scale: 1,
    decimals: 3,
  },
  {
    key: "l2_total_mpki",
    label: "L2 Total MPKI",
    group: "cache",
    unit: "MPKI",
    scale: 1,
    decimals: 3,
  },
  {
    key: "l3_mpki",
    label: "L3 MPKI",
    group: "cache",
    unit: "MPKI",
    scale: 1,
    decimals: 3,
  },
  {
    key: "icache_stall_ratio",
    label: "I-Cache Stall",
    group: "cache",
    unit: "%",
    scale: 100,
    decimals: 2,
  },
  {
    key: "ftq_not_valid_ratio",
    label: "FTQ Not Valid",
    group: "cache",
    unit: "%",
    scale: 100,
    decimals: 2,
  },
  {
    key: "td_retiring",
    label: "Topdown: Retiring",
    group: "topdown",
    unit: "%",
    scale: 100,
    decimals: 2,
  },
  {
    key: "td_frontend",
    label: "Topdown: Frontend",
    group: "topdown",
    unit: "%",
    scale: 100,
    decimals: 2,
  },
  {
    key: "td_frontend_latency",
    label: "Topdown: Frontend Latency",
    group: "topdown",
    unit: "%",
    scale: 100,
    decimals: 2,
  },
  {
    key: "td_bad_spec",
    label: "Topdown: Bad Speculation",
    group: "topdown",
    unit: "%",
    scale: 100,
    decimals: 2,
  },
  {
    key: "td_backend",
    label: "Topdown: Backend",
    group: "topdown",
    unit: "%",
    scale: 100,
    decimals: 2,
  },
  {
    key: "td_core_bound",
    label: "Topdown: Core Bound",
    group: "topdown",
    unit: "%",
    scale: 100,
    decimals: 2,
  },
  {
    key: "td_mem_bound",
    label: "Topdown: Memory Bound",
    group: "topdown",
    unit: "%",
    scale: 100,
    decimals: 2,
  },
];

export const TRACE_METRIC_GROUPS: readonly {
  id: TraceMetricGroup;
  titleKey: string;
}[] = [
  { id: "performance", titleKey: "traceGroupPerformance" },
  { id: "branch", titleKey: "traceGroupBranch" },
  { id: "cache", titleKey: "traceGroupCache" },
  { id: "topdown", titleKey: "traceGroupTopdown" },
];

const TRACE_METRIC_MAP = new Map<TraceMetricKey, TraceMetricDef>(
  TRACE_METRICS.map((item) => [item.key, item]),
);

export function getTraceMetricDef(key: string): TraceMetricDef | undefined {
  return isTraceMetricKey(key) ? TRACE_METRIC_MAP.get(key) : undefined;
}

export function formatMetricAxisLabel(key: string): string {
  if (key === "score") return "Score";
  const def = getTraceMetricDef(key);
  if (!def) return key.toUpperCase();
  if (!def.unit) return def.label;
  return def.label.endsWith(def.unit)
    ? def.label
    : `${def.label} (${def.unit})`;
}

export function formatScaledMetricValue(
  key: string,
  scaledValue: number,
): string {
  const def = getTraceMetricDef(key);
  if (!def) return scaledValue.toFixed(3);
  const text = scaledValue.toFixed(def.decimals);
  if (!def.unit) return text;
  return def.unit === "%" ? `${text}%` : `${text} ${def.unit}`;
}
