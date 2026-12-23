// Keep discovery and inference on the same gateway path, including tenant prefixes.
export function chatEndpoint(value: string) {
  const base = value.trim().replace(/\/+$/, "")
  if (!base || base.endsWith("/chat/completions")) return base
  const root = /^https?:\/\/[^/]+$/i.test(base)
  return base + (root ? "/v1" : "") + "/chat/completions"
}

export function isLoopback(value: string) {
  try {
    const url = new URL(value)
    return ["http:", "https:"].includes(url.protocol) && ["127.0.0.1", "localhost", "[::1]"].includes(url.hostname)
      && !url.username && !url.password && !url.search && !url.hash
  } catch {
    return false
  }
}
