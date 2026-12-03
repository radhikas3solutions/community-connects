import type { AttributeValue, Category, CategoryAttribute, Language } from "@/lib/types";

export const categoryName = (c: Category, lang: Language) => (lang === "te" ? c.name_te : c.name_en);

/** Categories without a parent: what category grids and the first row of filters show. */
export const topLevel = (cats: Category[]) => cats.filter((c) => c.parent_id == null);

export const subcategories = (cats: Category[], parent: Category) => cats.filter((c) => c.parent_id === parent.id);

/** The parent whose subcategories to offer: the chosen category itself, or its parent. */
export function parentFor(cats: Category[], slug: string | undefined): Category | null {
  const chosen = cats.find((c) => c.slug === slug);
  if (!chosen) return null;
  if (chosen.parent_id != null) return cats.find((c) => c.id === chosen.parent_id) ?? null;
  return subcategories(cats, chosen).length ? chosen : null;
}

/** Each top-level category followed by its subcategories, labelled "Clothing & Sarees › Sarees". */
export function withSubcategories(cats: Category[], lang: Language): { category: Category; label: string }[] {
  return topLevel(cats).flatMap((parent) => [
    { category: parent, label: categoryName(parent, lang) },
    ...subcategories(cats, parent).map((child) => ({
      category: child,
      label: `${categoryName(parent, lang)} › ${categoryName(child, lang)}`,
    })),
  ]);
}

/** A category's detail fields: its parent's first, then its own (its own win on the same key). */
export function fieldsFor(cats: Category[], categoryId: number | null | undefined): CategoryAttribute[] {
  const own = cats.find((c) => c.id === categoryId);
  if (!own) return [];
  const parent = own.parent_id != null ? cats.find((c) => c.id === own.parent_id) : undefined;
  const merged = new Map<string, CategoryAttribute>();
  for (const a of [...(parent?.attributes ?? []), ...(own.attributes ?? [])]) merged.set(a.key, a);
  return [...merged.values()];
}

/** "Silk", "Yes", "84,000 mi": a stored value as people read it. */
export function formatAttribute(field: CategoryAttribute, value: AttributeValue, lang: Language): string {
  if (field.kind === "boolean") return value ? (lang === "te" ? "అవును" : "Yes") : lang === "te" ? "కాదు" : "No";
  if (field.kind === "select") {
    const option = field.options.find((o) => o.value === value);
    return option ? (lang === "te" ? option.label_te : option.label_en) : String(value);
  }
  if (field.kind === "number" && typeof value === "number") {
    const n = value.toLocaleString(lang === "te" ? "te-IN" : "en-US");
    return field.unit ? `${n} ${field.unit}` : n;
  }
  return String(value);
}

export const fieldLabel = (field: CategoryAttribute, lang: Language) => (lang === "te" ? field.label_te : field.label_en);
