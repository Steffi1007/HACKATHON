import { useEffect, useState } from 'react';

export type Occupancy = 'free' | 'occupied' | 'unknown' | 'unavailable';
export type DataMode = 'scenario' | 'video' | 'unavailable';
export type Freshness = 'simulated' | 'paused' | 'stale' | 'recent' | 'unknown';
export type MapRegion = 'paris' | 'usa';
export type ExperimentClock = {
  start_hour: number; time_s: number; duration_s: number | null; cycle: number;
  status: 'starting' | 'playing' | 'stale' | 'error';
};
export type Dimensions = { length_mm?: number | null; width_mm?: number | null; height_mm?: number | null };
export type VehicleProfile = { dimensions: Dimensions; name: string; variantId?: string };
export type Variant = Required<Dimensions> & {
  id: string; make: string; model: string; generation: string; year: number; variant: string; source: string;
};
export type Counts = Record<Occupancy, number>;
export type Summary = {
  id: string; name: string; address: string; lat: number | null; lon: number | null; is_demo: boolean;
  marker_label?: string; location_reference?: string;
  distance_m: number | null; counts: Counts; freshness: Freshness; data_mode: DataMode; compatible_count: number | null;
  duration_s: number | null;
};
export type Entry = { id: string; name: string; node: string; limits: Dimensions };
export type Space = { id: string; level: number; row: string; node: string; polygon: number[][];
  limits: Dimensions; ev: boolean; pmr: boolean; available: boolean };
export type Point = { id: string; x: number; y: number; level: number; kind: string };
export type Edge = { id: string; from: string; to: string; open: boolean; ramp: boolean };
export type Plan = {
  parking_id: string; provenance: string; version: string; entrances: Entry[]; nodes: Point[]; edges: Edge[];
  spaces: Space[]; levels: { id: number; width: number; height: number; label: string;
    aisle_y: number; surface: 'indoor' | 'outdoor'; islands: [number, number, number, number][] }[];
};
export type Observation = {
  occupancy: Occupancy; freshness: Freshness; data_mode: DataMode; probability: number | null;
  observed_at: string | null; media_time_s: number | null;
};
export type Snapshot = {
  parking_id: string; revision: number; run_id: string; data_mode: DataMode; source: string | null; freshness: Freshness;
  status: string; states: Record<string, Observation>; counts: Counts; closed_edges: string[];
  camera?: { image: string; frame_index: number; media_time_s: number } | null;
};
export type Check = { status: 'compatible' | 'incompatible' | 'unknown'; reasons: string[] };
export type Route = { space_id: string; level: number; row: string; distance_m: number; path: Point[];
  steps: { instruction: string; distance_m: number; level: number; ramp: boolean }[]; entrance_id: string };
export type Routes = {
  entry: Check; checks: Record<string, Check>; routes: Route[]; revision: number; run_id: string;
  data_mode: DataMode; margins_mm: Required<Dimensions>;
};
export type ActiveRoute = Route & { run_id: string; revision: number; data_mode: DataMode };
export type Preview = { media_time_s: number | null; loop_index: number; duration_s: number | null;
  inference_ms?: number; image: string | null; snapshot: Snapshot; speed: number;
  status: string; message: string | null; data_mode: DataMode; source: string | null; frame_index: number | null;
  clock: ExperimentClock | null };

export const OCCUPANCY: Record<Occupancy, string> = {
  free: 'Libre', occupied: 'Occupée', unknown: 'Inconnue', unavailable: 'Indisponible',
};
export const MODE: Record<DataMode, string> = {
  scenario: 'Simulation', video: 'Vidéo enregistrée', unavailable: 'Source indisponible',
};
export const FRESHNESS: Record<Freshness, string> = {
  simulated: 'État simulé', paused: 'Lecture en pause', stale: 'Données périmées',
  recent: 'Image traitée', unknown: 'Observation indisponible',
};
export const CHECK = { compatible: 'Gabarit compatible', incompatible: 'Gabarit incompatible', unknown: 'À vérifier' };
export const CENTER = { lat: 48.835, lon: 2.3818 };
export const USA_CENTER = { lat: 39.05, lon: -96.7 };

export async function api<T>(resource: string, init?: RequestInit): Promise<T> {
  const response = await fetch('/api/v1' + resource, { cache: 'no-store', ...init });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === 'string' ? body.detail : 'Le service ParkAI est indisponible.');
  }
  return response.json() as Promise<T>;
}

export function post<T>(resource: string, body: unknown, signal?: AbortSignal) {
  return api<T>(resource, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal,
  });
}

export function useQuery<T>(url: string | null, revision = 0, body?: string) {
  const [result, setResult] = useState<{ key: string; data: T }>();
  const [failure, setFailure] = useState<{ key: string; error: string }>();
  const key = (url ?? '') + (body ?? '');
  useEffect(() => {
    if (!url) return;
    const controller = new AbortController();
    const request = body === undefined ? undefined : {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body,
    };
    api<T>(url, { ...request, signal: controller.signal }).then(data => {
      if (controller.signal.aborted) return;
      setResult({ key, data });
      setFailure(undefined);
    }).catch((error: Error) => {
      if (!controller.signal.aborted) setFailure({ key, error: error.message });
    });
    return () => controller.abort();
  }, [url, revision, body, key]);
  return { data: result?.key === key ? result.data : undefined, error: failure?.key === key ? failure.error : undefined };
}

export function useLive() {
  const [refresh, setRefresh] = useState(0);
  const [connected, setConnected] = useState(true);
  const [clocks, setClocks] = useState<Partial<Record<MapRegion, ExperimentClock>>>({});
  useEffect(() => {
    let events: EventSource | undefined;
    const refreshNow = () => setRefresh(previous => previous + 1);
    const connect = () => {
      events?.close();
      const current = new EventSource('/api/v1/events');
      events = current;
      let last = '';
      current.onopen = () => { last = ''; setConnected(true); refreshNow(); };
      current.onerror = () => { setConnected(false); refreshNow(); };
      current.addEventListener('snapshot', event => {
        const data = (event as MessageEvent).data;
        if (data === last) return;
        last = data;
        const snapshot = JSON.parse(data) as { clocks?: Partial<Record<MapRegion, ExperimentClock>> };
        setClocks(snapshot.clocks ?? {});
        refreshNow();
      });
    };
    const offline = () => { events?.close(); setConnected(false); };
    connect();
    window.addEventListener('offline', offline);
    window.addEventListener('online', connect);
    const polling = window.setInterval(() => {
      if (navigator.onLine && events?.readyState !== EventSource.OPEN) refreshNow();
    }, 3500);
    return () => {
      events?.close();
      clearInterval(polling);
      window.removeEventListener('offline', offline);
      window.removeEventListener('online', connect);
    };
  }, []);
  return { refresh, connected, clocks };
}

export function virtualTime(clock: ExperimentClock) {
  const seconds = Math.floor(clock.time_s);
  return [clock.start_hour + Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
    .map(value => value.toString().padStart(2, '0')).join(':');
}

export function levelLabel(level: number) {
  return 'Niveau ' + String(level).replace('-', '−');
}

export function distanceLabel(meters: number) {
  return meters < 1000 ? meters + ' m' : (meters / 1000).toLocaleString('fr-FR', { maximumFractionDigits: 1 }) + ' km';
}
