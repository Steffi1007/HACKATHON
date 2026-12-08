import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useParams, useSearchParams } from 'react-router-dom';
import { AlertTriangle, ArrowLeft, CarFront, ChevronRight, CircleCheck, Layers, MapPin, Route as RouteIcon, Ruler, Video } from 'lucide-react';
import { PlanView } from './PlanView';
import { CHECK, FRESHNESS, MODE, OCCUPANCY, levelLabel, post, useQuery, type ActiveRoute, type Entry,
  type Plan, type Route, type Routes, type Snapshot, type VehicleProfile } from './api';

type Detail = { name: string; address: string; region: 'paris' | 'usa'; entrances: Entry[]; provenance: string;
  location_reference?: string };

export function ParkingPage(props: { profile: VehicleProfile; refresh: number }) {
  const { id } = useParams();
  return id ? <ParkingContent key={id} id={id} {...props} /> : null;
}

function ParkingContent({ id, profile, refresh }: { id: string; profile: VehicleProfile; refresh: number }) {
  const { pathname } = useLocation();
  const [params, setParams] = useSearchParams();
  const planPage = pathname.endsWith('/plan');
  const base = '/parkings/' + id;
  const [selected, setSelected] = useState<string | null>(null);
  const [level, setLevel] = useState(-1);
  const [active, setActive] = useState<ActiveRoute>();
  const [invalid, setInvalid] = useState(false);
  const [feedback, setFeedback] = useState('');
  const [confirming, setConfirming] = useState(false);
  const guidance = useRef<HTMLElement>(null);
  const invalidation = useRef<HTMLElement>(null);
  const { data: detail, error: detailError } = useQuery<Detail>(base);
  const { data: plan } = useQuery<Plan>(base + '/plan');
  const { data: snapshot, error: snapshotError } = useQuery<Snapshot>(
    base + '/states' + (planPage ? '?camera=true' : ''), refresh);
  const entry = detail?.entrances.find(item => item.id === params.get('entree')) ?? detail?.entrances[0];
  const ev = params.get('ev') === '1', pmr = params.get('pmr') === '1';
  const body = entry ? { parking_id: id, entrance_id: entry.id, vehicle: profile.dimensions, ev, pmr } : undefined;
  const { data: routes, error: routingError } = useQuery<Routes>(body ? '/recommendations' : null,
    refresh, body ? JSON.stringify(body) : undefined);
  const option = routes?.routes.find(route => route.space_id === selected);
  const alternative = invalid ? routes?.routes.find(route => route.space_id !== active?.space_id) : undefined;
  const spot = plan?.spaces.find(item => item.id === selected);
  const check = spot && routes?.checks[spot.id];
  const observed = spot && snapshot?.states[spot.id];
  const nextParams = new URLSearchParams(params);
  if (entry) nextParams.set('entree', entry.id);

  useEffect(() => {
    if (!active || invalid || !snapshot) return;
    const changed = snapshot.run_id !== active.run_id || snapshot.states[active.space_id]?.occupancy !== 'free';
    const pathClosed = routes && routes.revision >= snapshot.revision &&
      !routes.routes.some(route => route.space_id === active.space_id &&
        route.path.map(node => node.id).join('|') === active.path.map(node => node.id).join('|'));
    if (changed || pathClosed) setInvalid(true);
  }, [active, invalid, snapshot, routes]);
  useEffect(() => {
    if (invalid) invalidation.current?.scrollIntoView({ block: 'nearest' });
    else if (active) guidance.current?.scrollIntoView({ block: 'nearest' });
  }, [active, invalid]);

  function choose(id: string) {
    const picked = plan?.spaces.find(item => item.id === id);
    if (picked) setLevel(picked.level);
    setSelected(id);
    setFeedback('');
  }

  async function confirm(route: Route) {
    if (!body || !routes) return;
    setConfirming(true);
    setFeedback('');
    try {
      const verified = await post<ActiveRoute>('/routes/confirm', {
        ...body, space_id: route.space_id, run_id: routes.run_id, revision: routes.revision,
      });
      setActive(verified);
      setInvalid(false);
      choose(verified.space_id);
    } catch (error) {
      setFeedback((error as Error).message);
    } finally { setConfirming(false); }
  }

  if (detailError) return <div className="content"><p role="alert">{detailError}</p><Link className="secondary" to="/">Retour à la carte</Link></div>;
  if (!detail) return <div className="content"><p className="skeleton" role="status">Chargement du parking…</p></div>;
  const snapshotCounts = snapshot?.counts;
  const best = routes?.routes[0];

  return <div className="content parking-content">
    <Link className="back" to={planPage ? base + '?' + nextParams : '/'}><ArrowLeft size={17} />{planPage ? 'Fiche du parking' : 'Retour à la carte'}</Link>
    <div className="page-title">
      <div>
        <div className="kicker"><MapPin size={14} /> {detail.region === 'usa' ? 'PARKING À L’ÉTUDE' : 'PARKING DE DÉMONSTRATION'}</div>
        <h1>{planPage ? 'Plan du parking' : detail.name}</h1>
        <p>{planPage ? [detail.name, entry?.name].filter(Boolean).join(' · ')
          : detail.region === 'paris' ? detail.address + ' · Paris' : detail.address}</p>
        {!planPage && detail.location_reference && <p className="muted">
          {detail.location_reference} · lieu de captation non confirmé
        </p>}
      </div>
      {snapshot && <span className="badge mode"><ActivityMark video={snapshot.data_mode === 'video'} />{MODE[snapshot.data_mode]}</span>}
    </div>
    {(snapshotError || routingError) && <div className="message warning" role="alert">{snapshotError ?? routingError}</div>}
    {!planPage ? <div className="parking-grid">
      <section className="panel availability">
        <h2>Disponibilité</h2>
        <p className="muted">{snapshot ? FRESHNESS[snapshot.freshness] : 'Lecture des états…'}</p>
        <div className="count-grid">
          <div className="free"><strong>{snapshotCounts?.free ?? '—'}</strong><span>Libres observées</span></div>
          <div><strong>{snapshotCounts?.occupied ?? '—'}</strong><span>Occupées</span></div>
          <div><strong>{snapshotCounts?.unknown ?? '—'}</strong><span>Inconnues</span></div>
        </div>
        <div className="detail-meta"><CarFront size={21} /><div><strong>{profile.name || 'Aucun véhicule renseigné'}</strong>
          <p>{profile.name ? (routes?.routes.length ?? '—') + ' places libres compatibles' : 'Renseignez le gabarit pour obtenir une place.'}</p></div>
          <Link className="text-button" to="/vehicule" state={{ returnTo: base + '?' + nextParams }}>Modifier</Link></div>
      </section>
      <section className="panel entry-panel"><h2>Entrée automobile</h2>
        {!entry && <p>Les entrées et les voies restent à confirmer pour ce site.</p>}
        <div className="entry-list">
          {detail.entrances.map(item => <button key={item.id} type="button" className={'entry' + (entry?.id === item.id ? ' chosen' : '')}
            aria-pressed={entry?.id === item.id} onClick={() => {
              const next = new URLSearchParams(params); next.set('entree', item.id); setParams(next);
              setActive(undefined); setInvalid(false); setSelected(null);
            }}>
            <MapPin size={20} /><span><strong>{item.name}</strong><small>Hauteur {item.limits.height_mm ? (item.limits.height_mm / 1000).toLocaleString('fr-FR') + ' m' : 'à vérifier'}</small></span>
            {entry?.id === item.id && <CircleCheck size={19} />}
          </button>)}
        </div>
        {routes && <div className={'compatibility ' + routes.entry.status}>{CHECK[routes.entry.status]}
          {routes.entry.reasons.map(reason => <div key={reason}>{reason}</div>)}</div>}
        <Link className="primary full" to={base + '/plan?' + nextParams}>
          {entry ? 'Trouver une place' : 'Voir le plan'} <ChevronRight size={19} /></Link>
      </section>
    </div> : plan ? <div className="parking-grid plan-layout">
      <PlanView plan={plan} snapshot={snapshot} entry={entry?.id} level={level} onLevel={setLevel}
        selected={selected} onSelect={choose} checks={routes?.checks} route={!invalid ? active ?? option : undefined} />
      <div className="plan-side">
        {snapshot?.data_mode === 'video' &&
          <ParkingCamera snapshot={snapshot} parkingName={detail.name} selected={selected} disconnected={Boolean(snapshotError)} />}
        {invalid && <section ref={invalidation} className="panel invalid" role="alert">
          <AlertTriangle size={22} />
          <h2>Le guidage a été interrompu</h2>
          <p>La place {active?.space_id} ou son accès est devenu indisponible.</p>
          {alternative ? <button className="primary full" type="button" disabled={confirming}
            onClick={() => confirm(alternative)}>Confirmer l’alternative {alternative.space_id}</button>
            : <p>Aucune alternative compatible pour cette entrée.</p>}
        </section>}
        {active && !invalid ? <section ref={guidance} className="panel active-route" aria-label="Guidage actif">
          <div className="kicker"><RouteIcon size={16} /> GUIDAGE ACTIF</div>
          <h2>Place {active.space_id}</h2><p>{levelLabel(active.level)} · Rangée {active.row}</p>
          <strong className="route-distance">{active.distance_m} m <small>sur le plan</small></strong>
          <ol>{active.steps.map((step, index) => <li key={index}>
            <span>{step.instruction}</span><small>{step.distance_m} m</small>
          </li>)}</ol>
          <button className="secondary full" type="button" onClick={() => { setActive(undefined); setInvalid(false); }}>Terminer le guidage</button>
        </section> : !invalid && entry && <section className="panel recommendation">
          <div className="kicker"><Layers size={15} /> CHOISIR UNE PLACE</div>
          <h2>{best ? 'Place recommandée' : 'Disponibilité des places'}</h2>
          <p>{best ? 'Le trajet compatible le plus court depuis ' + entry?.name.toLowerCase() + '.'
            : !routes ? 'Calcul du gabarit et des trajets…' : !profile.name ? 'Renseignez votre véhicule pour confirmer la compatibilité.'
              : 'Aucune place libre compatible depuis cette entrée.'}</p>
          {best && <button className="secondary full recommendation-button" type="button" onClick={() => choose(best.space_id)}>
            <strong>Place {best.space_id}</strong><span>{best.distance_m} m</span><ChevronRight size={17} /></button>}
          {!profile.name && <Link className="secondary full" to="/vehicule" state={{ returnTo: base + '/plan?' + nextParams }}>Renseigner mon véhicule</Link>}
        </section>}
        {!entry && !spot && <section className="panel">
          <h2>Occupation des places</h2><p>Sélectionne une place pour consulter son dernier état.</p>
        </section>}
        {spot && <section className="panel space-detail">
          <div className="space-heading"><h2>Place {spot.id}</h2>
            <span className={'badge ' + (observed?.occupancy ?? 'unknown')}>{OCCUPANCY[observed?.occupancy ?? 'unknown']}</span></div>
          <p>{levelLabel(spot.level)} · Rangée {spot.row}{spot.ev && ' · Recharge'}{spot.pmr && ' · PMR'}</p>
          <p className="detail-dim"><Ruler size={17} />{spot.limits.length_mm && spot.limits.width_mm
            ? spot.limits.length_mm + ' × ' + spot.limits.width_mm + ' mm'
            : 'Dimensions à relever'}
            {spot.limits.height_mm ? ' · hauteur ' + spot.limits.height_mm + ' mm' : entry ? ' · hauteur inconnue' : ''}</p>
          {observed && <p className="muted">{FRESHNESS[observed.freshness]}
            {observed.media_time_s != null && ' · ' + observed.media_time_s.toFixed(2) + ' s dans la vidéo'}</p>}
          {check && <div className={'compatibility ' + check.status}>{CHECK[check.status]}{check.reasons.map(reason => <div key={reason}>{reason}</div>)}</div>}
          {entry && (!active || active.space_id !== spot.id || invalid) && <button type="button" className="primary full"
            disabled={!option || confirming} onClick={() => { if (option) void confirm(option); }}>Choisir cette place</button>}
          {entry && !option && <p className="muted">La confirmation requiert une place libre et un trajet compatible.</p>}
        </section>}
        {feedback && <div className="message warning" role="alert">{feedback}</div>}
      </div>
    </div> : <p className="skeleton" role="status">Chargement du plan…</p>}
  </div>;
}

const CAMERA_MARKS = { free: 'L', occupied: 'O', unknown: '?', unavailable: 'X' } as const;

function ParkingCamera({ snapshot, parkingName, selected, disconnected }: {
  snapshot: Snapshot; parkingName: string; selected: string | null; disconnected: boolean;
}) {
  const { freshness, status } = snapshot;
  const camera = disconnected ? null : snapshot.camera;
  const selectedState = selected ? snapshot.states[selected] : undefined;
  return <section className="panel parking-camera" aria-label="Vidéo annotée du parking">
    <header className="camera-heading">
      <div>
        <h2>Vidéo annotée</h2>
        <p>Clip analysé au fil de la lecture</p>
      </div>
      {selected && selectedState && <span className={'badge ' + selectedState.occupancy}>
        {selected} · {OCCUPANCY[selectedState.occupancy]}
      </span>}
    </header>
    <div className="video-frame">
      {camera ? <img src={'data:image/jpeg;base64,' + camera.image} alt={'Image annotée de ' + parkingName}
        data-frame={camera.frame_index} />
        : <div><Video size={24} aria-hidden="true" /><p>{disconnected ? 'Aperçu en attente de reconnexion'
          : status === 'starting' ? 'En attente de la première image' : FRESHNESS[freshness]}</p></div>}
    </div>
    {camera && <div className="player-meta">
      <span>{camera.media_time_s.toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} s dans le clip</span>
      <span>{FRESHNESS[freshness]}</span>
    </div>}
    <div className="camera-legend" aria-label="Légende des annotations">
      {Object.entries(CAMERA_MARKS).map(([state, mark]) => <span key={state} className={'camera-mark ' + state}>
        <strong>{mark}</strong> {OCCUPANCY[state as keyof typeof CAMERA_MARKS]}
      </span>)}
    </div>
  </section>;
}

function ActivityMark({ video }: { video: boolean }) {
  return <span className={'status-dot ' + (video ? 'free' : 'unknown')} />;
}
