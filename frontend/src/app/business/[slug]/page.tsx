import { permanentRedirect } from "next/navigation";

/** /business/{slug} (printed on QR codes and flyers) is the short address for a shop's page. */
export default async function BusinessAlias({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  permanentRedirect(`/marketplace/${encodeURIComponent(slug)}`);
}
