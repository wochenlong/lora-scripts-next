// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"

import { enginesApi, type EngineStatus } from "../api/engines"
import { i18n } from "../i18n"
import { candidates, firstRunKey, pendingSetup, suggest } from "../training/firstRun"
import DesktopSetup from "./DesktopSetup.vue"

const confirm = vi.hoisted(() => vi.fn())
vi.mock("element-plus", () => ({ ElMessageBox: { confirm } }))
const replace = vi.hoisted(() => vi.fn())
vi.mock("vue-router", () => ({ useRouter: () => ({ replace }) }))
vi.mock("../engines/prefs", () => ({ rememberSelection: async () => {} }))
afterEach(() => {
  vi.unstubAllGlobals()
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
  let receive: ((event: { data: string }) => void) | undefined
  const close = vi.fn()
  vi.stubGlobal("EventSource", class {
    close = close
    set onmessage(cb: typeof receive) { receive = cb }
  })
  let state: EngineStatus["state"] = "not_installed"
  const poll = vi.spyOn(enginesApi, "status").mockImplementation(async id => ({ id, state, featureEnabled: true }))
  const install = vi.spyOn(enginesApi, "install").mockImplementation(async id => ({
    status: { id, featureEnabled: true, state: "installing" }, progressStream: "/progress",
  }))
  confirm.mockRejectedValueOnce("cancel").mockResolvedValue({ value: "", action: "confirm" })
  const wrapper = mount(DesktopSetup, { global: { plugins: [i18n] } })
  await flushPromises()
  expect(wrapper.find(".recommendation").exists()).toBe(false)
  await wrapper.get(".guided").trigger("click")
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
  expect(pendingSetup()).toEqual({ model: "moss-image", engine: "kohaku-moss", target: "lora" })
  expect(replace).not.toHaveBeenCalled()
  receive?.({ data: JSON.stringify({ type: "progress", phase: "dependencies", percent: 42 }) })
  await flushPromises()
  expect(wrapper.get("progress").attributes("value")).toBe("42")
  receive?.({ data: JSON.stringify({ type: "progress", phase: "dependencies", percent: 70, indeterminate: true, written_mib: 123 }) })
  await flushPromises()
  expect(wrapper.get("progress").attributes("value")).toBeUndefined()
  expect(wrapper.text()).toContain("123 MiB")
  poll.mockRejectedValueOnce(new Error("offline"))
  await vi.advanceTimersByTimeAsync(2500)
  expect(wrapper.text()).toContain("重新连接")
  expect(install).toHaveBeenCalledTimes(1)
  state = "ready"
  await vi.advanceTimersByTimeAsync(5000)
  expect(close).toHaveBeenCalled()
  expect(pendingSetup()).toBeUndefined()
  await flushPromises()
  expect(replace).toHaveBeenCalledWith({ path: "/training", query: {
    model: "moss-image", engine: "kohaku-moss", target: "lora",
  } })
  wrapper.unmount()
})

it("returns to the mode picker and opens the workspace without engine setup", async () => {
  const status = vi.spyOn(enginesApi, "status")
  const install = vi.spyOn(enginesApi, "install")
  const wrapper = mount(DesktopSetup, { global: { plugins: [i18n] } })
  await wrapper.get(".guided").trigger("click")
  await wrapper.get(".back").trigger("click")
  await wrapper.get(".free").trigger("click")
  expect(status).not.toHaveBeenCalled()
  expect(install).not.toHaveBeenCalled()
  expect(wrapper.emitted("done")).toHaveLength(1)
  expect(localStorage.getItem(firstRunKey)).toBe("1")
  wrapper.unmount()
})
