import type { Dictionary } from "@/i18n/dictionaries";
import { WEEKDAYS, type Language, type Vendor, type Weekday } from "@/lib/types";

/** "18:30" → "6:30 PM"; "24:00" (closing at midnight) → "12:00 AM". */
function clock(time: string): string {
  if (time === "24:00") return "12:00 AM";
  const [h = 0, m = 0] = time.split(":").map(Number);
  return `${((h + 11) % 12) + 1}:${String(m).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
}

/** Today's weekday where AskMitra's shops are (Northern Virginia / DMV). */
function today(): Weekday {
  const name = new Intl.DateTimeFormat("en-US", { weekday: "short", timeZone: "America/New_York" })
    .format(new Date())
    .toLowerCase()
    .slice(0, 3);
  return (WEEKDAYS as readonly string[]).includes(name) ? (name as Weekday) : "mon";
}

/** The shop's weekly opening hours, today's row highlighted. Nothing when hours aren't set. */
export function OpeningHours({ vendor, lang, t }: { vendor: Vendor; lang: Language; t: Dictionary["shop"] }) {
  if (!vendor.hours && !vendor.hours_note) return null;
  const now = today();
  return (
    <section aria-labelledby="hours-heading" className="text-sm" lang={lang}>
      <h2 id="hours-heading" className="mb-2 text-lg font-bold">
        🕒 {t.hours}
      </h2>
      {vendor.hours && (
        <table className="w-full">
          <tbody>
            {WEEKDAYS.map((day) => {
              const ranges = vendor.hours?.[day] ?? [];
              const isToday = day === now;
              return (
                <tr key={day} className={isToday ? "font-semibold" : undefined}>
                  <th scope="row" className="py-0.5 pr-3 text-left font-normal">
                    <span className={isToday ? "font-semibold" : undefined}>{t.days[day]}</span>
                    {isToday && <span className="ml-1 text-xs text-brand-700">({t.today})</span>}
                  </th>
                  <td className="py-0.5 text-right">
                    {ranges.length ? ranges.map(([a, b]) => `${clock(a)} – ${clock(b)}`).join(", ") : <span className="text-muted">{t.closed}</span>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      {vendor.hours_note && <p className="mt-2 text-muted">{vendor.hours_note}</p>}
    </section>
  );
}
