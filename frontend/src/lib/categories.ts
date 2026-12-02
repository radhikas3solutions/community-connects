import type { Category, Language } from "@/lib/types";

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
