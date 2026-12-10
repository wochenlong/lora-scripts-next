import { describe, expect, it } from "vitest"
import { readFileSync, readdirSync } from "node:fs"
import { resolve } from "node:path"
import { createDefaultModel, executeSchemaSources, serializeModel, validateModel } from "./adapter"
import { buildTrainingConfig } from "../training/params"

const schemaDir = resolve(process.cwd(), "../mikazuki/schema")
const sources = readdirSync(schemaDir).filter((n) => n.endsWith(".ts")).map((name) => ({
  name: name.slice(0, -3), hash: name, schema: readFileSync(resolve(schemaDir, name), "utf8"),
}))

describe("cosine learning rate floor (#524)", () => {
  it.each(["lora-master", "lora-basic", "anima-finetune", "dreambooth", "moss-image-lora", "krea2-lora", "ideogram4-lora"])("round trips active scheduler fields in %s", (name) => {
    const schema = executeSchemaSources(sources, name)
    const model = createDefaultModel(schema)
    const previous = model.lr_scheduler
    const field = schema.sections.flatMap((s) => s.fields).find((f) => f.key === "lr_scheduler")!
    expect(field.options).toContain("cosine_with_min_lr")
    expect(previous).not.toBe("cosine_with_min_lr")
    model.lr_scheduler = "cosine_with_min_lr"
    model.lr_scheduler_min_lr_ratio = 0.2
    model.lr_scheduler_num_cycles = 1
    const serialized = serializeModel(schema, model)
    expect(serialized).toMatchObject({ lr_scheduler: "cosine_with_min_lr", lr_scheduler_min_lr_ratio: 0.2, lr_scheduler_num_cycles: 1 })
    const output = buildTrainingConfig(serialized, name)
    expect(output).toMatchObject({ lr_scheduler: "cosine_with_min_lr", lr_scheduler_min_lr_ratio: 0.2, lr_scheduler_num_cycles: 1 })
    model.lr_scheduler_min_lr_ratio = 1.1
    expect(validateModel(schema, model)).toHaveProperty("lr_scheduler_min_lr_ratio")
    model.lr_scheduler = "constant"
    expect(serializeModel(schema, model)).not.toHaveProperty("lr_scheduler_min_lr_ratio")
    expect(serializeModel(schema, model)).not.toHaveProperty("lr_scheduler_num_cycles")
  })

  it("keeps Kohaku's native cosine + min_value configuration", () => {
    const schema = executeSchemaSources(sources, "kohaku-moss-image-lora")
    const model = createDefaultModel(schema)
    expect(model).toMatchObject({ lr_scheduler_mode: "cosine", lr_min_value: 0.1 })
    model.lr_min_value = 0
    expect(serializeModel(schema, model)).toMatchObject({ lr_scheduler_mode: "cosine", lr_min_value: 0 })
    expect(serializeModel(schema, model)).not.toHaveProperty("lr_scheduler")
  })

  it("does not add an unverified scheduler to Anima Fast", () => {
    const schema = executeSchemaSources(sources, "anima-lora-fast")
    const field = schema.sections.flatMap((s) => s.fields).find((f) => f.key === "lr_scheduler")!
    expect(field.options).not.toContain("cosine_with_min_lr")
  })
})
