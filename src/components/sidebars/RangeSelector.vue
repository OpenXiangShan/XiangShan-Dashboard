<template>
  <div class="panel-card">
    <div class="section-title">{{ t("filtersTitle") }}</div>
    <div class="row">
      <label>{{ t("branch") }}</label>
      <select
        class="control-input"
        :value="selectedBranch"
        @change="
          $emit('branchChange', ($event.target as HTMLSelectElement).value)
        "
      >
        <option v-for="branch in branches" :key="branch" :value="branch">
          {{ formatPathLabel(branch) }}
        </option>
      </select>
    </div>
    <div v-if="subsets.length" class="row">
      <label>{{ t("subset") }}</label>
      <select
        class="control-input"
        :value="selectedSubset"
        @change="
          $emit('subsetChange', ($event.target as HTMLSelectElement).value)
        "
      >
        <option v-for="subset in subsets" :key="subset" :value="subset">
          {{ formatSubsetLabel(subset, false) }}
        </option>
      </select>
    </div>
    <div v-if="tab.supportsMetricSelector && metricGroups.length" class="row">
      <label>{{ t("metric") }}</label>
      <select
        class="control-input"
        :value="selectedMetric"
        @change="
          $emit('metricChange', ($event.target as HTMLSelectElement).value)
        "
      >
        <optgroup
          v-for="group in metricGroups"
          :key="group.id"
          :label="t(group.titleKey)"
        >
          <option
            v-for="metric in group.metrics"
            :key="metric.key"
            :value="metric.key"
          >
            {{ metric.label }}
          </option>
        </optgroup>
      </select>
    </div>
    <div class="row">
      <label>{{ t("startDate") }}</label>
      <input
        class="control-input"
        :class="{
          'input-inactive':
            activeQuickPreset === 'lastTenRuns' ||
            activeQuickPreset === 'allRuns',
        }"
        type="date"
        :value="startDateStr"
        @change="
          $emit('startDateChange', ($event.target as HTMLInputElement).value)
        "
      />
    </div>
    <div class="row">
      <label>{{ t("endDate") }}</label>
      <input
        class="control-input"
        :class="{
          'input-inactive':
            activeQuickPreset === 'lastTenRuns' ||
            activeQuickPreset === 'allRuns',
        }"
        type="date"
        :value="endDateStr"
        @change="
          $emit('endDateChange', ($event.target as HTMLInputElement).value)
        "
      />
    </div>
    <div class="btn-row">
      <button
        class="sidebar-btn"
        v-if="tab.id !== 'score-weekly'"
        :class="{ active: activeQuickPreset === 'lastWeek' }"
        type="button"
        @click="$emit('setQuickPreset', 'lastWeek')"
      >
        {{ t("lastWeek") }}
      </button>
      <button
        class="sidebar-btn"
        :class="{ active: activeQuickPreset === 'lastMonth' }"
        type="button"
        @click="$emit('setQuickPreset', 'lastMonth')"
      >
        {{ t("lastMonth") }}
      </button>
      <button
        class="sidebar-btn"
        v-if="tab.id === 'score-weekly' || tab.id === 'trace-perf'"
        :class="{ active: activeQuickPreset === 'last3Months' }"
        type="button"
        @click="$emit('setQuickPreset', 'last3Months')"
      >
        {{ t("last3Months") }}
      </button>
      <button
        class="sidebar-btn"
        :class="{ active: activeQuickPreset === 'lastTenRuns' }"
        type="button"
        @click="$emit('setQuickPreset', 'lastTenRuns')"
      >
        {{ t("lastTenRuns") }}
      </button>
      <button
        class="sidebar-btn"
        :class="{ active: activeQuickPreset === 'allRuns' }"
        type="button"
        @click="$emit('setQuickPreset', 'allRuns')"
      >
        {{ t("allRuns") }}
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { formatPathLabel, formatSubsetLabel } from "../../services/dataService";
import type { QuickRangePreset } from "../../composables/useDashboardSettings";
import type { ChartConfig } from "../../config/tabs";
import {
  TRACE_METRIC_GROUPS,
  TRACE_METRICS,
  type TraceMetricKey,
} from "../../config/traceMetrics";

const props = defineProps<{
  t: (key: string) => string;
  tab: ChartConfig;
  subsets: readonly string[];
  branches: string[];
  selectedBranch: string;
  selectedSubset: string;
  selectedMetric?: TraceMetricKey;
  availableMetrics?: readonly TraceMetricKey[];
  startDateStr: string;
  endDateStr: string;
  activeQuickPreset: QuickRangePreset | null;
}>();

const metricGroups = computed(() => {
  const available = new Set(props.availableMetrics || []);
  return TRACE_METRIC_GROUPS.map((group) => ({
    ...group,
    metrics: TRACE_METRICS.filter(
      (item) => item.group === group.id && available.has(item.key),
    ),
  })).filter((group) => group.metrics.length > 0);
});

defineEmits<{
  (e: "branchChange", value: string): void;
  (e: "subsetChange", value: string): void;
  (e: "metricChange", value: string): void;
  (e: "startDateChange", value: string): void;
  (e: "endDateChange", value: string): void;
  (e: "setQuickPreset", preset: QuickRangePreset): void;
}>();
</script>

<style scoped>
.row {
  margin-bottom: 10px;
  display: flex;
  gap: 10px;
  align-items: center;
}

.btn-row {
  margin-top: 10px;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.input-inactive {
  opacity: 0.55;
  border-style: dashed;
}
</style>
