import { enginePreferenceOrder, resolveModule, type TrainingEngine, type TrainingModel } from "./modules"
import type { EngineStatus } from "../api/engines"

export const firstRunKey = "nt.desktop.setup.v1"

export function candidates(model: TrainingModel, lokr: boolean): TrainingEngine[] {
  if (model === "moss-image" && lokr) return ["kohaku-moss"]
  return enginePreferenceOrder(model).filter(id =>
    id !== "kohaku-moss" && resolveModule(model, id, "lora"))
}

export function suggest(statuses: EngineStatus[]) {
  const enabled = statuses.filter(s => s.featureEnabled && !["disabled", "coming_soon"].includes(s.state))
  return enabled.find(s => s.state === "ready")
    ?? enabled.find(s => ["installing", "auditing"].includes(s.state))
    ?? enabled.find(s => s.state === "not_installed")
    ?? enabled[0]
}
