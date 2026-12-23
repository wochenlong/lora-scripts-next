import type { TaskProgress, TaskStatus } from "../api/tasks"

export function trainingProgress(status: TaskStatus, progress: TaskProgress, totalHint: unknown, lossStep?: number) {
  const positive = (value: unknown) => {
    const n = Number(value)
    return Number.isSafeInteger(n) && n > 0 ? n : undefined
  }
  const total = positive(progress.total_steps) ?? positive(totalHint)
  const step = progress.step ?? lossStep
  let percent: number | undefined
  if (status === "FINISHED") percent = 100
  else if (total && step != null) percent = Math.floor(100 * step / total)
  else if (progress.percent != null && (total || progress.percent > 0)) percent = progress.percent
  if (percent != null) percent = Math.min(100, Math.max(0, percent))
  return { total, step, percent }
}
