import { useMemo } from 'react'

import { SegmentedControl } from '@/components/ui/SegmentedControl'
import { Switch } from '@/components/ui/Switch'
import { describeFields, isVisible, type FieldDescriptor } from '@/lib/schema'
import type { ConfigValues } from '@/types/pipeline'
import type { JsonSchema } from '@/types/plugin'

import { FieldShell } from './fields/FieldShell'
import { NumberField } from './fields/NumberField'

interface SchemaFormProps {
  formId: string
  schema: JsonSchema
  /** Values explicitly set by the user (defaults are filled from the schema). */
  values: ConfigValues
  invalidFields?: Set<string>
  onChange: (key: string, value: unknown) => void
  onReset: (key: string) => void
}

/** Auto-generated parameter form for any plugin's Pydantic config schema. */
export function SchemaForm({ formId, schema, values, invalidFields, onChange, onReset }: SchemaFormProps) {
  const fields = useMemo(() => describeFields(schema), [schema])
  const effective = useMemo(
    () => Object.fromEntries(fields.map((f) => [f.key, values[f.key] ?? f.defaultValue])),
    [fields, values],
  )

  if (!fields.length) {
    return <p className="text-xs text-zinc-400">This node has no parameters.</p>
  }

  return (
    <div className="space-y-5">
      {fields
        .filter((f) => isVisible(f, effective))
        .map((field) => {
          const id = `${formId}-${field.key}`
          const value = effective[field.key]
          const modified = field.key in values && values[field.key] !== field.defaultValue
          return (
            <FieldShell
              key={field.key}
              id={id}
              label={field.label}
              description={field.description}
              modified={modified}
              onReset={() => onReset(field.key)}
            >
              <FieldControl
                id={id}
                field={field}
                value={value}
                onChange={(v) => onChange(field.key, v)}
              />
              {invalidFields?.has(field.key) && (
                <p className="text-[11px] text-red-600">Invalid value</p>
              )}
            </FieldShell>
          )
        })}
    </div>
  )
}

function FieldControl({
  id,
  field,
  value,
  onChange,
}: {
  id: string
  field: FieldDescriptor
  value: unknown
  onChange: (value: unknown) => void
}) {
  switch (field.kind) {
    case 'slider':
    case 'number':
      return (
        <NumberField
          id={id}
          value={typeof value === 'number' ? value : Number(field.defaultValue ?? 0)}
          onChange={onChange}
          min={field.min}
          max={field.max}
          step={field.step}
          integer={field.integer}
          slider={field.kind === 'slider'}
        />
      )
    case 'enum':
      return (
        <SegmentedControl
          id={id}
          value={value as string | number}
          options={field.options}
          onChange={onChange}
        />
      )
    case 'boolean':
      return <Switch id={id} checked={Boolean(value)} onChange={onChange} label={field.label} />
    case 'text':
      if (field.multiline) {
        return (
          <textarea
            id={id}
            value={String(value ?? '')}
            maxLength={field.maxLength}
            rows={6}
            spellCheck={false}
            onChange={(e) => onChange(e.target.value)}
            className="w-full resize-y rounded-lg border border-zinc-200 bg-white px-2 py-1.5 font-mono text-[11px] leading-relaxed shadow-xs focus:border-zinc-400 focus:outline-none"
          />
        )
      }
      return (
        <input
          id={id}
          value={String(value ?? '')}
          maxLength={field.maxLength}
          onChange={(e) => onChange(e.target.value)}
          className="h-8 w-full rounded-lg border border-zinc-200 bg-white px-2 text-xs shadow-xs focus:border-zinc-400 focus:outline-none"
        />
      )
    default:
      return (
        <p className="rounded-md bg-zinc-50 px-2 py-1.5 font-mono text-[11px] text-zinc-500">
          {JSON.stringify(value)} <span className="text-zinc-400">(not editable in UI)</span>
        </p>
      )
  }
}
