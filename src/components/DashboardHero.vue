<template>
  <header ref="topbar" class="topbar">
    <div class="brand">
      <slot name="brand" />
    </div>
    <div class="hero-tabs">
      <button
        v-for="tab in tabs"
        :key="tab.id"
        class="tab-btn"
        :class="{ active: selectedTabId === tab.id }"
        type="button"
        @click="$emit('tabChange', tab.id)"
      >
        {{ t(tab.titleKey) }}
      </button>
    </div>
    <div class="badges">
      <div v-if="showBadges" class="badge">
        {{ t("runsLabel") }}: {{ runCount }}
      </div>
      <div v-if="showBadges || showBenchmarkBadge" class="badge">
        {{ t("testcasesLabel") }}: {{ benchmarkCount }}
      </div>
      <div class="badge">
        {{ t("versionLabel") }}: {{ version }}-{{ commitHash }}
      </div>
      <div class="badge">{{ t("buildLabel") }}: {{ buildTimeText }}</div>
    </div>
  </header>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, onUpdated, ref } from "vue";
import type { TabConfig } from "../config/tabs";
import { formatDate } from "../services/dataService";

const props = defineProps<{
  tabs: TabConfig[];
  selectedTabId: string;
  t: (key: string) => string;
  version: string;
  commitHash: string;
  buildTimestamp: number;
  runCount: number;
  benchmarkCount: number;
  showBadges?: boolean;
  showBenchmarkBadge?: boolean;
}>();

const buildDate = new Date(props.buildTimestamp);
const buildTimeText = `${formatDate(buildDate)} ${String(buildDate.getHours()).padStart(2, "0")}:${String(buildDate.getMinutes()).padStart(2, "0")}`;

const topbar = ref<HTMLElement | null>(null);
let resizeObserver: ResizeObserver | undefined;

function updateLayout() {
  const header = topbar.value;
  if (!header) return;

  // Measure the unwrapped layout so the breakpoint follows the actual labels.
  header.classList.remove("topbar-stacked");
  const needsSecondRow = header.scrollWidth > header.clientWidth;
  header.classList.toggle("topbar-stacked", needsSecondRow);
}

onMounted(() => {
  const header = topbar.value;
  if (!header) return;

  resizeObserver = new ResizeObserver(updateLayout);
  resizeObserver.observe(header);
  for (const group of header.children) resizeObserver.observe(group);
  updateLayout();
});
onUpdated(updateLayout);
onBeforeUnmount(() => resizeObserver?.disconnect());

defineEmits<{
  (e: "tabChange", tabId: string): void;
}>();
</script>

<style scoped>
.brand {
  flex: 0 0 auto;
  grid-area: brand;
}

.hero-tabs {
  display: flex;
  flex: 1 0 auto;
  gap: 8px;
  grid-area: tabs;
}

.badges {
  display: flex;
  flex: 0 0 auto;
  gap: 10px;
  grid-area: badges;
  justify-content: flex-end;
}

.topbar-stacked {
  display: grid;
  grid-template-columns: fit-content(55%) minmax(0, 1fr);
  grid-template-areas:
    "brand badges"
    "tabs tabs";
  gap: 12px 16px;
}

.topbar-stacked .brand {
  min-width: 0;
  overflow-wrap: anywhere;
}

.topbar-stacked .hero-tabs,
.topbar-stacked .badges {
  min-width: 0;
  flex-wrap: wrap;
}

.topbar-stacked .tab-btn,
.topbar-stacked .badge {
  min-width: 0;
  max-width: 100%;
  overflow-wrap: anywhere;
}

.badge {
  padding: 6px 10px;
  background: #e6efff;
  color: #3a7ff6;
  border-radius: var(--radius-control);
  font-weight: 700;
  font-size: 12px;
}
</style>
