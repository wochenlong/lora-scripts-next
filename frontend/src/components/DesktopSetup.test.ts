// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"

import { enginesApi, type EngineStatus } from "../api/engines"
import { i18n } from "../i18n"
import { candidates, suggest } from "../training/firstRun"
import DesktopSetup from "./DesktopSetup.vue"

const confirm = vi.hoisted(() => vi.fn())
vi.mock("element-plus", () => ({ ElMessageBox: { confirm } }))
const replace = vi.hoisted(() => vi.fn())
vi.mock("vue-router", () => ({ useRouter: () => ({ replace }) }))
vi.mock("../engines/prefs", () => ({ rememberSelection: async () => {} }))
afterEach(() => {
  vi.restoreAllMocks()
  replace.mockReset()
  vi.useRealTimers()
  localStorage.clear()
})

it("separates MOSS LoKr from LoRA and reuses ready Krea engines", () => {
  expect(candidates("moss-image", true)).toEqual(["kohaku-moss"])
  expect(candidates("moss-image", false)[0]).toBe("kohya")
  expect(candidates("krea2", false)).toEqual(["musubi", "ai-toolkit"])
  expect(suggest([
    { id: "musubi", state: "not_installed", featureEnabled: true },
    { id: "ai-toolkit", state: "ready", featureEnabled: true },
  ])?.id).toBe("ai-toolkit")
})

it("does not install until confirmed and opens the selected model only when ready", async () => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] })
  let state: EngineStatus["state"] = "not_installed"
  vi.spyOn(enginesApi, "status").mockImplementation(async id => ({ id, state, featureEnabled: true }))
  const install = vi.spyOn(enginesApi, "install").mockImplementation(async id => ({
    status: { id, featureEnabled: true, state: "installing" },
  }))
  confirm.mockRejectedValueOnce("cancel").mockResolvedValue({ value: "", action: "confirm" })
  const wrapper = mount(DesktopSetup, { global: { plugins: [i18n] } })
  await flushPromises()
  expect(wrapper.find(".recommendation").exists()).toBe(false)
  await wrapper.get(".choices button").trigger("click")
  await flushPromises()
  await wrapper.findAll(".network button")[1].trigger("click")
  await flushPromises()
  await wrapper.get(".primary").trigger("click")
  await flushPromises()
  expect(confirm).toHaveBeenCalled()
  expect(install).not.toHaveBeenCalled()
  await wrapper.get(".primary").trigger("click")
  await flushPromises()
  expect(install).toHaveBeenCalledWith("kohaku-moss")
  expect(replace).not.toHaveBeenCalled()
  state = "ready"
  await vi.advanceTimersByTimeAsync(2500)
  await flushPromises()
  expect(replace).toHaveBeenCalledWith({ path: "/training", query: {
    model: "moss-image", engine: "kohaku-moss", target: "lora",
  } })
  wrapper.unmount()
})
