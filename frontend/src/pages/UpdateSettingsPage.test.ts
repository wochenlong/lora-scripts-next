// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { systemApi } from "../api/system"
import { i18n } from "../i18n"
import UpdateSettingsPage from "./UpdateSettingsPage.vue"

vi.mock("../api/system", () => ({ systemApi: { getVersion: vi.fn(), checkUpdate: vi.fn() } }))
vi.mock("../stores/tasks", () => ({ useTasksStore: () => ({ tasks: [], refresh: async () => {} }) }))

function render() {
  return mount(UpdateSettingsPage, { global: { plugins: [i18n] } })
}
afterEach(() => vi.resetAllMocks())

it("keeps the installed trainer and launcher visible offline and rechecks on demand", async () => {
  vi.mocked(systemApi.getVersion).mockResolvedValue({ version: "v3.5.0", launcher_version: "v3.4.0" })
  vi.mocked(systemApi.checkUpdate).mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce({ current: "3.5.0", latest: "3.1.0", has_update: false })
  const page = render()
  await flushPromises()
  expect(page.get(".version-line").text()).toContain("训练器 v3.5.0")
  expect(page.get(".version-line").text()).toContain("启动器 v3.4.0")
  expect(page.get('[role="status"]').attributes("data-kind")).toBe("checkFail")
  await page.get("button").trigger("click")
  await flushPromises()
  expect(systemApi.checkUpdate).toHaveBeenLastCalledWith(true)
  expect(page.get('[role="status"]').text()).toContain("高于当前正式版 v3.1.0")
})

it.each([
  ["3.1.0", "3.1.0", false, "uptoDate"],
  ["3.1.0", "3.5.0", true, "available"],
  ["3.5.0-rc.1", "3.5.0", true, "available"],
  ["unknown", "3.1.0", true, "unknown"],
  ["3.5.0", null, false, "checkFail"],
] as const)("reports %s compared to %s", async (current, latest, has_update, state) => {
  vi.mocked(systemApi.getVersion).mockResolvedValue({ version: current })
  vi.mocked(systemApi.checkUpdate).mockResolvedValue({ current, latest, has_update })
  const page = render()
  await flushPromises()
  expect(page.get('[role="status"]').attributes("data-kind")).toBe(state)
})
