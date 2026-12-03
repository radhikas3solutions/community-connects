"use client";

import { fieldLabel } from "@/lib/categories";
import type { AttributeValue, CategoryAttribute, Language } from "@/lib/types";

/**
 * Inputs for a category's detail fields (size, brand, ISBN…). Empty values are sent as "" and
 * dropped by the API, so clearing a field removes it.
 */
export function AttributeFields({
  fields,
  values,
  onChange,
  lang,
  inputClass,
  heading,
  yes,
  no,
  choose,
}: {
  fields: CategoryAttribute[];
  values: Record<string, AttributeValue>;
  onChange: (next: Record<string, AttributeValue>) => void;
  lang: Language;
  inputClass: string;
  heading: string;
  yes: string;
  no: string;
  choose: string;
}) {
  if (fields.length === 0) return null;
  const set = (key: string, value: AttributeValue) => onChange({ ...values, [key]: value });

  return (
    <fieldset className="space-y-3 rounded-xl border border-line p-4 sm:col-span-2">
      <legend className="px-1 font-semibold">{heading}</legend>
      <div className="grid gap-3 sm:grid-cols-2">
        {fields.map((field) => {
          const id = `attr-${field.key}`;
          const label = `${fieldLabel(field, lang)}${field.unit ? ` (${field.unit})` : ""}`;
          const value = values[field.key];
          return (
            <div key={field.key}>
              <label htmlFor={id} className="mb-1 block text-sm font-medium">
                {label}
              </label>
              {field.kind === "select" ? (
                <select
                  id={id}
                  value={typeof value === "string" ? value : ""}
                  onChange={(e) => set(field.key, e.target.value)}
                  className={inputClass}
                >
                  <option value="">{choose}</option>
                  {field.options.map((o) => (
                    <option key={o.value} value={o.value}>
                      {lang === "te" ? o.label_te : o.label_en}
                    </option>
                  ))}
                </select>
              ) : field.kind === "boolean" ? (
                <select
                  id={id}
                  value={value === true ? "yes" : value === false ? "no" : ""}
                  onChange={(e) => set(field.key, e.target.value)}
                  className={inputClass}
                >
                  <option value="">{choose}</option>
                  <option value="yes">{yes}</option>
                  <option value="no">{no}</option>
                </select>
              ) : (
                <input
                  id={id}
                  type="text"
                  inputMode={field.kind === "number" ? "decimal" : undefined}
                  value={value === undefined ? "" : String(value)}
                  onChange={(e) => set(field.key, e.target.value)}
                  maxLength={200}
                  className={inputClass}
                />
              )}
            </div>
          );
        })}
      </div>
    </fieldset>
  );
}
