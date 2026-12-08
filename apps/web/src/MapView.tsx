import { useEffect, useRef, useState } from 'react';
import maplibre, { type StyleSpecification } from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import { Layers, Minus, Plus } from 'lucide-react';
import { CENTER, type MapRegion, type Summary } from './api';
import usaOutline from './usa-outline.json';

export type Bounds = { west: number; south: number; east: number; north: number };
type Center = { lat: number; lon: number };
type Props = {
  parks: Summary[]; selected: string | null; onSelect: (id: string) => void; center: Center;
  region: MapRegion; styleUrl: string; onBounds: (bounds: Bounds) => void;
};

function showCenter(instance: maplibre.Map, center: Center, region: MapRegion) {
  if (region === 'usa') {
    instance.fitBounds([[-125, 24.5], [-66.7, 49.5]], {
      padding: { top: 78, bottom: 40, left: 18, right: 18 }, maxZoom: 5, duration: 0,
    });
    return;
  }
  if (center.lat === CENTER.lat && center.lon === CENTER.lon) {
    const narrow = instance.getContainer().clientWidth < 520;
    instance.fitBounds([[2.3706, 48.83287], [2.38655, 48.83753]], {
      padding: narrow ? { top: 118, right: 46, bottom: 42, left: 46 } : { top: 90, right: 65, bottom: 55, left: 65 },
      maxZoom: 14.5, duration: 0,
    });
  } else {
    instance.jumpTo({ center: [center.lon, center.lat], zoom: 14.15 });
  }
}

function localStyle(region: MapRegion): StyleSpecification {
  if (region === 'usa') {
    return { version: 8, sources: { land: { type: 'geojson', data: {
      type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [usaOutline] },
    } } }, layers: [
      { id: 'background', type: 'background', paint: { 'background-color': '#151d25' } },
      { id: 'land', source: 'land', type: 'fill', paint: { 'fill-color': '#273942', 'fill-outline-color': '#5b777e' } },
    ] };
  }
  const water = [[2.362,48.8394],[2.378,48.8325],[2.385,48.8269],[2.404,48.822]];
  const roads = [
    [[2.365,48.845],[2.376,48.84],[2.3832,48.8374],[2.397,48.833]],
    [[2.369,48.843],[2.378,48.8373],[2.388,48.8337],[2.400,48.829]],
    [[2.368,48.84],[2.382,48.835],[2.390,48.831],[2.405,48.8266]],
    [[2.382,48.847],[2.3809,48.838],[2.3778,48.832],[2.373,48.824]],
    [[2.388,48.847],[2.385,48.839],[2.3827,48.834],[2.380,48.8275]],
    [[2.394,48.847],[2.389,48.838],[2.386,48.8327],[2.385,48.827]],
    [[2.397,48.844],[2.395,48.839],[2.392,48.836],[2.3928,48.832]],
    [[2.371,48.835],[2.381,48.831],[2.386,48.8282],[2.398,48.824]],
    [[2.366,48.837],[2.375,48.833],[2.378,48.829],[2.383,48.823]],
  ];
  const data = { type: 'FeatureCollection' as const, features: [
    { type: 'Feature' as const, properties: { kind: 'river' }, geometry: { type: 'LineString' as const, coordinates: water } },
    ...roads.map(coordinates => ({ type: 'Feature' as const, properties: { kind: 'road' },
      geometry: { type: 'LineString' as const, coordinates } })),
  ] };
  return { version: 8, sources: { guide: { type: 'geojson', data } }, layers: [
    { id: 'background', type: 'background', paint: { 'background-color': '#151d25' } },
    { id: 'road-outline', type: 'line', source: 'guide', filter: ['==', ['get', 'kind'], 'road'],
      paint: { 'line-color': '#202d37', 'line-width': 6 } },
    { id: 'road', type: 'line', source: 'guide', filter: ['==', ['get', 'kind'], 'road'],
      paint: { 'line-color': '#35424d', 'line-width': 2 } },
    { id: 'river', type: 'line', source: 'guide', filter: ['==', ['get', 'kind'], 'river'],
      paint: { 'line-color': '#0d303a', 'line-width': 32 } },
  ] };
}

export function MapView({ parks, selected, onSelect, center, region, styleUrl, onBounds }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<maplibre.Map | null>(null);
  const markers = useRef(new Map<string, maplibre.Marker>());
  const selectRef = useRef(onSelect);
  selectRef.current = onSelect;
  const boundsRef = useRef(onBounds);
  boundsRef.current = onBounds;
  const initialCenter = useRef(center);
  initialCenter.current = center;
  const [fallback, setFallback] = useState(styleUrl === 'offline');
  const [unavailable, setUnavailable] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!container.current) return;
    if (!maplibre.Map) return;
    let instance: maplibre.Map;
    let switched = styleUrl === 'offline';
    setFallback(switched);
    setUnavailable(false);
    try {
      instance = new maplibre.Map({
        container: container.current, style: switched ? localStyle(region) : styleUrl,
        center: [initialCenter.current.lon, initialCenter.current.lat], zoom: region === 'usa' ? 3 : 14.15,
        minZoom: region === 'usa' ? 2 : 9, maxZoom: 19, pitchWithRotate: false, dragRotate: false,
        attributionControl: { compact: true }, renderWorldCopies: false,
      });
    } catch {
      setUnavailable(true);
      return;
    }
    map.current = instance;
    const markerSet = markers.current;
    const onMove = () => {
      const b = instance.getBounds();
      boundsRef.current({ west: b.getWest(), south: b.getSouth(), east: b.getEast(), north: b.getNorth() });
    };
    let loaded = false;
    const useFallback = () => {
      if (switched) return;
      switched = true;
      setFallback(true);
      instance.setStyle(localStyle(region));
    };
    const timer = window.setTimeout(() => { if (!loaded) useFallback(); }, 4200);
    instance.on('error', () => useFallback());
    instance.on('load', () => { loaded = true; showCenter(instance, initialCenter.current, region); setReady(true); onMove(); });
    instance.on('moveend', onMove);
    const resize = new ResizeObserver(() => instance.resize());
    resize.observe(container.current);
    return () => {
      clearTimeout(timer);
      resize.disconnect();
      markerSet.clear();
      instance.remove();
      map.current = null;
    };
  }, [region, styleUrl]);

  useEffect(() => {
    const instance = map.current;
    if (!instance) return;
    const present = new Set(parks.filter(park => park.lat != null && park.lon != null).map(park => park.id));
    for (const [id, marker] of markers.current) {
      if (!present.has(id)) { marker.remove(); markers.current.delete(id); }
    }
    for (const park of parks) {
      if (park.lat == null || park.lon == null) continue;
      let marker = markers.current.get(park.id);
      if (!marker) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'map-pin';
        const symbol = document.createElement('span');
        symbol.className = 'pin-symbol';
        symbol.textContent = 'P';
        const count = document.createElement('span');
        count.className = 'pin-count';
        if (park.marker_label) {
          const label = document.createElement('span');
          label.className = 'pin-city';
          label.textContent = park.marker_label;
          button.append(label);
        }
        button.append(symbol, count);
        button.addEventListener('click', () => selectRef.current(park.id));
        marker = new maplibre.Marker({ element: button, anchor: 'bottom' }).setLngLat([park.lon, park.lat]).addTo(instance);
        markers.current.set(park.id, marker);
      }
      const button = marker.getElement();
      const uncertain = ['stale', 'unknown'].includes(park.freshness)
        || park.counts.unknown > 0 && park.counts.free + park.counts.occupied === 0;
      button.classList.toggle('selected', selected === park.id);
      button.classList.toggle('uncertain', uncertain);
      button.classList.toggle('reference', Boolean(park.location_reference));
      button.setAttribute('aria-pressed', String(selected === park.id));
      const location = park.location_reference ? ', repère indicatif à ' + park.marker_label : '';
      button.setAttribute('aria-label', park.name + location + (uncertain ? ', état inconnu' : ', ' + park.counts.free + ' places libres'));
      if (park.location_reference) button.title = park.location_reference + ' · lieu de captation non confirmé';
      button.querySelector('.pin-count')!.textContent = uncertain ? '?' : String(park.counts.free);
    }
  }, [parks, ready, selected, styleUrl]);

  useEffect(() => {
    if (map.current) showCenter(map.current, center, region);
  }, [center, region]);

  return <section className="map-frame" aria-label="Carte interactive des parkings">
    <div ref={container} className="map-base" />
    {!unavailable && <div className="map-controls">
      <button type="button" className="icon-btn" aria-label="Zoom avant sur la carte" onClick={() => map.current?.zoomIn()}><Plus size={19} /></button>
      <button type="button" className="icon-btn" aria-label="Zoom arrière sur la carte" onClick={() => map.current?.zoomOut()}><Minus size={19} /></button>
    </div>}
    <div className="map-caption"><Layers size={15} />{unavailable ? 'Carte indisponible · liste accessible'
      : region === 'usa' ? 'Repères indicatifs · Natural Earth' : fallback ? 'Fond cartographique schématique'
      : center.lat === CENTER.lat && center.lon === CENTER.lon
        ? 'Paris · quartier de Bercy' : 'Position demandée'}</div>
  </section>;
}
