/**
 * MapLibre GL (open-source map renderer) with free OpenStreetMap-based tiles from OpenFreeMap:
 * no account, no key, no per-view bill. Loaded from a CDN on the map pages only, so the rest of
 * the site doesn't carry its ~800 KB.
 */

const VERSION = "4.7.1";
const BASE = `https://cdn.jsdelivr.net/npm/maplibre-gl@${VERSION}/dist`;
export const MAP_STYLE = "https://tiles.openfreemap.org/styles/liberty";

export interface LngLatBounds {
  getWest(): number;
  getSouth(): number;
  getEast(): number;
  getNorth(): number;
}

export interface MapInstance {
  on(event: "moveend" | "load", fn: () => void): void;
  getBounds(): LngLatBounds;
  getZoom(): number;
  flyTo(opts: { center: [number, number]; zoom?: number }): void;
  addControl(control: unknown, position?: string): void;
  resize(): void;
  remove(): void;
}

export interface MarkerInstance {
  setLngLat(lngLat: [number, number]): MarkerInstance;
  setPopup(popup: PopupInstance): MarkerInstance;
  addTo(map: MapInstance): MarkerInstance;
  togglePopup(): MarkerInstance;
  remove(): void;
}

export interface PopupInstance {
  setDOMContent(node: Node): PopupInstance;
}

export interface MapLibre {
  Map: new (opts: {
    container: HTMLElement;
    style: string;
    center: [number, number];
    zoom: number;
    attributionControl?: { compact: boolean };
    cooperativeGestures?: boolean;
  }) => MapInstance;
  Marker: new (opts: { element: HTMLElement; anchor?: string }) => MarkerInstance;
  Popup: new (opts: { offset?: number; closeButton?: boolean; maxWidth?: string }) => PopupInstance;
  NavigationControl: new (opts?: { showCompass?: boolean }) => unknown;
  GeolocateControl: new (opts?: object) => unknown;
}

declare global {
  interface Window {
    maplibregl?: MapLibre;
  }
}

let loading: Promise<MapLibre> | null = null;

export function loadMapLibre(): Promise<MapLibre> {
  if (window.maplibregl) return Promise.resolve(window.maplibregl);
  loading ??= new Promise<MapLibre>((resolve, reject) => {
    const css = document.createElement("link");
    css.rel = "stylesheet";
    css.href = `${BASE}/maplibre-gl.css`;
    document.head.appendChild(css);
    const script = document.createElement("script");
    script.src = `${BASE}/maplibre-gl.js`;
    script.async = true;
    script.onload = () => (window.maplibregl ? resolve(window.maplibregl) : reject(new Error("maplibre missing")));
    script.onerror = () => {
      loading = null;
      reject(new Error("maplibre failed to load"));
    };
    document.head.appendChild(script);
  });
  return loading;
}
