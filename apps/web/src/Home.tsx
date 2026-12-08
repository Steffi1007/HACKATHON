import { lazy, Suspense, useState } from 'react';
import { Link } from 'react-router-dom';
import { Accessibility, CarFront, ChevronRight, Crosshair, Globe2, LocateFixed, MapPin, Search, Zap } from 'lucide-react';
import { CENTER, USA_CENTER, FRESHNESS, MODE, distanceLabel, type MapRegion, type Summary, type VehicleProfile, useQuery } from './api';
import type { Bounds } from './MapView';
const MapView = lazy(() => import('./MapView').then(module => ({ default: module.MapView })));

const FILTERS = [
  { key: 'compatible', label: 'Mon gabarit', icon: CarFront },
  { key: 'ev', label: 'Recharge', icon: Zap },
  { key: 'pmr', label: 'PMR', icon: Accessibility },
] as const;

export function Home({ profile, refresh, region, onSwitchRegion }: {
  profile: VehicleProfile; refresh: number; region: MapRegion; onSwitchRegion: () => void;
}) {
  const usa = region === 'usa';
  const defaultCenter = usa ? USA_CENTER : CENTER;
  const [query, setQuery] = useState('');
  const [filters, setFilters] = useState({ compatible: false, ev: false, pmr: false });
  const [center, setCenter] = useState(defaultCenter);
  const [realLocation, setRealLocation] = useState(false);
  const [locationMessage, setLocationMessage] = useState('');
  const [locating, setLocating] = useState(false);
  const [bounds, setBounds] = useState<Bounds>();
  const [selected, setSelected] = useState(usa ? 'us-supercircuits' : 'bercy');
  const [expanded, setExpanded] = useState(true);
  const params = new URLSearchParams({ region, q: query, lat: String(center.lat), lon: String(center.lon) });
  for (const [key, value] of Object.entries(filters)) if (value) params.set(key, 'true');
  for (const [key, value] of Object.entries(profile.dimensions)) if (value) params.set(key, String(value));
  if (realLocation) params.set('radius_m', '2000');
  const { data: health, error: healthError } = useQuery<{ map_style: string }>('/health', refresh > 0 ? 1 : 0);
  const { data, error } = useQuery<Summary[]>('/parkings?' + params, refresh);
  const visible = (data ?? []).filter(park => !bounds || park.lat == null || park.lon == null || (park.lat >= bounds.south && park.lat <= bounds.north
    && park.lon >= bounds.west && park.lon <= bounds.east));
  const current = visible.find(item => item.id === selected) ?? visible[0];
  const parkingLink = current ? '/parkings/' + current.id + '?ev=' + Number(filters.ev) + '&pmr=' + Number(filters.pmr) : '';

  function clearLocation() {
    setCenter({ ...defaultCenter });
    setBounds(undefined);
    setRealLocation(false);
    setLocationMessage('');
  }
  function locate() {
    if (!navigator.geolocation || !window.isSecureContext) {
      setLocationMessage('La localisation nécessite une page sécurisée. Vous pouvez explorer la zone de démo.');
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(position => {
      setLocating(false);
      setBounds(undefined);
      setLocationMessage('');
      setRealLocation(true);
      setCenter({ lat: position.coords.latitude, lon: position.coords.longitude });
    }, () => {
      setLocating(false);
      setLocationMessage('Position indisponible. La zone de démonstration reste accessible.');
    }, { timeout: 8000, maximumAge: 30000 });
  }

  return <div className="home">
    <section className="home-intro">
      <div>
        <div className="kicker"><MapPin size={14} /> {usa ? 'ÉTATS-UNIS · SITES D’ÉTUDE' : 'PARIS · ZONE DE DÉMONSTRATION'}</div>
        <h1>{usa ? 'Parkings à l’étude' : 'Trouvez votre place.'}</h1>
      </div>
      <div className="map-actions">
        {!usa && <button type="button" className="secondary locate-btn" disabled={locating} onClick={locate}><Crosshair size={19} />
          {locating ? 'Localisation…' : 'Autour de moi'}</button>}
        <button type="button" className="secondary map-switch" onClick={onSwitchRegion}><Globe2 size={18} />
          {usa ? 'Carte Paris' : 'Carte États-Unis'}</button>
      </div>
    </section>
    {!!locationMessage && <div role="status" className="message">{locationMessage}
      <button type="button" className="text-button" onClick={clearLocation}>Ouvrir la zone de démo</button></div>}
    <div className="explorer">
      <div className="map-column">
        <div className="map-search">
          <label className="search-field"><Search size={20} /><input type="search" aria-label="Rechercher un parking"
            placeholder="Rechercher un parking" value={query} onChange={event => setQuery(event.target.value)} /></label>
          {!usa && <div className="filters" aria-label="Filtres">
            {FILTERS.map(({ key, label, icon: Icon }) => <button key={key} type="button" className="chip"
              aria-pressed={filters[key]} onClick={() => setFilters({ ...filters, [key]: !filters[key] })}>
              <Icon size={16} />{label}</button>)}
          </div>}
        </div>
        <Suspense fallback={<div className="map-frame" aria-label="Chargement de la carte" />}>
          {health || healthError ? <MapView parks={data ?? []} selected={current?.id ?? null}
            onSelect={id => { setSelected(id); setExpanded(true); }}
            center={center} region={region} onBounds={setBounds} styleUrl={usa ? 'offline' : health?.map_style ?? 'offline'} />
            : <div className="map-frame" aria-label="Chargement de la carte" />}
        </Suspense>
      </div>
      <section className="results-panel" aria-label="Parkings visibles">
        <button type="button" className="sheet-heading" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
            <span><span className="sheet-grip" /><strong>{usa ? 'Parkings étudiés' : 'Parkings visibles'}</strong></span>
          <small>{visible.length}</small><ChevronRight size={17} className={expanded ? 'chevron-open' : ''} />
        </button>
        {expanded && <div className="results-body">
          {error && <div className="message warning" role="alert">{error}</div>}
          {!data && !error && <div className="skeleton" role="status">Chargement des parkings…</div>}
          {data && !current && <div className="empty">
            <LocateFixed size={25} /><h2>Aucun parking dans cette vue</h2>
            <p>{filters.compatible && !profile.name ? 'Renseignez votre véhicule pour filtrer les places compatibles.'
              : 'Élargissez la carte ou modifiez vos filtres.'}</p>
            {filters.compatible && !profile.name && <Link className="secondary" to="/vehicule">Ajouter un véhicule</Link>}
            <button type="button" className="text-button" onClick={() => {
              setQuery(''); setFilters({ compatible: false, ev: false, pmr: false }); clearLocation();
            }}>Ouvrir la zone de démo</button>
          </div>}
          {current && <>
            <article className="selected-park">
              <div className="selected-park-top"><span className="parking-icon">P</span>
                <div><h2>{current.name}</h2><p>{current.address}{current.location_reference && ' · repère indicatif'}</p></div>
                <span className="badge mode">{MODE[current.data_mode]}</span>
              </div>
              <div className="selected-stats">
                <div><strong>{current.counts.free}</strong><span>places libres<br />sur {current.counts.free + current.counts.occupied} observées</span></div>
                {current.distance_m != null && <div><strong>{distanceLabel(current.distance_m)}</strong><span>à vol d’oiseau</span></div>}
              </div>
              <div className="availability-note">{FRESHNESS[current.freshness]}
                {usa && current.duration_s != null && ' · Clip de ' + current.duration_s.toLocaleString('fr-FR') + ' s'}
                {current.compatible_count !== null && ' · ' + current.compatible_count + ' libres compatibles'}</div>
              <Link className="primary full" to={parkingLink}>Voir les places <ChevronRight size={19} /></Link>
            </article>
            {visible.filter(park => park.id !== current.id).map(park => <button type="button" className="other-park"
              key={park.id} onClick={() => setSelected(park.id)}>
              <span className="small-parking">P</span><span><strong>{park.name}</strong><small>{park.address}</small></span>
              <span className="other-count">{park.freshness === 'unknown' || park.freshness === 'stale' ? '—' : park.counts.free}</span>
              <ChevronRight size={15} />
            </button>)}
          </>}
        </div>}
      </section>
    </div>
  </div>;
}
