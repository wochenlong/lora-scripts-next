// Keep discovery and inference on the same gateway path, including tenant prefixes.
export function chatEndpoint(value: string) {
  const base = value.trim().replace(/\/+$/, "")
  if (!base || base.endsWith("/chat/completions")) return base
  const root = /^https?:\/\/[^/]+$/i.test(base)
  return base + (root ? "/v1" : "") + "/chat/completions"
}
