/**
 * Turns a plugin's Pydantic JSON Schema into a flat list of form field descriptors.
 * Any plugin config made of numbers, enums/Literals, booleans and strings renders
 * automatically - no frontend code per plugin.
 */
import type { ConfigValues } from '@/types/pipeline'
import type { JsonSchema } from '@/types/plugin'

interface FieldBase {
  key: string
  label: string
  description?: string
  defaultValue: unknown
  visibleIf?: Record<string, unknown>
}

export type FieldDescriptor =
  | (FieldBase & { kind: 'slider'; min: number; max: number; step: number; integer: boolean })
  | (FieldBase & { kind: 'number'; min?: number; max?: number; step: number; integer: boolean })
  | (FieldBase & { kind: 'enum'; options: { value: string | number; label: string }[] })
  | (FieldBase & { kind: 'boolean' })
  | (FieldBase & { kind: 'text'; maxLength?: number; multiline: boolean })
  | (FieldBase & { kind: 'unsupported' })

function resolve(schema: JsonSchema, root: JsonSchema): JsonSchema {
  let current = schema
  // Pydantic wraps $ref'd enums/models in allOf/anyOf in some cases.
  for (let depth = 0; depth < 8; depth++) {
    if (current.$ref) {
      const name = current.$ref.split('/').pop() ?? ''
      const target = root.$defs?.[name] ?? {}
      const { $ref: _ref, ...rest } = current
      current = { ...target, ...rest }
      continue
    }
    if (current.allOf?.length === 1) {
      const { allOf, ...rest } = current
      current = { ...allOf[0], ...rest }
      continue
    }
    const variants = current.anyOf ?? current.oneOf
    if (variants) {
      const nonNull = variants.filter((v) => v.type !== 'null')
      if (nonNull.length === 1) {
        const { anyOf: _a, oneOf: _o, ...rest } = current
        current = { ...nonNull[0], ...rest }
        continue
      }
      if (nonNull.every((v) => 'const' in v)) {
        const { anyOf: _a, oneOf: _o, ...rest } = current
        current = { ...rest, enum: nonNull.map((v) => v.const) }
        continue
      }
    }
    break
  }
  return current
}

const humanize = (key: string) =>
  key.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase())

const optionLabel = (v: unknown) =>
  typeof v === 'string' ? v.charAt(0).toUpperCase() + v.slice(1).replace(/_/g, ' ') : String(v)

export function describeFields(schema: JsonSchema): FieldDescriptor[] {
  return Object.entries(schema.properties ?? {}).map(([key, raw]) => {
    const prop = resolve(raw, schema)
    const base: FieldBase = {
      key,
      label: prop.title ?? humanize(key),
      description: prop.description,
      defaultValue: prop.default,
      visibleIf: prop['x-visible-if'],
    }
    const type = Array.isArray(prop.type) ? prop.type.find((t) => t !== 'null') : prop.type

    if (prop.enum) {
      return {
        ...base,
        kind: 'enum',
        options: prop.enum.map((v) => ({ value: v as string | number, label: optionLabel(v) })),
      }
    }
    if (type === 'boolean') return { ...base, kind: 'boolean' }
    if (type === 'integer' || type === 'number') {
      const integer = type === 'integer'
      const min = prop.minimum ?? prop.exclusiveMinimum
      const max = prop.maximum ?? prop.exclusiveMaximum
      const step = prop['x-step'] ?? prop.multipleOf ?? (integer ? 1 : 0.01)
      if (min !== undefined && max !== undefined) {
        return { ...base, kind: 'slider', min, max, step, integer }
      }
      return { ...base, kind: 'number', min, max, step, integer }
    }
    if (type === 'string') {
      return {
        ...base,
        kind: 'text',
        maxLength: prop.maxLength,
        multiline: prop['x-widget'] === 'textarea',
      }
    }
    return { ...base, kind: 'unsupported' }
  })
}

export function defaultConfig(schema: JsonSchema): ConfigValues {
  return Object.fromEntries(describeFields(schema).map((f) => [f.key, f.defaultValue]))
}

export function isVisible(field: FieldDescriptor, values: ConfigValues): boolean {
  if (!field.visibleIf) return true
  return Object.entries(field.visibleIf).every(([k, v]) => values[k] === v)
}
