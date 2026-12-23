export function trainerVersion(raw?: string | null) {
  const value = raw?.trim().replace(/^v/i, "")
  return value && /^\d+\.\d+\.\d+(?:[-+][\w.-]+)?$/.test(value) ? value : ""
}
