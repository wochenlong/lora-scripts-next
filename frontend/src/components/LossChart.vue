<script setup lang="ts">
import { computed, ref, useId } from "vue"

interface LossSeries {
  name: string
  color: string
  points: { step: number; value: number }[]
}

const props = defineProps<{ series: LossSeries[] }>()

const gradient = useId()
const hoveredStep = ref<number>()
const WIDTH = 600
const HEIGHT = 170
const PAD = { top: 14, right: 14, bottom: 24, left: 52 }

const domain = computed(() => {
  const all = props.series.flatMap((item) => item.points)
  if (!all.length) return { minX: 0, maxX: 1, minY: 0, maxY: 1 }
  const minX = Math.min(...all.map((p) => p.step))
  const rawMaxX = Math.max(...all.map((p) => p.step))
  const minY = Math.min(...all.map((p) => p.value))
  const rawMaxY = Math.max(...all.map((p) => p.value))
  return {
    minX,
    maxX: rawMaxX === minX ? minX + 1 : rawMaxX,
    minY,
    maxY: rawMaxY === minY ? minY + 1 : rawMaxY,
  }
})

function path(points: { step: number; value: number }[]): string {
  const { minX, maxX, minY, maxY } = domain.value
  return points.map((p, index) => {
    const x = PAD.left + ((p.step - minX) / (maxX - minX)) * (WIDTH - PAD.left - PAD.right)
    const y = PAD.top + (1 - (p.value - minY) / (maxY - minY)) * (HEIGHT - PAD.top - PAD.bottom)
    return `${index === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`
  }).join(" ")
}

const hoverX = computed(() => {
  if (hoveredStep.value == null) return null
  const { minX, maxX } = domain.value
  return PAD.left + (hoveredStep.value - minX) / (maxX - minX) * (WIDTH - PAD.left - PAD.right)
})

function inspect(event: PointerEvent) {
  const svg = event.currentTarget as SVGSVGElement
  const matrix = svg.getScreenCTM()
  if (!matrix) return
  const x = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse()).x
  const { minX, maxX } = domain.value
  const step = minX + (x - PAD.left) / (WIDTH - PAD.left - PAD.right) * (maxX - minX)
  let closest: number | undefined
  for (const item of props.series) {
    for (const point of item.points) {
      if (closest == null || Math.abs(point.step - step) < Math.abs(closest - step)) closest = point.step
    }
  }
  hoveredStep.value = closest
}

function latest(item: LossSeries): string {
  if (hoveredStep.value != null) return item.points.find(p => p.step === hoveredStep.value)?.value.toPrecision(4) ?? "—"
  const point = item.points[item.points.length - 1]
  return point ? point.value.toPrecision(4) : "-"
}

function formatTick(value: number): string {
  return Math.abs(value) < 0.01 ? value.toExponential(1) : String(Number(value.toPrecision(3)))
}
</script>

<template>
  <div class="loss-chart">
    <svg :viewBox="`0 0 ${WIDTH} ${HEIGHT}`" role="img" aria-label="Loss" @pointermove="inspect" @pointerleave="hoveredStep = undefined">
      <defs>
        <linearGradient :id="gradient" x2="0" y2="1">
          <stop stop-color="var(--accent)" stop-opacity="0.14" />
          <stop offset="100%" stop-color="var(--accent)" stop-opacity="0" />
        </linearGradient>
      </defs>
      <line v-for="i in 4" :key="i" :x1="PAD.left" :x2="WIDTH - PAD.right" :y1="PAD.top + (i-1)*33" :y2="PAD.top + (i-1)*33" class="axis" stroke-dasharray="3 4" />
      <path v-if="series.length === 1 && series[0]?.points.length" :d="path(series[0].points) + ' L586,146 L52,146 Z'" :fill="'url(#' + gradient + ')'" />
      <line v-if="hoverX != null" :x1="hoverX" :x2="hoverX" :y1="PAD.top" :y2="HEIGHT - PAD.bottom" stroke="var(--text-faint)" stroke-dasharray="3 3" />
      <line :x1="PAD.left" :y1="PAD.top" :x2="PAD.left" :y2="HEIGHT - PAD.bottom" class="axis" />
      <line :x1="PAD.left" :y1="HEIGHT - PAD.bottom" :x2="WIDTH - PAD.right" :y2="HEIGHT - PAD.bottom" class="axis" />
      <text :x="4" :y="PAD.top + 8" class="tick">{{ formatTick(domain.maxY) }}</text>
      <text :x="4" :y="HEIGHT - PAD.bottom" class="tick">{{ formatTick(domain.minY) }}</text>
      <text :x="PAD.left" :y="HEIGHT - 6" class="tick">{{ domain.minX }}</text>
      <text :x="WIDTH - PAD.right" :y="HEIGHT - 6" class="tick" text-anchor="end">{{ domain.maxX }}</text>
      <path v-for="item in series" :key="item.name" :d="path(item.points)" :stroke="item.color" class="line" />
    </svg>
    <div class="loss-legend">
      <b v-if="hoveredStep != null">Step {{ hoveredStep }}</b>
      <span v-for="item in (series.length > 1 || hoveredStep != null ? series : [])" :key="item.name"><i :style="{ background: item.color }"></i>{{ item.name }} <b>{{ latest(item) }}</b></span>
    </div>
  </div>
</template>
