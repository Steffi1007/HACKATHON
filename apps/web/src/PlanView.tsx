import { useEffect, useId, useRef, useState, type PointerEvent } from 'react';
import { Minus, Plus, RotateCcw } from 'lucide-react';
import { OCCUPANCY, type Check, type Plan, type Route, type Snapshot, type Space } from './api';

type Props = { plan: Plan; snapshot?: Snapshot; level: number; onLevel: (value: number) => void; entry?: string;
  selected: string | null; onSelect: (id: string) => void; route?: Route; checks?: Record<string, Check> };
type View = { x: number; y: number; width: number; height: number };
type Position = { x: number; y: number };

function resize(view: View, baseline: View, factor: number) {
  const width = Math.max(baseline.width * .32, Math.min(baseline.width * 1.65, view.width * factor));
  const height = width * baseline.height / baseline.width;
  return { x: view.x + (view.width - width) / 2, y: view.y + (view.height - height) / 2, width, height };
}

export function PlanView({ plan, snapshot, level, onLevel, entry, selected, onSelect, route, checks }: Props) {
  const definition = plan.levels.find(item => item.id === level) ?? plan.levels[0];
  const floor = definition.id;
  const prefix = useId();
  const hatch = prefix + '-unavailable';
  const outdoor = definition.surface === 'outdoor';
  const baseline = { x: 0, y: 0, width: definition.width, height: definition.height };
  const [view, setView] = useState<View>(baseline);
  const svg = useRef<SVGSVGElement>(null);
  const points = useRef(new Map<number, Position>());
  const dragged = useRef(false);
  const travelled = useRef(0);
  const nodes = new Map(plan.nodes.map(node => [node.id, node]));
  const entryNode = nodes.get(plan.entrances.find(item => item.id === entry)?.node ?? '');
  const entries = plan.entrances.filter(item => nodes.get(item.node)?.level === floor);
  const spaces = plan.spaces.filter(space => space.level === floor);
  const rowStarts = new Map<string, Space>();
  for (const space of spaces) {
    const first = rowStarts.get(space.row);
    if (!first || space.polygon[0][0] < first.polygon[0][0]) rowStarts.set(space.row, space);
  }
  const byDirection = new Set(plan.edges.map(edge => edge.id));
  const ramps = plan.edges.filter(edge => edge.ramp).flatMap(edge => [nodes.get(edge.from), nodes.get(edge.to)])
    .filter(point => point?.level === floor);
  const routeEdges = route?.path.slice(1).map((end, i) => ({ a: route.path[i], b: end })) ?? [];
  useEffect(() => { setView({ x: 0, y: 0, width: definition.width, height: definition.height }); },
    [definition.id, definition.width, definition.height]);

  function down(event: PointerEvent<SVGSVGElement>) {
    if (event.button !== 0 && event.pointerType === 'mouse') return;
    if (points.current.size === 0) { dragged.current = false; travelled.current = 0; }
    points.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
  }
  function move(event: PointerEvent<SVGSVGElement>) {
    const previous = points.current.get(event.pointerId);
    if (!previous) return;
    const position = { x: event.clientX, y: event.clientY };
    const dx = position.x - previous.x, dy = position.y - previous.y;
    travelled.current += Math.hypot(dx, dy);
    const other = Array.from(points.current.entries()).find(([id]) => id !== event.pointerId)?.[1];
    points.current.set(event.pointerId, position);
    if (travelled.current < 5 && !other) return;
    dragged.current = true;
    if (!event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.setPointerCapture(event.pointerId);
    if (other) {
      const before = Math.hypot(previous.x - other.x, previous.y - other.y);
      const after = Math.hypot(position.x - other.x, position.y - other.y);
      if (before && after) setView(current => resize(current, baseline, before / after));
      return;
    }
    const clientWidth = svg.current?.clientWidth || 1;
    setView(current => ({ ...current, x: current.x - dx * current.width / clientWidth,
      y: current.y - dy * current.width / clientWidth }));
  }

  return <section className="plan-card" aria-label="Plan intérieur du parking">
    <div className="plan-top">
      <div className="level-tabs" aria-label="Niveaux du parking">
        {plan.levels.map(item => <button key={item.id} type="button" className={definition.id === item.id ? 'chosen' : ''}
          aria-pressed={definition.id === item.id} onClick={() => onLevel(item.id)}>{item.label}</button>)}
      </div>
      <div className="plan-tools" aria-label="Commandes du plan">
        <button className="icon-btn" type="button" aria-label="Zoom avant sur le plan" onClick={() => setView(value => resize(value, baseline, .8))}><Plus size={18} /></button>
        <button className="icon-btn" type="button" aria-label="Zoom arrière sur le plan" onClick={() => setView(value => resize(value, baseline, 1.25))}><Minus size={18} /></button>
        <button className="icon-btn" type="button" aria-label="Réinitialiser le plan" onClick={() => setView(baseline)}><RotateCcw size={16} /></button>
      </div>
    </div>
    <svg ref={svg} className={'floor-plan ' + (outdoor ? 'outdoor' : 'indoor')} viewBox={[view.x, view.y, view.width, view.height].join(' ')}
      aria-label={'Zones, places et trajet · ' + definition.label}
      onPointerDown={down} onPointerMove={move}
      onPointerUp={event => points.current.delete(event.pointerId)}
      onPointerCancel={event => points.current.delete(event.pointerId)}
      onPointerLeave={event => points.current.delete(event.pointerId)}>
      <defs>
        <pattern id={hatch} width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
          <line x1="0" y1="0" x2="0" y2="7" stroke="#738391" strokeWidth="2" />
        </pattern>
        <marker id={prefix + '-arrow'} viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto">
          <path d="M 0 1 L 9 5 L 0 9" fill="none" stroke="#a3b2bd" strokeWidth="2" />
        </marker>
      </defs>
      <rect x="14" y="12" width={definition.width - 28} height={definition.height - 24} rx="20" className="plan-boundary" />
      <rect x="34" y={definition.aisle_y - 19} width={definition.width - 68} height="38" rx="11" className="plan-aisle" />
      {definition.islands.map(([x, y, width, height]) =>
        <rect key={x + ',' + y} x={x} y={y} width={width} height={height} rx={outdoor ? 7 : 2} className="plan-island" />)}
      {plan.edges.map(edge => {
        const a = nodes.get(edge.from), b = nodes.get(edge.to);
        if (!a || !b || a.level !== floor || b.level !== floor || b.kind === 'space') return null;
        const bothWays = byDirection.has(edge.to + '>' + edge.from);
        const closed = !edge.open || snapshot?.closed_edges.includes(edge.id);
        if (bothWays && edge.from > edge.to && !closed) return null;
        return <g key={edge.id}>
          <line x1={a.x} y1={a.y} x2={b.x} y2={b.y} className={closed ? 'plan-lane closed-lane' : 'plan-lane'} />
          {!closed && <line x1={a.x} y1={a.y} x2={b.x} y2={b.y} className="plan-divider" />}
          {!closed && !bothWays && <line x1={a.x} y1={a.y} x2={(a.x + b.x) / 2} y2={(a.y + b.y) / 2}
            stroke="transparent" strokeWidth="2" markerEnd={'url(#' + prefix + '-arrow)'} />}
        </g>;
      })}
      <text x={definition.width / 2} y={definition.aisle_y - 9} textAnchor="middle" className="svg-note">ALLÉE PRINCIPALE</text>
      {Array.from(rowStarts, ([row, space]) =>
        <text key={row} x={space.polygon[0][0]} y={space.polygon[0][1] - 8} className="svg-note">RANGÉE {row}</text>)}
      {entries.map(item => {
        const point = nodes.get(item.node)!;
        const chosen = point.id === entryNode?.id;
        return <g key={item.id} className={'plan-waypoint' + (chosen ? ' chosen' : '')} aria-label={item.name}>
          <circle cx={point.x} cy={point.y} r="10" />
          <text x={point.x} y={point.y + 3} textAnchor="middle">↗</text>
          <text x={point.x + (item.id === 'nord' ? -15 : 15)} y={point.y + 4}
            textAnchor={item.id === 'nord' ? 'end' : 'start'}>{item.name}</text>
        </g>;
      })}
      {ramps.map(point => point && <g key={point.id} className="plan-waypoint ramp-waypoint">
        <circle cx={point.x} cy={point.y} r="10" />
        <text x={point.x} y={point.y + 3} textAnchor="middle">{floor === -1 ? '↓' : '↑'}</text>
        <text x={point.x + (floor === -1 ? -15 : 15)} y={point.y + 4}
          textAnchor={floor === -1 ? 'end' : 'start'}>Rampe {floor === -1 ? '−2' : '−1'}</text>
      </g>)}
      {spaces.map(space => {
        const state = snapshot?.states[space.id]?.occupancy ?? 'unknown';
        const point = nodes.get(space.node)!;
        const checked = checks?.[space.id]?.status;
        return <g key={space.id} role="button" tabIndex={0} aria-pressed={selected === space.id}
          aria-label={'Place ' + space.id + ', ' + OCCUPANCY[state]}
          className={'space ' + state + (selected === space.id ? ' selected' : '') + (checked === 'incompatible' ? ' incompatible' : '')}
          onClick={() => { if (!dragged.current) onSelect(space.id); }}
          onKeyDown={event => {
            if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); onSelect(space.id); }
          }}>
          <polygon points={space.polygon.map(vertex => vertex.join(',')).join(' ')}
            style={state === 'unavailable' || checked === 'incompatible' ? { fill: 'url(#' + hatch + ')' } : undefined} />
          <text x={point.x} y={point.y - 3} textAnchor="middle">{space.id}</text>
          <text x={point.x} y={point.y + 14} textAnchor="middle" className="svg-state">
            {state === 'free' ? '✓' : state === 'unknown' ? '?' : state === 'unavailable' ? '×' : '●'}
          </text>
        </g>;
      })}
      {routeEdges.filter(({ a, b }) => a.level === floor && b.level === floor).map(({ a, b }) =>
        <line key={a.id + b.id} pointerEvents="none" x1={a.x} y1={a.y} x2={b.x} y2={b.y}
          stroke="#62f3cf" strokeWidth={b.kind === 'space' ? 3 : 5} strokeLinecap="round" />)}
      {routeEdges.filter(({a, b}) => a.level !== b.level).flatMap(({a, b}) => [a, b]).filter(p => p.level === floor).map(p =>
        <circle key={p.id} cx={p.x} cy={p.y} r="9" stroke="#62f3cf" strokeWidth="3" fill="#12574b" />)}
    </svg>
    <div className="legend" aria-label="Légende des places">
      {Object.entries(OCCUPANCY).map(([key, label]) => <span key={key}><i className={'status-dot ' + key} />{label}</span>)}
    </div>
    <p className="muted plan-source">{plan.provenance}</p>
    <details className="place-list">
      <summary>Liste des places du niveau</summary>
      <div>{spaces.map(space => <button key={space.id}
        type="button" onClick={() => onSelect(space.id)} aria-pressed={selected === space.id}>
        {space.id} · {OCCUPANCY[snapshot?.states[space.id]?.occupancy ?? 'unknown']}
      </button>)}</div>
    </details>
  </section>;
}
