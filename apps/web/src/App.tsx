import { useEffect, useState } from 'react';
import { Link, NavLink, Route, Routes, useLocation } from 'react-router-dom';
import { Activity, CarFront, Clock3, Map, SquareParking } from 'lucide-react';
import { useLive, useQuery, virtualTime, type ExperimentClock, type MapRegion, type VehicleProfile } from './api';
import { Home } from './Home';
import { ParkingPage } from './ParkingPage';
import { DemoPage, VehiclePage } from './Settings';

const EMPTY: VehicleProfile = { dimensions: {}, name: '' };
const PROFILE_KEY = 'parkai.vehicle.v1';

function storedProfile() {
  try {
    const stored = JSON.parse(localStorage.getItem(PROFILE_KEY) ?? 'null');
    return stored?.version === 1 && stored.profile?.dimensions ? stored.profile as VehicleProfile : EMPTY;
  } catch {
    return EMPTY;
  }
}

export function App() {
  const { pathname } = useLocation();
  const [profile, setProfile] = useState(storedProfile);
  const [region, setRegion] = useState<MapRegion>('paris');
  const live = useLive();
  const { data: fallback } = useQuery<{ clocks: Partial<Record<MapRegion, ExperimentClock>> }>(
    live.connected ? null : '/health', live.refresh);
  const activeRegion = pathname.startsWith('/parkings/us-') ? 'usa' : pathname.startsWith('/parkings/') ? 'paris' : region;
  const clock = (fallback ? fallback.clocks : live.clocks)?.[activeRegion];
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  function save(next: VehicleProfile) {
    setProfile(next);
    try { localStorage.setItem(PROFILE_KEY, JSON.stringify({ version: 1, profile: next })); } catch { /* session only */ }
  }
  return <div className="app-shell">
    <header className="site-header">
      <Link to="/" className="brand" aria-label="ParkAI, accueil"><span><SquareParking size={24} strokeWidth={2.2} /></span>Park<span className="word-accent">AI</span></Link>
      <nav aria-label="Navigation principale">
        <NavLink to="/" end><Map size={17} /> <span>Explorer</span></NavLink>
        <NavLink to="/vehicule"><CarFront size={17} /> <span>Mon véhicule</span></NavLink>
        <NavLink to="/demo"><Activity size={17} /> <span>Démo</span></NavLink>
      </nav>
      <Link to="/vehicule" className="header-vehicle"><CarFront size={18} /><span>{profile.name || 'Ajouter un véhicule'}</span></Link>
    </header>
    {clock && <div className="experiment-clock" aria-label="Horloge de la simulation">
      <Clock3 size={16} aria-hidden="true" />
      <span>Heure simulée</span><time>{virtualTime(clock)}</time>
      <span>{clock.status === 'playing' ? 'Cycle ' + clock.cycle : clock.status === 'starting'
        ? 'Démarrage…' : 'Données vidéo indisponibles'}</span>
    </div>}
    {!live.connected && <div className="connection" role="status">Reconnexion à ParkAI en cours…</div>}
    <main key={pathname.startsWith('/parkings') ? 'parking' : pathname}>
      <Routes>
        <Route path="/" element={<Home key={region} profile={profile} refresh={live.refresh} region={region}
          onSwitchRegion={() => setRegion(current => current === 'paris' ? 'usa' : 'paris')} />} />
        <Route path="/vehicule" element={<VehiclePage profile={profile} save={save} />} />
        <Route path="/parkings/:id/*" element={<ParkingPage profile={profile} refresh={live.refresh} />} />
        <Route path="/demo" element={<DemoPage key={region} refresh={live.refresh} region={region} experimental={Boolean(clock)} />} />
        <Route path="*" element={<div className="content"><h1>Page introuvable</h1><Link to="/">Revenir à la carte</Link></div>} />
      </Routes>
    </main>
  </div>;
}
