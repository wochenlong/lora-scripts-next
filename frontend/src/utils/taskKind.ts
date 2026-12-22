import type { TrainingTask } from "../api/tasks"

const KIND_LABEL_KEYS: Record<string, string> = {
  kohaku_moss_install: "tasks.kind.kohakuMossInstall",
  musubi_install: "tasks.kind.musubiInstall",
  moss_install: "tasks.kind.mossInstall",
  anima_fast_install: "tasks.kind.animaFastInstall",
  ai_toolkit_install: "tasks.kind.aiToolkitInstall",
  dataset_caption: "tasks.kind.datasetCaption",
  assets_download: "tasks.kind.assetsDownload",
}

export function kindLabelKey(task: TrainingTask): string {
  const kind = task.metadata.kind
  return typeof kind === "string" ? (KIND_LABEL_KEYS[kind] ?? "") : ""
}

/** Install/download tasks never produce training insights. */
export function isMaintenanceTask(task: TrainingTask): boolean {
  return task.lane === "maintenance" || Boolean(kindLabelKey(task))
}
