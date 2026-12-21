// @vitest-environment jsdom
import { mount } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import SectionToc from "./SectionToc.vue"
import { i18n } from "../i18n"

const sections = [
  { id: "basic", title: "基础参数" },
  { id: "network", title: "网络设置" },
]

describe("SectionToc", () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it("previews one section on focus and dismisses on Escape", async () => {
    const wrapper = mount(SectionToc, { props: { sections }, global: { plugins: [i18n] } })
    const first = wrapper.get(".toc-item")
    expect(first.attributes("aria-current")).toBe("location")
    await first.trigger("keydown", { key: "Escape" })
    expect(wrapper.find(".toc-preview").exists()).toBe(false)
    await first.trigger("focus")
    expect(first.get(".toc-preview").text()).toBe("基础参数")
    wrapper.unmount()
  })

  it("navigates without expanding the layout", async () => {
    const target = document.createElement("div")
    target.id = "sec-network"
    const scrollIntoView = vi.fn()
    target.scrollIntoView = scrollIntoView
    document.body.appendChild(target)
    const wrapper = mount(SectionToc, { props: { sections }, global: { plugins: [i18n] } })
    const item = wrapper.findAll(".toc-item")[1]
    expect(item.attributes("aria-label")).toBe("网络设置")
    await item.trigger("click")
    expect(scrollIntoView).toHaveBeenCalledWith({ behavior: "smooth", block: "start" })
    expect(item.attributes("aria-current")).toBe("location")
    expect(wrapper.find(".toc-preview").exists()).toBe(false)
    target.remove()
    wrapper.unmount()
  })
})
