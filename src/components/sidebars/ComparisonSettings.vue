<template>
  <section class="panel-card settings-card">
    <div class="section-title">{{ t("comparisonSettings") }}</div>
    <div class="settings-row">
      <div class="setting">
        <span>{{ t("comparisonMode") }}</span>
        <button
          class="setting-switch"
          type="button"
          role="switch"
          :aria-label="t('comparisonBarChart')"
          :aria-checked="mode === 'bar'"
          @click="mode = mode === 'table' ? 'bar' : 'table'"
        >
          <span class="switch-left" aria-hidden="true">{{
            t("comparisonTable")
          }}</span>
          <span class="switch-track" aria-hidden="true"></span>
          <span class="switch-right" aria-hidden="true">{{
            t("comparisonBarChart")
          }}</span>
        </button>
      </div>
      <div class="setting">
        <span>{{ t("comparisonSort") }}</span>
        <button
          class="setting-switch"
          type="button"
          role="switch"
          :aria-label="`${t('comparisonSort')} ${t('comparisonSortDiff')}`"
          :aria-checked="sort === 'diff'"
          @click="sort = sort === 'name' ? 'diff' : 'name'"
        >
          <span class="switch-left" aria-hidden="true">{{
            t("comparisonSortName")
          }}</span>
          <span class="switch-track" aria-hidden="true"></span>
          <span class="switch-right" aria-hidden="true">{{
            t("comparisonSortDiff")
          }}</span>
        </button>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import type { ComparisonMode, ComparisonSort } from "../../types/comparison";

defineProps<{ t: (key: string) => string }>();
const mode = defineModel<ComparisonMode>({ required: true });
const sort = defineModel<ComparisonSort>("sort", { required: true });
</script>

<style scoped>
.settings-card {
  container-type: inline-size;
}

.settings-row {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
  gap: 12px;
}

.setting,
.setting-switch {
  display: flex;
  align-items: center;
  color: var(--muted);
  font-size: 13px;
  font-weight: 600;
}

.setting {
  gap: 6px;
}

.setting-switch {
  min-width: 0;
  max-width: 100%;
  gap: 4px;
  padding: 3px 0;
  border: 0;
  border-radius: var(--radius-compact);
  background: transparent;
  cursor: pointer;
}

.setting-switch[aria-checked="false"] .switch-left,
.setting-switch[aria-checked="true"] .switch-right {
  color: var(--text);
  font-weight: 800;
}

.switch-track {
  position: relative;
  flex: 0 0 30px;
  height: 18px;
  border-radius: 9px;
  background: #788497;
}

.switch-track::before {
  content: "";
  position: absolute;
  top: 3px;
  left: 3px;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: #fff;
}

.setting-switch[aria-checked="true"] .switch-track {
  background: var(--accent);
}

.setting-switch[aria-checked="true"] .switch-track::before {
  transform: translateX(12px);
}

@container (max-width: 19.5rem) {
  .setting {
    flex-direction: column;
    align-items: flex-start;
    gap: 2px;
  }
}
</style>
