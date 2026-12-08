// Micro-interaction explainers: calm line-art scenes (circles + boxes) that move on the spoken word.
// One overlay type `micro`: `scene` picks the drawing, `steps[{at, text?}]` are the word cues it reacts to, in order.
// Everything is a pure function of time, so frames stay deterministic. Scenes: stack three conductor insulator
// spectrum direction silicon types doping junction gate.
import React from 'react';
import {clamp, easeInOut, lerp, prog} from '../anim';
import type {OverlayProps} from './types';

const W = 1000;
const H = 460;
const C = {
  ink: '#F2F2F2',
  mute: 'rgba(255,255,255,0.45)',
  line: 'rgba(255,255,255,0.22)',
  card: 'rgba(255,255,255,0.045)',
  e: '#7CC8FF',
  neg: '#6FA8FF',
  pos: '#FF8A80',
  ok: '#A6E3A1',
};

type Ctx = {T: number; t: number; k: (i: number, d?: number) => number; font: string; acc: string};

const wrap = (v: number, a: number, b: number) => a + ((((v - a) % (b - a)) + (b - a)) % (b - a));
// smooth start: distance travelled after `x` seconds at `v` px/s, accelerating over the first 0.8 s
const glide = (x: number, v: number) => (x <= 0 ? 0 : x < 0.8 ? (v * x * x) / 1.6 : v * (x - 0.4));
const edge = (x: number, a: number, b: number, f = 60) => clamp(Math.min(x - a, b - x) / f);

const Txt: React.FC<{c: Ctx; x: number; y: number; s?: number; col?: string; o?: number; wt?: number; a?: 'middle' | 'start' | 'end'; children: React.ReactNode}> = ({
  c, x, y, s = 30, col = C.ink, o = 1, wt = 600, a = 'middle', children,
}) => (
  <text x={x} y={y} fontSize={s} fill={col} opacity={o} fontWeight={wt} textAnchor={a} fontFamily={c.font}>
    {children}
  </text>
);

const Atom: React.FC<{c: Ctx; x: number; y: number; r?: number; label?: string; stroke?: string; fill?: string; o?: number; s?: number}> = ({
  c, x, y, r = 34, label = '', stroke = C.ink, fill = 'rgba(14,14,16,0.95)', o = 1, s = 24,
}) => (
  <g opacity={o}>
    <circle cx={x} cy={y} r={r} fill={fill} stroke={stroke} strokeWidth={3} />
    {label ? (
      <Txt c={c} x={x} y={y + s * 0.36} s={s} col={stroke === C.ink ? C.ink : stroke}>
        {label}
      </Txt>
    ) : null}
  </g>
);

// crossfading caption under a scene: the latest started step with text wins
const StepText: React.FC<{c: Ctx; steps: {text?: string}[]; y?: number; first?: string}> = ({c, steps, y = 438, first}) => {
  const items = [{text: first, i: -1}, ...steps.map((s, i) => ({text: s.text, i}))].filter((s) => s.text);
  return (
    <>
      {items.map((s, j) => {
        const inK = s.i < 0 ? 1 : c.k(s.i, 0.35);
        const next = items[j + 1];
        const outK = next ? c.k(next.i, 0.25) : 0;
        return (
          <Txt key={j} c={c} x={W / 2} y={y + (1 - inK) * 10} s={34} col={C.mute} o={inK * (1 - outK)}>
            {s.text}
          </Txt>
        );
      })}
    </>
  );
};

const Arrow: React.FC<{x1: number; x2: number; y: number; col?: string; o?: number; w?: number}> = ({x1, x2, y, col = C.mute, o = 1, w = 3}) => {
  const d = x2 > x1 ? 1 : -1;
  return (
    <g opacity={o} stroke={col} strokeWidth={w} fill="none" strokeLinecap="round" strokeLinejoin="round">
      <path d={`M${x1},${y} L${x2},${y}`} />
      <path d={`M${x2 - 12 * d},${y - 9} L${x2},${y} L${x2 - 12 * d},${y + 9}`} />
    </g>
  );
};

const Box: React.FC<{x: number; y: number; w: number; h: number; col?: string; fill?: string; o?: number; r?: number}> = ({
  x, y, w, h, col = C.line, fill = C.card, o = 1, r = 22,
}) => <rect x={x - w / 2} y={y - h / 2} width={w} height={h} rx={r} fill={fill} stroke={col} strokeWidth={3} opacity={o} />;

type Steps = {at: number; text?: string}[];

const stack = (c: Ctx) => {
  const names = ['Software', 'Computer', 'Electricity'];
  const xs = [180, 500, 820];
  return (
    <>
      {names.map((n, i) => {
        const a = c.k(i, 0.45);
        return (
          <g key={n} opacity={a} transform={`translate(0 ${(1 - a) * 18})`}>
            <Box x={xs[i]} y={200} w={240} h={120} col={i === 2 ? C.e : C.line} />
            <Txt c={c} x={xs[i]} y={211} s={32}>
              {n}
            </Txt>
            {i === 2
              ? [0, 1, 2, 3, 4].map((j) => {
                  const x = wrap(xs[i] - 100 + j * 44 + 70 * c.T, xs[i] - 100, xs[i] + 100);
                  return <circle key={j} cx={x} cy={244} r={5} fill={C.e} opacity={a * edge(x, xs[i] - 100, xs[i] + 100, 30)} />;
                })
              : null}
          </g>
        );
      })}
      {[1, 2].map((i) => (
        <g key={i} opacity={c.k(i, 0.45)}>
          <Arrow x1={xs[i - 1] + 132} x2={xs[i] - 132} y={200} />
          <Txt c={c} x={(xs[i - 1] + xs[i]) / 2} y={176} s={18} col={C.mute}>
            runs on
          </Txt>
        </g>
      ))}
    </>
  );
};

const three = (c: Ctx) => {
  const names = ['Conductor', 'Insulator', 'Semiconductor'];
  return (
    <>
      {names.map((n, i) => {
        const a = easeInOut(prog(c.t, 0.25 + i * 0.3, 0.5));
        return (
          <g key={n} opacity={a} transform={`translate(0 ${(1 - a) * 18})`}>
            <Box x={175 + i * 325} y={215} w={290} h={150} />
            <Txt c={c} x={175 + i * 325} y={192} s={22} col={C.mute}>
              {`0${i + 1}`}
            </Txt>
            <Txt c={c} x={175 + i * 325} y={240} s={i === 2 ? 30 : 34}>
              {n}
            </Txt>
          </g>
        );
      })}
    </>
  );
};

const ATOMS = [140, 320, 500, 680, 860];

const conductor = (c: Ctx, steps: Steps) => {
  const moveAt = steps[0]?.at ?? 1e9;
  const off = glide(c.T - moveAt, 120);
  const metals = ['', 'Cu', 'Al', 'Fe'];
  return (
    <>
      {ATOMS.map((x) => (
        <circle key={`o${x}`} cx={x} cy={190} r={62} fill="none" stroke={C.line} strokeWidth={2} strokeDasharray="5 8" />
      ))}
      {ATOMS.map((x) => (
        <g key={x}>
          <Atom c={c} x={x} y={190} />
          {metals.map((m, i) =>
            m ? (
              <Txt key={m} c={c} x={x} y={199} s={24} o={c.k(i, 0.3) * (1 - (metals[i + 1] ? c.k(i + 1, 0.3) : 0))}>
                {m}
              </Txt>
            ) : null,
          )}
        </g>
      ))}
      {ATOMS.flatMap((ax, i) =>
        [-1, 1].map((side) => {
          const bx = ax + 47 * (side < 0 ? 1 : -1);
          const y = 190 + 40 * side;
          const x = wrap(bx + off, 60, 940);
          const bob = off === 0 ? Math.sin(c.T * 2 + i + side) * 3 : 0;
          return <circle key={`${i}${side}`} cx={x} cy={y + bob} r={9} fill={C.e} opacity={edge(x, 60, 940)} />;
        }),
      )}
      <Arrow x1={380} x2={620} y={330} col={C.e} o={c.k(0, 0.4)} />
      <StepText c={c} steps={[{text: 'outer electrons move freely'}, {text: 'copper'}, {text: 'aluminium'}, {text: 'iron'}]} />
    </>
  );
};

const insulator = (c: Ctx, steps: Steps) => {
  const push = c.k(0, 0.6);
  const shake = steps[0] ? clamp(1 - Math.abs(c.T - steps[0].at - 0.9) / 0.9) : 0;
  return (
    <>
      {ATOMS.map((x, i) => (
        <g key={x}>
          <circle cx={x} cy={190} r={58} fill="none" stroke={C.line} strokeWidth={2} />
          <Atom c={c} x={x} y={190} />
          {[0, 1].map((j) => {
            const a = c.T * 1.4 + i * 0.9 + j * Math.PI;
            const jx = Math.sin(c.T * 38 + j) * 6 * shake;
            return <circle key={j} cx={x + 58 * Math.cos(a) + jx} cy={190 + 58 * Math.sin(a)} r={9} fill={C.e} />;
          })}
        </g>
      ))}
      <g opacity={push * (1 - c.k(1, 0.4))}>
        <Arrow x1={40} x2={lerp(40, 120, push)} y={190} col={C.mute} w={5} />
      </g>
      <g opacity={c.k(1, 0.4)} stroke={C.pos} strokeWidth={7} strokeLinecap="round">
        <path d="M480,312 L520,352 M520,312 L480,352" />
      </g>
      <StepText c={c} steps={steps} first="electrons stay with their atom" />
    </>
  );
};

const spectrum = (c: Ctx, steps: Steps) => {
  const L = 140;
  const R = 860;
  // knob: conductor -> insulator -> conductor -> middle
  const p = clamp(0 + c.k(0, 0.5) - c.k(1, 0.5) + 0.5 * c.k(2, 0.6));
  const kx = lerp(L, R, p);
  const mid = c.k(2, 0.6);
  const labels: [number, string, string][] = [[L, 'Conductor', '#E7A66B'], [500, 'Semiconductor', C.e], [R, 'Insulator', C.mute]];
  return (
    <>
      <line x1={L} x2={R} y1={190} y2={190} stroke={C.line} strokeWidth={6} strokeLinecap="round" />
      {labels.map(([x, n, col], i) => (
        <g key={n}>
          <circle cx={x} cy={190} r={8} fill={col} />
          <Txt c={c} x={x} y={262} s={i === 1 ? 30 + 4 * mid : 28} col={i === 1 ? lerpCol(mid) : C.mute}>
            {n}
          </Txt>
        </g>
      ))}
      <circle cx={kx} cy={190} r={26} fill="rgba(14,14,16,0.95)" stroke={C.ink} strokeWidth={4} />
      <circle cx={kx} cy={190} r={9} fill={C.e} />
      <rect x={500 - 150} y={150} width={300} height={80} rx={40} fill="none" stroke={C.e} strokeWidth={3} opacity={mid} />
      <StepText c={c} steps={steps} y={360} />
    </>
  );
};
const lerpCol = (k: number) => (k > 0.5 ? C.e : C.mute);

const direction = (c: Ctx, steps: Steps) => {
  // 0 centre -> forward -> backward -> (outside push) -> forward
  const pos = c.k(0, 0.6) - 2 * c.k(1, 0.6) + 2 * c.k(3, 0.6);
  const ex = 500 + 170 * pos;
  const trail = [1, 2, 3].map((j) => ({x: ex - Math.sign(pos || 1) * j * 16, o: 0.25 / j}));
  return (
    <>
      <Box x={500} y={170} w={520} h={170} />
      <Txt c={c} x={265} y={110} s={20} col={C.mute} a="start">
        semiconductor
      </Txt>
      <Txt c={c} x={300} y={178} s={26} col={C.mute} o={0.7}>
        ←
      </Txt>
      <Txt c={c} x={700} y={178} s={26} col={C.mute} o={0.7}>
        →
      </Txt>
      {trail.map((p, j) => (
        <circle key={j} cx={p.x} cy={170} r={14} fill={C.e} opacity={p.o} />
      ))}
      <circle cx={ex} cy={170} r={18} fill={C.e} />
      {/* the outside push: a toggle that decides the direction */}
      <rect x={440} y={300} width={120} height={56} rx={28} fill={pos > 0.2 ? 'rgba(124,200,255,0.25)' : C.card} stroke={C.ink} strokeWidth={3} />
      <circle cx={500 + 32 * clamp(pos, -1, 1)} cy={328} r={20} fill={C.ink} />
      <Txt c={c} x={415} y={338} s={24} col={C.mute} a="end">
        back
      </Txt>
      <Txt c={c} x={585} y={338} s={24} col={C.mute} a="start">
        forward
      </Txt>
      <StepText c={c} steps={steps} y={430} />
    </>
  );
};

// Si centre + four neighbours; `centre` overrides the middle atom
const NB: [number, number][] = [[300, 210], [700, 210], [500, 70], [500, 350]];
const Lattice: React.FC<{c: Ctx; show: number; pairs: number; centre?: React.ReactNode; skip?: number}> = ({c, show, pairs, centre, skip = -1}) => (
  <>
    {NB.map(([x, y], i) => {
      const a = clamp(show * 4 - i);
      const ex = lerp(500, x, easeInOut(a));
      const ey = lerp(210, y, easeInOut(a));
      return <line key={`b${i}`} x1={500} y1={210} x2={ex} y2={ey} stroke={C.line} strokeWidth={4} />;
    })}
    {NB.map(([x, y], i) => (
      <Atom key={`n${i}`} c={c} x={x} y={y} label="Si" o={easeInOut(clamp(show * 4 - i))} />
    ))}
    {NB.map(([x, y], i) => {
      const mx = (500 + x) / 2;
      const my = (210 + y) / 2;
      const h = y === 210;
      return [-1, 1].map((s) =>
        i === skip && s === 1 ? null : (
          <circle key={`e${i}${s}`} cx={mx + (h ? 0 : 11 * s)} cy={my + (h ? 11 * s : 0)} r={8} fill={C.e} opacity={pairs} />
        ),
      );
    })}
    {centre ?? <Atom c={c} x={500} y={210} r={40} label="Si" s={28} />}
  </>
);

const silicon = (c: Ctx, steps: Steps) => {
  // steps: neighbours, shared pairs, "move out", "conduct"
  const out = c.k(2, 0.9);
  const flow = c.k(3, 0.4);
  const flowAt = steps[3]?.at ?? 1e9;
  return (
    <>
      <Lattice c={c} show={c.k(0, 1.2)} pairs={c.k(1, 0.5)} skip={out > 0 ? 1 : -1} />
      {/* one shared electron leaves its bond ... */}
      <circle cx={lerp(600, 760, out)} cy={lerp(221, 150, out)} r={10} fill={C.ok} opacity={out > 0 ? 1 - flow : 0} />
      {/* ... and becomes a stream: current */}
      {[0, 1, 2].map((j) => {
        const x = wrap(760 + glide(c.T - flowAt, 140) - j * 80, 760, 990);
        return <circle key={j} cx={x} cy={150} r={10} fill={C.ok} opacity={flow * edge(x, 740, 990, 40)} />;
      })}
      <Txt c={c} x={140} y={160} s={26} col={C.mute} o={c.k(1, 0.4)}>
        shares
      </Txt>
      <Txt c={c} x={140} y={200} s={54} col={C.e} o={c.k(1, 0.4)}>
        4
      </Txt>
      <Txt c={c} x={140} y={240} s={26} col={C.mute} o={c.k(1, 0.4)}>
        neighbours
      </Txt>
      <Txt c={c} x={870} y={300} s={24} col={C.ok} o={c.k(3, 0.4)}>
        current
      </Txt>
    </>
  );
};

const types = (c: Ctx) => (
  <>
    {[0, 1].map((i) => {
      const a = c.k(i, 0.5);
      const col = i ? C.pos : C.neg;
      return (
        <g key={i} opacity={a} transform={`translate(${(1 - a) * (i ? 30 : -30)} 0)`}>
          <Box x={i ? 700 : 300} y={210} w={320} h={200} col={col} fill={i ? 'rgba(255,138,128,0.08)' : 'rgba(111,168,255,0.08)'} />
          <Txt c={c} x={i ? 700 : 300} y={200} s={44} col={col}>
            {i ? 'P-type' : 'N-type'}
          </Txt>
          <Txt c={c} x={i ? 700 : 300} y={250} s={26} col={C.mute}>
            {i ? 'missing electrons (+)' : 'extra electrons (−)'}
          </Txt>
        </g>
      );
    })}
  </>
);

const doping = (c: Ctx, steps: Steps) => {
  // steps: add P, phosphorus/N-type, remove electron, add B, P-type
  const p = c.k(0, 0.5) * (1 - c.k(3, 0.5));
  const b = c.k(3, 0.5);
  const extra = c.k(0, 0.5) * (1 - c.k(2, 0.5));
  const centre = (
    <>
      <Atom c={c} x={500} y={210} r={40} label="Si" s={28} o={1 - Math.max(p, b)} />
      <Atom c={c} x={500} y={210} r={40} label="P" s={30} stroke={C.neg} fill="rgba(30,40,70,0.98)" o={p} />
      <Atom c={c} x={500} y={210} r={40} label="B" s={30} stroke={C.pos} fill="rgba(70,30,30,0.98)" o={b} />
    </>
  );
  return (
    <>
      <Lattice c={c} show={1} pairs={1} centre={centre} skip={b > 0.5 ? 1 : -1} />
      <circle cx={566} cy={140 + Math.sin(c.T * 3) * 6} r={10} fill={C.neg} opacity={extra} />
      <circle cx={600} cy={210} r={13} fill="none" stroke={C.pos} strokeWidth={3} strokeDasharray="5 4" opacity={b} />
      <Txt c={c} x={150} y={200} s={36} col={C.neg} o={c.k(1, 0.4) * (1 - b)}>
        N-type
      </Txt>
      <Txt c={c} x={150} y={240} s={22} col={C.mute} o={c.k(1, 0.4) * (1 - b)}>
        + phosphorus
      </Txt>
      <Txt c={c} x={850} y={200} s={36} col={C.pos} o={c.k(4, 0.4)}>
        P-type
      </Txt>
      <Txt c={c} x={850} y={240} s={22} col={C.mute} o={c.k(4, 0.4)}>
        + boron
      </Txt>
    </>
  );
};

const junction = (c: Ctx, steps: Steps) => {
  // steps: bring together, depletion layer, left -> right, opposite/expand, nothing moves
  const meet = c.k(0, 0.9);
  const gap = 130 * c.k(1, 0.6) - 100 * c.k(2, 0.6) + 230 * c.k(3, 0.8);
  const flow = c.k(2, 0.5) * (1 - c.k(3, 0.4));
  const sep = (1 - meet) * 70;
  const T0 = 80;
  const B0 = 300;
  const dots = (side: number) =>
    Array.from({length: 18}, (_, i) => {
      const col = i % 6;
      const row = Math.floor(i / 6);
      const x = 500 + side * (50 + col * 62 + (row % 2) * 20) + side * sep;
      const y = T0 + 45 + row * 55;
      const inGap = Math.abs(x - 500) < gap / 2 + 14;
      const col2 = side < 0 ? C.neg : C.pos;
      return (
        <Txt key={i} c={c} x={x} y={y + 12} s={side < 0 ? 40 : 34} col={col2} o={inGap ? 0.12 : 0.9}>
          {side < 0 ? '−' : '+'}
        </Txt>
      );
    });
  return (
    <>
      <rect x={110 - sep} y={T0} width={390} height={B0 - T0} rx={18} fill="rgba(111,168,255,0.08)" stroke={C.neg} strokeWidth={3} />
      <rect x={500 + sep} y={T0} width={390} height={B0 - T0} rx={18} fill="rgba(255,138,128,0.08)" stroke={C.pos} strokeWidth={3} />
      {dots(-1)}
      {dots(1)}
      <rect x={500 - gap / 2} y={T0} width={gap} height={B0 - T0} fill="rgba(255,255,255,0.08)" stroke={C.ink} strokeWidth={2} strokeDasharray="7 6" opacity={c.k(1, 0.4)} />
      <Txt c={c} x={130 - sep} y={T0 - 16} s={28} col={C.neg} a="start">
        N
      </Txt>
      <Txt c={c} x={870 + sep} y={T0 - 16} s={28} col={C.pos} a="end">
        P
      </Txt>
      {[0, 1, 2, 3, 4, 5].map((j) => {
        const x = wrap(140 + j * 125 + glide(c.T - (steps[2]?.at ?? 1e9), 150), 140, 880);
        return <circle key={j} cx={x} cy={350} r={9} fill={C.e} opacity={flow * edge(x, 140, 880)} />;
      })}
      <g opacity={c.k(4, 0.4)} stroke={C.pos} strokeWidth={7} strokeLinecap="round">
        <path d="M480,330 L520,370 M520,330 L480,370" />
      </g>
      <StepText c={c} steps={[{}, {text: 'depletion layer'}, {text: 'shrinks → electrons flow'}, {text: 'expands → nothing moves'}]} y={430} />
    </>
  );
};

const gate = (c: Ctx, steps: Steps) => {
  // steps: move (on), stop (off), logic gate
  const on = c.k(0, 0.4) * (1 - c.k(1, 0.4));
  const lever = on;
  const y = 200;
  return (
    <>
      <path d={`M120,${y} L330,${y} M430,${y} L700,${y}`} stroke={C.line} strokeWidth={5} fill="none" />
      <circle cx={330} cy={y} r={8} fill={C.ink} />
      <circle cx={430} cy={y} r={8} fill={C.ink} />
      <line x1={330} y1={y} x2={330 + 100 * Math.cos(-0.6 * (1 - lever))} y2={y + 100 * Math.sin(-0.6 * (1 - lever))} stroke={C.ink} strokeWidth={6} strokeLinecap="round" />
      {[0, 1, 2, 3, 4, 5].map((j) => {
        const x = wrap(120 + j * 100 + glide(c.T - (steps[0]?.at ?? 1e9), 150), 120, 700);
        return <circle key={j} cx={x} cy={y} r={8} fill={C.e} opacity={on * edge(x, 120, 700, 40)} />;
      })}
      <circle cx={780} cy={y} r={80} fill={`rgba(255,226,140,${0.08 + 0.5 * on})`} opacity={on} />
      <circle cx={780} cy={y} r={56} fill={on > 0.5 ? '#FFE28C' : 'rgba(14,14,16,0.95)'} stroke={C.ink} strokeWidth={4} />
      <Txt c={c} x={780} y={y + 16} s={44} col={on > 0.5 ? '#1A1A1A' : C.mute} wt={800}>
        {on > 0.5 ? '1' : '0'}
      </Txt>
      <StepText c={c} steps={[{text: 'move = 1'}, {text: 'stop = 0'}, {text: 'that switch is a logic gate'}]} y={380} />
    </>
  );
};

const SCENES: Record<string, (c: Ctx, steps: Steps) => React.ReactNode> = {
  stack, three, conductor, insulator, spectrum, direction, silicon, types, doping, junction, gate,
};

export const Micro: React.FC<OverlayProps> = ({o, t, T, theme}) => {
  const steps = (Array.isArray(o.steps) ? o.steps : []) as Steps;
  const k = (i: number, d = 0.5) => (steps[i] ? easeInOut(prog(T, steps[i].at, d)) : 0);
  const c: Ctx = {T, t, k, font: theme.body, acc: theme.accent};
  const draw = SCENES[String(o.scene)];
  if (!draw) throw new Error(`micro: unknown scene "${String(o.scene)}"`);
  const drift = 1 + 0.015 * prog(t, 0, 8);
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{overflow: 'visible', transform: `scale(${drift})`}}>
      {draw(c, steps)}
    </svg>
  );
};

export const microOverlays = {micro: Micro};
