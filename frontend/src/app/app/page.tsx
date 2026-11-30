import type { Metadata } from "next";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { InstallButton } from "./InstallButton";

export const metadata: Metadata = {
  title: "Get the app",
  description: "Add AskMitra to your iPhone or Android home screen. It opens full-screen like any other app.",
  alternates: { canonical: "/app" },
};

export default async function AppPage() {
  const { t } = await getDictionary();
  const a = t.install;
  return (
    <Container className="max-w-3xl py-10">
      <div className="flex items-center gap-4">
        {/* eslint-disable-next-line @next/next/no-img-element -- static app icon */}
        <img src="/icons/icon-192.png" alt="" width={72} height={72} className="size-18 rounded-2xl shadow-sm" />
        <div>
          <h1 className="text-3xl font-bold">{a.title}</h1>
          <p className="mt-1 text-muted">{a.intro}</p>
        </div>
      </div>

      <InstallButton t={a} />

      <div className="mt-8 grid gap-6 md:grid-cols-2">
        <section aria-labelledby="ios" className="rounded-[var(--radius-card)] border border-line bg-surface p-6">
          <h2 id="ios" className="text-xl font-bold">
            📱 {a.iphone}
          </h2>
          <ol className="mt-4 list-decimal space-y-3 pl-5">
            {a.iphoneSteps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
        </section>
        <section aria-labelledby="android" className="rounded-[var(--radius-card)] border border-line bg-surface p-6">
          <h2 id="android" className="text-xl font-bold">
            🤖 {a.android}
          </h2>
          <ol className="mt-4 list-decimal space-y-3 pl-5">
            {a.androidSteps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
        </section>
      </div>

      <p className="mt-6 text-sm text-muted">{a.note}</p>
    </Container>
  );
}
