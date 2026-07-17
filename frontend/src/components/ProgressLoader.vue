<template>
  <div
    class="slms-progress"
    :class="[
      `slms-progress--${resolvedVariant}`,
      { 'slms-progress--compact': size === 'compact' },
    ]"
    :aria-label="`Прогресс ${clamped}%`"
  >
    <svg class="slms-progress__defs" aria-hidden="true" width="0" height="0">
      <defs>
        <linearGradient :id="`${uid}-stroke-main`" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stop-color="#3b82f6" />
          <stop offset="45%" stop-color="#1d4ed8" />
          <stop offset="100%" stop-color="#172554" />
        </linearGradient>
        <linearGradient :id="`${uid}-gold`" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stop-color="#eab308" />
          <stop offset="50%" stop-color="#fde68a" />
          <stop offset="100%" stop-color="#ca8a04" />
        </linearGradient>
        <linearGradient :id="`${uid}-crimson`" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stop-color="#ef4444" />
          <stop offset="100%" stop-color="#991b1b" />
        </linearGradient>
        <radialGradient :id="`${uid}-hub`" cx="35%" cy="35%" r="65%">
          <stop offset="0%" stop-color="#f8fafc" />
          <stop offset="35%" stop-color="#64748b" />
          <stop offset="100%" stop-color="#1e293b" />
        </radialGradient>
        <radialGradient :id="`${uid}-gear-sm`" cx="32%" cy="30%" r="70%">
          <stop offset="0%" stop-color="#f8fafc" />
          <stop offset="55%" stop-color="#cbd5e1" />
          <stop offset="100%" stop-color="#64748b" />
        </radialGradient>
        <filter :id="`${uid}-glow`" x="-40%" y="-40%" width="180%" height="180%">
          <feGaussianBlur in="SourceGraphic" stdDeviation="1.4" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>
    </svg>

    <!-- Сетка -->
    <template v-if="resolvedVariant === 'grid'">
      <div class="slms-progress__stage slms-progress__stage--grid">
        <div class="slms-progress__plate">
          <div class="slms-progress__plate-inner">
            <div class="slms-progress__plate-shine" aria-hidden="true" />
            <div class="slms-progress__grid" :style="gridStyle">
              <span
                v-for="i in cellIndexes"
                :key="i"
                class="slms-progress__cell"
                :class="cellClass(i)"
                :style="{ '--slms-cell-i': i }"
              />
            </div>
          </div>
        </div>
      </div>
    </template>

    <!-- Колесо -->
    <template v-else-if="resolvedVariant === 'rzd-wheel'">
      <div class="slms-progress__stage slms-progress__stage--wheel">
        <div class="slms-progress__wheel-frame">
          <svg class="slms-progress__wheel-svg" viewBox="0 0 128 128" aria-hidden="true">
            <circle
              class="slms-progress__wheel-orbit slms-progress__wheel-orbit--outer"
              cx="64"
              cy="64"
              r="58"
              fill="none"
            />
            <circle
              class="slms-progress__wheel-orbit slms-progress__wheel-orbit--inner"
              cx="64"
              cy="64"
              r="50"
              fill="none"
            />
            <circle
              cx="64"
              cy="64"
              r="54"
              fill="none"
              stroke-width="5"
              :stroke="`url(#${uid}-stroke-main)`"
              opacity="0.14"
            />
            <circle class="slms-progress__wheel-rail" cx="64" cy="64" r="54" fill="none" stroke-width="4.5" />
            <circle
              class="slms-progress__wheel-progress"
              cx="64"
              cy="64"
              r="54"
              fill="none"
              stroke-width="5"
              stroke-linecap="round"
              :stroke="`url(#${uid}-stroke-main)`"
              :filter="`url(#${uid}-glow)`"
              :stroke-dasharray="wheelCircumference"
              :stroke-dashoffset="wheelProgressOffset"
              transform="rotate(-90 64 64)"
            />
            <g class="slms-progress__wheel-spokes">
              <circle class="slms-progress__wheel-hub" cx="64" cy="64" r="15" :fill="`url(#${uid}-hub)`" />
              <circle
                cx="64"
                cy="64"
                r="15.5"
                fill="none"
                :stroke="`url(#${uid}-gold)`"
                stroke-width="1.25"
              />
              <g v-for="spoke in wheelSpokeIndexes" :key="spoke" :transform="`rotate(${spoke * 45} 64 64)`">
                <rect
                  x="61.5"
                  y="24"
                  width="5"
                  height="28"
                  rx="1.5"
                  :fill="`url(#${uid}-crimson)`"
                />
              </g>
            </g>
          </svg>
        </div>
      </div>
    </template>

    <!-- Шестерни -->
    <template v-else>
      <div class="slms-progress__stage slms-progress__stage--gears">
        <div class="slms-progress__gears-plate">
          <div class="slms-progress__gears-rail slms-progress__gears-rail--top" aria-hidden="true" />
          <svg class="slms-progress__gears-svg" viewBox="0 0 240 118" aria-hidden="true">
            <g transform="translate(88, 59)">
              <g class="slms-progress__gear-rot slms-progress__gear-rot--a">
                <g v-for="n in 12" :key="'ga' + n" :transform="`rotate(${(n - 1) * 30})`">
                  <rect
                    x="-5"
                    y="-50"
                    width="10"
                    height="16"
                    rx="2.5"
                    :fill="`url(#${uid}-crimson)`"
                    :filter="`url(#${uid}-glow)`"
                  />
                </g>
                <circle
                  class="slms-progress__gear-body slms-progress__gear-body--a"
                  r="34"
                  :fill="`url(#${uid}-hub)`"
                  stroke="rgb(30 41 59 / 0.35)"
                  stroke-width="0.5"
                />
                <circle
                  r="34.5"
                  fill="none"
                  :stroke="`url(#${uid}-gold)`"
                  stroke-width="1.2"
                />
                <circle r="16" :fill="`url(#${uid}-hub)`" stroke="rgb(202 138 4 / 0.85)" stroke-width="1" />
                <text
                  class="slms-progress__gear-pct"
                  text-anchor="middle"
                  dominant-baseline="central"
                  y="1"
                >
                  {{ clamped }}
                </text>
              </g>
            </g>
            <g transform="translate(168, 59)">
              <g class="slms-progress__gear-rot slms-progress__gear-rot--b">
                <g v-for="n in 10" :key="'gb' + n" :transform="`rotate(${(n - 1) * 36})`">
                  <rect x="-4" y="-38" width="8" height="13" rx="2" class="slms-progress__gear-tooth-b" />
                </g>
                <circle r="26" :fill="`url(#${uid}-gear-sm)`" stroke="rgb(71 85 105 / 0.4)" stroke-width="0.5" />
                <circle r="26.5" fill="none" stroke="#64748b" stroke-width="1" opacity="0.85" />
                <circle r="11" fill="#334155" stroke="rgb(148 163 184 / 0.8)" stroke-width="0.8" />
              </g>
            </g>
          </svg>
          <div class="slms-progress__gears-rail slms-progress__gears-rail--bottom" aria-hidden="true" />
          <div class="slms-progress__gears-bar-track">
            <div class="slms-progress__gears-bar-glow" :style="{ width: `${clamped}%` }" />
            <div class="slms-progress__gears-bar" :style="{ width: `${clamped}%` }" />
          </div>
        </div>
      </div>
    </template>

    <div class="slms-progress__meta" :data-accent="metaAccent">
      <span class="slms-progress__pct">{{ clamped }}<span class="slms-progress__pct-suffix">%</span></span>
      <span v-if="message" class="slms-progress__msg">{{ message }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, useId } from "vue";

import {
  getProgressLoaderVariant,
  type ProgressLoaderVariant,
} from "@/composables/useProgressLoaderPreference";

const wheelSpokeIndexes = [0, 1, 2, 3, 4, 5, 6, 7];

const props = withDefaults(
  defineProps<{
    modelValue: number;
    message?: string;
    cols?: number;
    rows?: number;
    size?: "default" | "compact";
    variant?: ProgressLoaderVariant;
  }>(),
  { message: "", cols: 8, rows: 5, size: "default", variant: undefined },
);

const uid = useId().replaceAll(/[^a-zA-Z0-9_-]/g, "_");

const resolvedVariant = computed<ProgressLoaderVariant>(() => {
  if (props.variant) return props.variant;
  return getProgressLoaderVariant();
});

const metaAccent = computed(() => {
  if (resolvedVariant.value === "rzd-wheel") return "rail";
  if (resolvedVariant.value === "rzd-gears") return "crimson";
  return "primary";
});

const cells = computed(() => props.cols * props.rows);
const clamped = computed(() => Math.min(100, Math.max(0, Math.round(props.modelValue))));
const filledCount = computed(() => Math.round((cells.value * clamped.value) / 100));
const cellIndexes = computed(() => Array.from({ length: cells.value }, (_, i) => i));
const gridStyle = computed(() => ({ gridTemplateColumns: `repeat(${props.cols}, 1fr)` }));

function cellClass(index: number) {
  return { "slms-progress__cell--on": index < filledCount.value };
}

const wheelCircumference = 2 * Math.PI * 54;

const wheelProgressOffset = computed(() => {
  const pct = clamped.value / 100;
  return wheelCircumference * (1 - pct);
});
</script>

<style scoped>
.slms-progress {
  --slms-progress-cell: 11px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 1.25rem;
  font-family: var(--slms-font-loader-ui, var(--slms-font-body));
}

.slms-progress__defs {
  position: absolute;
  width: 0;
  height: 0;
  overflow: hidden;
}

.slms-progress__stage {
  display: flex;
  flex-direction: column;
  align-items: center;
  width: 100%;
  max-width: min(360px, 100%);
}

/* ─── Метаданные ─── */
.slms-progress__meta {
  text-align: center;
  width: 100%;
}

.slms-progress__pct {
  font-family: var(--slms-font-loader-display, serif);
  font-size: clamp(2rem, 4.5vw, 2.75rem);
  font-weight: 550;
  font-variation-settings: "SOFT" 40, "WONK" 0.85;
  letter-spacing: -0.04em;
  line-height: 1;
  color: var(--sdo-text);
  text-shadow: 0 1px 0 rgb(255 255 255 / 0.8);
}

.slms-progress__meta[data-accent="rail"] .slms-progress__pct {
  color: var(--slms-rzd-rail, #1e293b);
}

.slms-progress__meta[data-accent="crimson"] .slms-progress__pct {
  color: #0f172a;
}

.slms-progress__pct-suffix {
  font-size: 0.45em;
  font-weight: 600;
  opacity: 0.72;
  margin-left: 0.06em;
  vertical-align: 0.28em;
}

.slms-progress__msg {
  display: block;
  margin-top: 0.65rem;
  font-size: 0.8125rem;
  font-weight: 500;
  letter-spacing: 0.02em;
  line-height: 1.45;
  color: var(--sdo-text-secondary);
  max-width: 28em;
  margin-left: auto;
  margin-right: auto;
}

/* ─── Сетка ─── */
.slms-progress__plate {
  position: relative;
  padding: 1px;
  border-radius: 20px;
  background: linear-gradient(
    135deg,
    rgb(255 255 255 / 0.95),
    rgb(255 255 255 / 0.35) 40%,
    rgb(37 99 235 / 0.18) 100%
  );
  box-shadow: var(--slms-loader-shadow-elevated);
  width: fit-content;
  max-width: 100%;
}

.slms-progress__plate-inner {
  position: relative;
  border-radius: 19px;
  padding: 14px 16px;
  background: linear-gradient(165deg, rgb(248 250 252 / 0.94) 0%, rgb(241 245 249 / 0.88) 100%);
  backdrop-filter: blur(10px);
  overflow: hidden;
}

.slms-progress__plate-shine {
  pointer-events: none;
  position: absolute;
  inset: -50%;
  background: var(--slms-loader-sheen);
  opacity: 0.35;
  animation: slms-shine-drift 7s ease-in-out infinite;
}

@keyframes slms-shine-drift {
  0%,
  100% {
    transform: translate(-8%, -8%) rotate(0deg);
  }
  50% {
    transform: translate(6%, 4%) rotate(8deg);
  }
}

.slms-progress__grid {
  position: relative;
  z-index: 1;
  display: grid;
  gap: 6px;
}

.slms-progress__cell {
  width: var(--slms-progress-cell);
  height: var(--slms-progress-cell);
  border-radius: 5px;
  background: color-mix(in srgb, var(--sdo-primary) 11%, var(--sdo-surface));
  box-shadow: 0 1px 2px rgb(15 23 42 / 0.05) inset;
  transition:
    background 0.35s cubic-bezier(0.34, 1.3, 0.64, 1),
    box-shadow 0.35s ease,
    transform 0.35s cubic-bezier(0.34, 1.3, 0.64, 1);
  transform: scale(1);
}

.slms-progress__cell--on {
  background: linear-gradient(145deg, #3b82f6 0%, #1d4ed8 48%, #1e3a8a 100%);
  box-shadow:
    var(--slms-loader-glow-primary),
    0 1px 0 rgb(255 255 255 / 0.35) inset;
  transform: scale(1.06);
  animation: slms-cell-pulse 2.4s ease-in-out infinite;
  animation-delay: calc(var(--slms-cell-i, 0) * 0.04s);
}

@keyframes slms-cell-pulse {
  0%,
  100% {
    filter: brightness(1);
  }
  50% {
    filter: brightness(1.08);
  }
}

/* ─── Колесо ─── */
.slms-progress__wheel-frame {
  position: relative;
  padding: 12px;
  border-radius: 50%;
  background: radial-gradient(
    circle at 32% 28%,
    rgb(255 255 255 / 0.95) 0%,
    rgb(226 232 240 / 0.5) 42%,
    rgb(203 213 225 / 0.85) 100%
  );
  box-shadow:
    var(--slms-loader-shadow-elevated),
    0 0 0 1px rgb(255 255 255 / 0.65) inset;
}

.slms-progress__wheel-svg {
  width: 132px;
  height: 132px;
  display: block;
  filter: drop-shadow(0 10px 20px rgb(15 23 42 / 0.12));
}

.slms-progress__wheel-orbit--outer {
  stroke: rgb(148 163 184 / 0.35);
  stroke-width: 1;
  stroke-dasharray: 3 5;
}

.slms-progress__wheel-orbit--inner {
  stroke: rgb(148 163 184 / 0.22);
  stroke-width: 1;
}

.slms-progress__wheel-rail {
  stroke: rgb(71 85 105 / 0.45);
  stroke-dasharray: 7 6;
}

.slms-progress__wheel-progress {
  transition: stroke-dashoffset 0.45s cubic-bezier(0.33, 1, 0.68, 1);
}

.slms-progress__wheel-spokes {
  transform-origin: 64px 64px;
  animation: slms-wheel-spin 3.2s linear infinite;
}

.slms-progress__wheel-hub {
  stroke: rgb(202 138 4 / 0.9);
  stroke-width: 1.2;
}

@keyframes slms-wheel-spin {
  to {
    transform: rotate(360deg);
  }
}

/* ─── Шестерни ─── */
.slms-progress__gears-plate {
  width: 100%;
  max-width: 300px;
  padding: 14px 12px 16px;
  border-radius: 22px;
  background: linear-gradient(180deg, #f8fafc 0%, #e2e8f0 55%, #cbd5e1 100%);
  box-shadow:
    var(--slms-loader-shadow-elevated),
    0 0 0 1px rgb(255 255 255 / 0.55) inset;
  border: 1px solid rgb(148 163 184 / 0.45);
}

.slms-progress__gears-rail {
  height: 5px;
  margin: 0 10px;
  border-radius: 3px;
  background: repeating-linear-gradient(
    90deg,
    rgb(71 85 105 / 0.55) 0,
    rgb(71 85 105 / 0.55) 12px,
    transparent 12px,
    transparent 20px
  );
  opacity: 0.65;
}

.slms-progress__gears-rail--top {
  margin-bottom: 6px;
}

.slms-progress__gears-rail--bottom {
  margin-top: 4px;
  margin-bottom: 10px;
}

.slms-progress__gears-svg {
  width: 100%;
  height: auto;
  display: block;
  max-height: 118px;
}

.slms-progress__gear-rot--a {
  transform-origin: 0 0;
  animation: slms-gear-spin-cw 2.8s linear infinite;
}

.slms-progress__gear-rot--b {
  transform-origin: 0 0;
  animation: slms-gear-spin-ccw 2.8s linear infinite;
}

.slms-progress__gear-tooth-b {
  fill: #334155;
}

.slms-progress__gear-pct {
  font-family: var(--slms-font-loader-display, serif);
  font-size: 15px;
  font-weight: 600;
  fill: #fff;
  letter-spacing: -0.03em;
  paint-order: stroke fill;
  stroke: rgb(15 23 42 / 0.35);
  stroke-width: 0.35px;
}

.slms-progress__gears-bar-track {
  position: relative;
  height: 9px;
  margin: 0 14px;
  border-radius: 999px;
  background: rgb(15 23 42 / 0.08);
  box-shadow: 0 1px 2px rgb(255 255 255 / 0.65) inset;
  overflow: hidden;
}

.slms-progress__gears-bar {
  position: relative;
  z-index: 2;
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #b91c1c 0%, #dc2626 40%, #eab308 100%);
  transition: width 0.45s cubic-bezier(0.33, 1, 0.68, 1);
  box-shadow: 0 0 14px rgb(220 38 38 / 0.35);
}

.slms-progress__gears-bar-glow {
  position: absolute;
  z-index: 1;
  left: 0;
  top: 0;
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, rgb(239 68 68 / 0.45), rgb(234 179 8 / 0.35));
  filter: blur(8px);
  opacity: 0.85;
  transition: width 0.45s cubic-bezier(0.33, 1, 0.68, 1);
  pointer-events: none;
}

@keyframes slms-gear-spin-cw {
  to {
    transform: rotate(360deg);
  }
}

@keyframes slms-gear-spin-ccw {
  to {
    transform: rotate(-360deg);
  }
}

/* ─── Компактный режим ─── */
.slms-progress--compact {
  gap: 0.75rem;
}

.slms-progress--compact .slms-progress__plate-inner {
  padding: 10px 12px;
}

.slms-progress--compact {
  --slms-progress-cell: 8px;
}

.slms-progress--compact .slms-progress__grid {
  gap: 4px;
}

.slms-progress--compact .slms-progress__pct {
  font-size: 1.65rem;
}

.slms-progress--compact .slms-progress__msg {
  font-size: 0.75rem;
  margin-top: 0.45rem;
}

.slms-progress--compact .slms-progress__wheel-svg {
  width: 104px;
  height: 104px;
}

.slms-progress--compact .slms-progress__wheel-frame {
  padding: 8px;
}

.slms-progress--compact .slms-progress__gears-plate {
  padding: 10px 8px 12px;
  max-width: 260px;
}

.slms-progress--compact .slms-progress__gears-svg {
  max-height: 96px;
}

@media (prefers-reduced-motion: reduce) {
  .slms-progress__plate-shine,
  .slms-progress__cell--on {
    animation: none;
  }

  .slms-progress__wheel-spokes,
  .slms-progress__gear-rot--a,
  .slms-progress__gear-rot--b {
    animation: none;
  }
}
</style>
