import { expect, it } from "vitest"
import { trainingProgress } from "./trainingProgress"

it("prefers engine counters and can restore progress from a saved loss step", () => {
  expect(trainingProgress("RUNNING", { step: 45, total_steps: 100 }, 80, 42).percent).toBe(45)
  expect(trainingProgress("RUNNING", {}, 200, 90).percent).toBe(45)
  expect(trainingProgress("RUNNING", { step: 0, total_steps: 100 }, undefined).percent).toBe(0)
  expect(trainingProgress("RUNNING", { percent: 47 }, undefined).percent).toBe(47)
})

it("only marks completed tasks complete when progress is missing", () => {
  expect(trainingProgress("RUNNING", { step: 15, total_steps: 0, percent: 0 }, undefined).percent).toBeUndefined()
  expect(trainingProgress("FINISHED", {}, undefined).percent).toBe(100)
  expect(trainingProgress("FAILED", {}, 120).percent).toBeUndefined()
  expect(trainingProgress("TERMINATED", { step: 35, total_steps: 100 }, undefined).percent).toBe(35)
})
