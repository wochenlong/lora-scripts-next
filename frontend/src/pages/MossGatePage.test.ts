// @vitest-environment jsdom
import { mount } from "@vue/test-utils"
import { expect, it } from "vitest"
import MossGatePage from "./MossGatePage.vue"
import { i18n } from "../i18n"

it("keeps the original schema for historical configs without an installation gate", () => {
  const page = mount(MossGatePage, { global: { plugins: [i18n], stubs: {
    TrainingPage: { template: '<section><slot name="form-top" /></section>' },
    RouterLink: true,
  } } })
  expect(page.get("section").attributes("schema-name")).toBe("moss-image-anima-lora")
  expect(page.get('[role="status"]').text()).toBe(i18n.global.t("training.retiredMoss"))
  expect(page.find("button").exists()).toBe(false)
  page.unmount()
})
