import { expect, it, vi } from "vitest"
import { apiData } from "./client"
import { kohyaApi } from "./kohya"

vi.mock("./client", () => ({ apiData: vi.fn() }))

it("only sends a destructive action for explicit Kohya reinstall", async () => {
  await kohyaApi.repair()
  await kohyaApi.reinstall()
  const bodies = vi.mocked(apiData).mock.calls.map(([, options]) => JSON.parse(String(options?.body)))
  expect(bodies).toEqual([{ dry_run: false }, { dry_run: false, action: "full_reinstall" }])
})
