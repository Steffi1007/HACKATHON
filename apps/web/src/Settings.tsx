import { useState, type FormEvent } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Activity, ArrowLeft, CarFront, ChevronRight, CircleAlert, Film, MapPin, Pause, Play, RotateCcw, Ruler } from 'lucide-react';
import { FRESHNESS, MODE, OCCUPANCY, post, useQuery, type Dimensions, type Plan, type Preview, type Variant, type VehicleProfile } from './api';
import { PlanView } from './PlanView';

const DIMENSIONS = [
  { key: 'length_mm', label: 'Longueur', example: '4 100' },
  { key: 'width_mm', label: 'Largeur', example: '1 780' },
  { key: 'height_mm', label: 'Hauteur', example: '1 500' },
] as const;

export function VehiclePage({ profile, save }: { profile: VehicleProfile; save: (profile: VehicleProfile) => void }) {
  const { data: variants, error } = useQuery<Variant[]>('/vehicles/variants');
  const { state } = useLocation();
  const navigate = useNavigate();
  const target = typeof state?.returnTo === 'string' && state.returnTo.startsWith('/parkings/') ? state.returnTo : '/';
  const [mode, setMode] = useState<'catalogue' | 'manuel'>(profile.name && !profile.variantId ? 'manuel' : 'catalogue');
  const [selection, setSelection] = useState({ make: '', model: '', generation: '', variant: '' });
  const [manual, setManual] = useState<Dimensions>(profile.dimensions);
  const makes = [...new Set(variants?.map(row => row.make))].sort();
  const models = [...new Set(variants?.filter(row => row.make === selection.make).map(row => row.model))].sort();
  const candidates = variants?.filter(row => row.make === selection.make && row.model === selection.model) ?? [];
  const generations = [...new Set(candidates.map(row => row.generation))];
  const available = candidates.filter(row => row.generation === selection.generation);
  const selected = available.find(row => row.id === selection.variant);
  const current = variants?.find(row => row.id === profile.variantId);
  const shown = mode === 'manuel' ? manual : (selected ?? current);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (mode === 'manuel') {
      save({ dimensions: manual, name: 'Mon véhicule' });
    } else {
      const variant = selected ?? current;
      if (!variant) return;
      const { length_mm, width_mm, height_mm } = variant;
      save({ dimensions: { length_mm, width_mm, height_mm }, name: variant.make + ' ' + variant.model, variantId: variant.id });
    }
    navigate(target);
  }

  return <div className="content settings-content">
    <Link className="back" to={target}><ArrowLeft size={17} />Retour au parcours</Link>
    <div className="page-title"><div><div className="kicker"><CarFront size={15} /> GABARIT</div>
      <h1>Mon véhicule</h1><p>Vérifiez les places et les accès selon les dimensions de votre voiture.</p></div></div>
    <div className="parking-grid settings-grid">
      <form className="panel vehicle-form" onSubmit={submit}>
        <h2>Dimensions du véhicule</h2>
        <div className="segmented" aria-label="Mode de saisie">
          <button type="button" aria-pressed={mode === 'catalogue'} onClick={() => setMode('catalogue')}>Catalogue</button>
          <button type="button" aria-pressed={mode === 'manuel'} onClick={() => setMode('manuel')}>Saisie manuelle</button>
        </div>
        {mode === 'catalogue' ? <>
          {error && <p className="message warning" role="alert">{error} Utilisez la saisie manuelle.</p>}
          <label>Marque<select aria-label="Marque" value={selection.make} onChange={event => setSelection({
            make: event.target.value, model: '', generation: '', variant: '',
          })}><option value="">Choisir une marque</option>{makes.map(make => <option key={make}>{make}</option>)}</select></label>
          <label>Modèle<select aria-label="Modèle" value={selection.model} disabled={!selection.make} onChange={event => setSelection({
            ...selection, model: event.target.value, generation: '', variant: '',
          })}><option value="">Choisir un modèle</option>{models.map(model => <option key={model}>{model}</option>)}</select></label>
          <label>Génération / année<select aria-label="Génération / année" value={selection.generation} disabled={!selection.model}
            onChange={event => setSelection({ ...selection, generation: event.target.value, variant: '' })}>
            <option value="">Choisir une génération</option>{generations.map(generation => <option key={generation}>{generation}</option>)}</select></label>
          <label>Variante<select aria-label="Variante" value={selection.variant} disabled={!selection.generation}
            onChange={event => setSelection({ ...selection, variant: event.target.value })}>
            <option value="">Choisir une variante</option>{available.map(variant =>
              <option key={variant.id} value={variant.id}>{variant.variant}</option>)}</select></label>
        </> : DIMENSIONS.map(({ key, label, example }) => <label key={key}>{label} (mm)
          <input type="number" min={600} max={15000} step={1} placeholder={example} inputMode="numeric"
            value={manual[key] ?? ''} onChange={event => setManual({ ...manual, [key]: event.target.value ? Number(event.target.value) : null })} />
        </label>)}
        <button type="submit" className="primary full" disabled={mode === 'catalogue' && !selected && (!current || !!selection.make)}>
          Enregistrer le véhicule <ChevronRight size={18} /></button>
      </form>
      <section className="panel vehicle-summary"><span className="parking-icon"><CarFront size={24} /></span>
        <h2>{mode === 'manuel' ? 'Gabarit saisi' : selected || current ? (selected ?? current)!.make + ' ' + (selected ?? current)!.model : 'Gabarit à renseigner'}</h2>
        <dl>{DIMENSIONS.map(({ key, label }) => <div key={key}><dt>{label}</dt><dd>{shown?.[key]
          ? shown[key].toLocaleString('fr-FR') + ' mm' : 'À vérifier'}</dd></div>)}</dl>
        {mode === 'catalogue' && (selected ?? current) && <p className="muted">Catalogue v1.0.3. Inclusion des rétroviseurs non renseignée.</p>}
        <p className="muted"><Ruler size={16} /> Pensez aux rétroviseurs, au coffre de toit et aux accessoires qui modifient le gabarit.</p>
        {profile.name && <button className="text-button" type="button" onClick={() => { save({ name: '', dimensions: {} }); navigate(target); }}>Effacer le profil</button>}
      </section>
    </div>
  </div>;
}

const CASES = [
  ['initial', 'Places disponibles'], ['occupied', 'Place A01 occupée'], ['closed', 'Voie fermée'],
  ['full', 'Parking complet'], ['outage', 'Source inconnue'],
];

export function DemoPage({ refresh, experimental, region }: { refresh: number; experimental: boolean; region: 'paris' | 'usa' }) {
  const { data: sources } = useQuery<{ controls: boolean; sources: {
    id: string; name: string; parking_id: string; region?: 'paris' | 'usa';
  }[] }>('/demo/sources');
  const [localRefresh, setLocalRefresh] = useState(0);
  const [observedSource, setObservedSource] = useState(region === 'usa' ? 'US1' : 'A');
  const previewUrl = experimental ? '/demo/preview?source=' + observedSource : '/demo/preview';
  const { data: playback, error } = useQuery<Preview>(previewUrl, refresh + localRefresh);
  const [feedback, setFeedback] = useState('');
  const [seeking, setSeeking] = useState<number | null>(null);
  const [sending, setSending] = useState(false);
  const [picked, setPicked] = useState<string | null>(null);
  const [level, setLevel] = useState(-1);
  const source = sources?.sources.find(item => item.id === playback?.source);
  const parkingUrl = playback ? '/parkings/' + playback.snapshot.parking_id + '/plan' : null;
  const { data: plan } = useQuery<Plan>(parkingUrl);
  const controls = sources?.controls ?? false;

  async function send(action: string, extra?: Record<string, unknown>) {
    setSending(true);
    setFeedback('');
    try { await post('/demo/playback', { action, ...extra }); setLocalRefresh(count => count + 1); }
    catch (error) { setFeedback((error as Error).message); }
    finally { setSending(false); }
  }

  return <div className="content demo-content">
    <Link className="back" to="/"><ArrowLeft size={17} />Retour à la carte</Link>
    <div className="page-title"><div><div className="kicker"><Activity size={15} /> DIAGNOSTIC</div>
      <h1>Démo ParkAI</h1><p>{experimental ? 'Les clips sont analysés au fil de la lecture.' : 'Rejouez un clip analysé ou un scénario reproductible.'}</p></div>
      {playback && <span className="badge mode">{MODE[playback.data_mode]}</span>}</div>
    <div className="parking-grid demo-grid">
      <section className="panel player">
        <div className="video-frame">
          {playback?.image ? <img src={'data:image/jpeg;base64,' + playback.image} alt={'Image annotée de la source ' + playback.source} />
            : <div><Film size={34} /><p>{playback?.data_mode === 'video'
              ? (playback.message ?? (controls ? 'Aperçu en attente' : 'Aperçu disponible sur le PC hôte'))
              : playback ? 'Mode scénario' : 'Chargement…'}</p></div>}
        </div>
        <div className="player-meta">
          <span>{source?.name ?? 'Scénario de stationnement'}</span>
          <span>{playback ? FRESHNESS[playback.snapshot.freshness] : 'Chargement'}{playback?.loop_index ? ' · Boucle ' + playback.loop_index : ''}</span>
        </div>
        {experimental && playback?.media_time_s != null &&
          <p className="muted">{playback.media_time_s.toFixed(2)} s dans le clip · image {playback.frame_index}</p>}
        {!experimental && playback?.data_mode === 'video' && <>
          <label className="seek">Temps de lecture
            <input type="range" min={0} max={playback.duration_s ?? 0} step={.5}
              disabled={!controls || !playback.duration_s} value={seeking ?? playback.media_time_s ?? 0}
              onChange={event => setSeeking(Number(event.target.value))} />
            <span>{(seeking ?? playback.media_time_s ?? 0).toFixed(2)} s</span>
            <button type="button" className="secondary" disabled={!controls || seeking === null || sending}
              onClick={async () => { if (seeking !== null) await send('seek', { time_s: seeking }); setSeeking(null); }}>Aller</button>
          </label>
          <div className="player-controls">
            <button type="button" className="secondary" disabled={!controls || sending}
              onClick={() => send(playback.status === 'playing' ? 'pause' : 'play')}>
              {playback.status === 'playing' ? <><Pause size={17} /> Pause</> : <><Play size={17} /> Lecture</>}</button>
            <button type="button" className="secondary" disabled={!controls || sending}
              onClick={() => send('restart')}><RotateCcw size={17} /> Redémarrer</button>
            <label>Vitesse<select value={playback.speed} disabled={!controls || sending}
              onChange={event => send('speed', { speed: Number(event.target.value) })}>
              {[.5, 1, 2, 4].map(speed => <option key={speed} value={speed}>{speed.toLocaleString('fr-FR')}×</option>)}</select></label>
          </div>
          {playback.inference_ms != null && <p className="muted">Image {playback.frame_index} · inférence {playback.inference_ms.toLocaleString('fr-FR')} ms</p>}
        </>}
      </section>
      <div className="plan-side">
        <section className="panel"><h2>Source et commandes</h2>
          {!controls && <p className="message"><CircleAlert size={17} /> Commandes réservées à la démonstration locale.</p>}
          <div className="demo-actions">
            {controls && <button type="button" className="secondary" disabled={sending} onClick={() => send('experiment')}>
              {experimental ? 'Relancer à 09:00' : 'Relecture expérimentale'}</button>}
            {controls && <button type="button" className="secondary" disabled={sending} onClick={() => send('scenario')}>Mode scénario</button>}
            {sources?.sources.filter(item => (item.region ?? 'paris') === region).map(item => <button key={item.id} type="button" className="secondary"
              disabled={!experimental && (!controls || sending)} aria-pressed={experimental ? observedSource === item.id : undefined}
              onClick={() => {
                setSeeking(null); setPicked(null); setLevel(-1);
                if (experimental) setObservedSource(item.id);
                else void send('source', { source: item.id });
              }}>{item.name}</button>)}
            {!experimental && playback?.data_mode === 'video' && <button type="button" className="secondary" disabled={!controls || sending}
              onClick={() => send('fail')}>Simuler une panne</button>}
          </div>
          {playback?.data_mode === 'scenario' && <div className="demo-cases">{CASES.map(([key, label]) =>
            <button key={key} type="button" className="chip" disabled={!controls || sending} onClick={() => send('case', { case: key })}>{label}</button>)}</div>}
          {(error || feedback || playback?.message) && <p className="message warning" role="status">{feedback || error || playback?.message}</p>}
        </section>
        {playback && <section className="panel synchronized">
          <h2>Places synchronisées</h2>
          <div className="demo-spaces">{Object.entries(playback.snapshot.states).map(([id, state]) =>
            <span key={id} className={'badge ' + state.occupancy} aria-label={'Place ' + id + ', ' + OCCUPANCY[state.occupancy]}>
              <i className={'status-dot ' + state.occupancy} />{id}</span>)}</div>
          <Link className="primary full" to={parkingUrl ?? '/'}>
            <MapPin size={17} />Ouvrir le plan synchronisé</Link>
        </section>}
      </div>
    </div>
    {plan && playback && <div className="demo-plan">
      <PlanView plan={plan} snapshot={playback.snapshot} level={level} onLevel={setLevel}
        selected={picked} onSelect={setPicked} />
    </div>}
  </div>;
}
