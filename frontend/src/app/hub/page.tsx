import { redirect } from "next/navigation";

/** The Business Hub lives at /vendor; /hub is the short address for it. */
export default function HubPage() {
  redirect("/vendor");
}
