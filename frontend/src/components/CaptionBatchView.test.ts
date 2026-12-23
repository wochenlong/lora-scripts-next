// @vitest-environment jsdom
import { flushPromises, mount } from "@vue/test-utils"
import { expect, it, vi } from "vitest"
import { i18n } from "../i18n"
import { taggerApi, type CaptionJobStatus } from "../api/tagger"
import CaptionBatchView from "./CaptionBatchView.vue"

it("separates in-flight and finished indexes, then cycles through matching results", async () => {
  const item = vi.spyOn(taggerApi, "captionItem").mockImplementation(async (_, index) => ({
    filename: index + ".png", thumbnail: "thumb-" + index, caption: "caption-" + index, status: "written",
  }))
  const status: CaptionJobStatus = {
    job_id: "job", phase: "captioning", mode: "natural", message: "", current: 1, total: 2,
    filename: "0.png", succeeded: 1, failed: 0, cancelled: 0, errors: [], updated_at: 1, active_index: 0, latest_index: 1,
  }
  const view = mount(CaptionBatchView, { props: { status, busy: true }, global: { plugins: [i18n] } })
  try {
    await flushPromises()
    expect(view.get("img").attributes("src")).toBe("thumb-0")
    expect(view.get(".caption-preview").text()).toContain("1.png")
    expect(view.get(".caption-preview p").text()).toBe("caption-1")
    await view.setProps({ busy: false, status: { ...status, current: 2, phase: "done" } })
    await flushPromises()
    expect(view.get("img").attributes("src")).toBe("thumb-1")
    await view.findAll(".batch-photo button")[1].trigger("click")
    await flushPromises()
    expect(view.get("img").attributes("src")).toBe("thumb-0")
    expect(view.get(".caption-preview p").text()).toBe("caption-0")
    await view.findAll(".batch-photo button")[0].trigger("click")
    await flushPromises()
    expect(view.get(".caption-preview p").text()).toBe("caption-1")
  } finally {
    view.unmount()
    item.mockRestore()
  }
})
