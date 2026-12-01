/**
 * Places and money for a worldwide AskMitra: address search (OpenStreetMap, via Photon), the
 * country a place is in, and the currency people there price things in.
 */

export interface GeoPoint {
  lat: number;
  lng: number;
}

/** One place suggestion from the address search. */
export interface Place {
  key: string;
  /** "12 Gandhi Road, Hyderabad, Telangana 500001, India" */
  label: string;
  line1: string;
  city: string;
  region: string;
  postcode: string;
  /** ISO 3166 two-letter code, upper case: "IN". */
  country: string;
  countryName: string;
  /** "house" | "street" | "city" | … (how precise the match is) */
  type: string;
  point: GeoPoint;
}

const PHOTON_URL = "https://photon.komoot.io";

interface PhotonFeature {
  geometry: { coordinates: [number, number] };
  properties: {
    osm_id?: number;
    osm_type?: string;
    name?: string;
    housenumber?: string;
    street?: string;
    city?: string;
    town?: string;
    village?: string;
    district?: string;
    locality?: string;
    county?: string;
    state?: string;
    postcode?: string;
    country?: string;
    countrycode?: string;
    type?: string;
  };
}

function toPlace(f: PhotonFeature): Place {
  const p = f.properties;
  const [lng, lat] = f.geometry.coordinates;
  const street = [p.housenumber, p.street].filter(Boolean).join(" ");
  const city = p.city || p.town || p.village || p.district || p.locality || p.county || "";
  // A named place on a street ("Charminar", "Lulu Mall") keeps its name before the street.
  const line1 =
    p.type === "house" || p.type === "street"
      ? [p.name && p.name !== p.street ? p.name : "", street].filter(Boolean).join(", ") || p.name || ""
      : street;
  const tail = [city, [p.state, p.postcode].filter(Boolean).join(" "), p.country].filter(Boolean);
  const head = p.type === "city" || p.type === "locality" || p.type === "district" ? "" : line1 || p.name || "";
  const label = [head, ...tail].filter(Boolean).join(", ");
  return {
    key: `${p.osm_type ?? ""}${p.osm_id ?? `${lat},${lng}`}`,
    label: label || p.name || "",
    line1,
    city: city || (p.type === "city" ? p.name ?? "" : ""),
    region: p.state ?? "",
    postcode: p.postcode ?? "",
    country: (p.countrycode ?? "").toUpperCase(),
    countryName: p.country ?? "",
    type: p.type ?? "",
    point: { lat, lng },
  };
}

/**
 * Suggest places for what someone is typing. `kind: "address"` favours street addresses (shops);
 * `kind: "area"` favours towns and neighbourhoods (classifieds only need a rough area).
 */
export async function searchPlaces(
  query: string,
  opts: { kind: "address" | "area"; near?: GeoPoint | null; lang?: string; signal?: AbortSignal },
): Promise<Place[]> {
  const q = query.trim();
  if (q.length < 3) return [];
  const params = new URLSearchParams({ q, limit: "6" });
  // Photon only has a few languages; others fall back to local names, which is what we want.
  if (opts.lang === "en") params.set("lang", "en");
  if (opts.near) {
    params.set("lat", String(opts.near.lat));
    params.set("lon", String(opts.near.lng));
  }
  if (opts.kind === "area") {
    for (const layer of ["city", "district", "locality", "county"]) params.append("layer", layer);
  }
  const res = await fetch(`${PHOTON_URL}/api/?${params}`, { signal: opts.signal });
  if (!res.ok) return [];
  const body = (await res.json()) as { features?: PhotonFeature[] };
  const seen = new Set<string>();
  return (body.features ?? []).map(toPlace).filter((p) => {
    if (!p.label || seen.has(p.label)) return false;
    seen.add(p.label);
    return true;
  });
}

/** The town for a point (after "use my location"). */
export async function placeAt(point: GeoPoint, lang?: string): Promise<Place | null> {
  const params = new URLSearchParams({ lat: String(point.lat), lon: String(point.lng), limit: "1" });
  if (lang === "en") params.set("lang", "en");
  try {
    const res = await fetch(`${PHOTON_URL}/reverse?${params}`);
    if (!res.ok) return null;
    const body = (await res.json()) as { features?: PhotonFeature[] };
    const f = body.features?.[0];
    return f ? { ...toPlace(f), point } : null;
  } catch {
    return null;
  }
}

/** The browser's location, or null if the person says no (or the phone can't tell). */
export function currentPosition(): Promise<GeoPoint | null> {
  return new Promise((resolve) => {
    if (!("geolocation" in navigator)) return resolve(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => resolve({ lat: pos.coords.latitude, lng: pos.coords.longitude }),
      () => resolve(null),
      { enableHighAccuracy: false, timeout: 10_000, maximumAge: 300_000 },
    );
  });
}

// ---------------------------------------------------------------- money

/** The currency people price things in, by country. Anything missing falls back to US dollars. */
const CURRENCY_BY_COUNTRY: Record<string, string> = {
  US: "USD", CA: "CAD", MX: "MXN", BR: "BRL", AR: "ARS", CL: "CLP", CO: "COP", PE: "PEN",
  GB: "GBP", IE: "EUR", FR: "EUR", DE: "EUR", NL: "EUR", BE: "EUR", LU: "EUR", AT: "EUR",
  IT: "EUR", ES: "EUR", PT: "EUR", FI: "EUR", GR: "EUR", SK: "EUR", SI: "EUR", EE: "EUR",
  LV: "EUR", LT: "EUR", MT: "EUR", CY: "EUR", HR: "EUR", CH: "CHF", SE: "SEK", NO: "NOK",
  DK: "DKK", PL: "PLN", CZ: "CZK", HU: "HUF", RO: "RON", TR: "TRY",
  IN: "INR", PK: "PKR", BD: "BDT", LK: "LKR", NP: "NPR",
  AE: "AED", SA: "SAR", QA: "QAR", KW: "KWD", BH: "BHD", OM: "OMR", IL: "ILS",
  SG: "SGD", MY: "MYR", TH: "THB", ID: "IDR", PH: "PHP", VN: "VND",
  CN: "CNY", HK: "HKD", TW: "TWD", JP: "JPY", KR: "KRW",
  AU: "AUD", NZ: "NZD",
  ZA: "ZAR", NG: "NGN", KE: "KES", GH: "GHS", EG: "EGP", TZ: "TZS", UG: "UGX", MU: "MUR",
};

/** Currencies offered in price pickers: the country's own first, then the common ones. */
export const COMMON_CURRENCIES = [
  "USD", "INR", "CAD", "GBP", "EUR", "AUD", "NZD", "SGD", "AED", "SAR", "QAR", "KWD", "MYR",
  "CHF", "SEK", "NOK", "DKK", "JPY", "HKD", "ZAR", "NGN", "KES",
];

export function currencyForCountry(country: string | null | undefined): string {
  return (country && CURRENCY_BY_COUNTRY[country.toUpperCase()]) || "USD";
}

export function currencyOptions(current: string, country?: string | null): string[] {
  const own = currencyForCountry(country);
  return [...new Set([current, own, ...COMMON_CURRENCIES].filter(Boolean))];
}

/** "₹ Indian rupee (INR)" for a picker. */
export function currencyLabel(code: string, locale = "en"): string {
  try {
    const name = new Intl.DisplayNames([locale], { type: "currency" }).of(code) ?? code;
    const symbol =
      new Intl.NumberFormat(locale, { style: "currency", currency: code, currencyDisplay: "narrowSymbol" })
        .formatToParts(0)
        .find((p) => p.type === "currency")?.value ?? code;
    return symbol === code ? `${name} (${code})` : `${symbol} ${name} (${code})`;
  } catch {
    return code;
  }
}

/** The currency's smallest unit: ¥ and ₩ have no cents, so 1 "cent" there is a whole yen. */
export function minorUnits(code: string): number {
  try {
    return new Intl.NumberFormat("en", { style: "currency", currency: code }).resolvedOptions()
      .maximumFractionDigits ?? 2;
  } catch {
    return 2;
  }
}

/** "India", "United States" from "IN", "US". */
export function countryName(code: string | null | undefined, locale = "en"): string {
  if (!code) return "";
  try {
    return new Intl.DisplayNames([locale], { type: "region" }).of(code.toUpperCase()) ?? code;
  } catch {
    return code;
  }
}

/** The country flag emoji for "IN" → 🇮🇳. */
export function flag(code: string | null | undefined): string {
  if (!code || !/^[A-Za-z]{2}$/.test(code)) return "";
  return String.fromCodePoint(...[...code.toUpperCase()].map((c) => 0x1f1a5 + c.charCodeAt(0)));
}

/** Every country (ISO 3166-1 alpha-2), for country pickers; names come from the browser in the viewer's language. */
export const COUNTRY_CODES = (
  "AD AE AF AG AI AL AM AO AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BW BY BZ " +
  "CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM " +
  "FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GT GU GW GY HK HN HR HT HU ID IE IL IM IN IQ IR IS IT JE JM " +
  "JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO " +
  "MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT " +
  "PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TG TH TJ TK TL TM " +
  "TN TO TR TT TV TW TZ UA UG US UY UZ VA VC VE VG VI VN VU WF WS XK YE YT ZA ZM ZW"
).split(" ");

/** Countries sorted by name in the viewer's language. */
export function countryOptions(locale = "en"): { code: string; name: string }[] {
  return COUNTRY_CODES.map((code) => ({ code, name: countryName(code, locale) })).sort((a, b) =>
    a.name.localeCompare(b.name, locale),
  );
}
