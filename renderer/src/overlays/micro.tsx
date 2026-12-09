// Micro-interaction explainers: calm line-art scenes (circles + boxes) that move on the spoken word.
// One overlay type `micro`: `scene` picks the drawing, `steps[{at, text?}]` are the word cues it reacts to, in order.
// Everything is a pure function of time, so frames stay deterministic. Scenes: stack three conductor insulator
// spectrum direction silicon types doping junction gate; argument scenes: live feed reach compare money interview cost
// habit verdict crowd paths count day free mission versus mirror explore footprints energy choose follow ways gap abroad fill reject;
// Day 3: binary network transistor voltage logic tasks babbage today.
import React from 'react';
import {clamp, easeInOut, lerp, prog, rand} from '../anim';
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
const StepText: React.FC<{c: Ctx; steps: {text?: string}[]; y?: number; first?: string; from?: number}> = ({c, steps, y = 438, first, from = 0}) => {
  const items = [{text: first, i: -1}, ...steps.map((s, i) => ({text: s.text, i: i + from}))].filter((s) => s.text);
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

// ---- argument scenes (creator replies, opinions): numbers, comparisons, cause -> effect ----

const Cross: React.FC<{x: number; y: number; o: number; s?: number}> = ({x, y, o, s = 20}) => (
  <g opacity={o} stroke={C.pos} strokeWidth={7} strokeLinecap="round">
    <path d={`M${x - s},${y - s} L${x + s},${y + s} M${x + s},${y - s} L${x - s},${y + s}`} />
  </g>
);

const appear = (a: number, dy = 14) => ({opacity: a, transform: `translate(0 ${(1 - a) * dy})`});

// LIVE card whose timer runs up to 1:30:00, then a quiet "fake?"
const live = (c: Ctx, steps: Steps) => {
  const secs = Math.round(5400 * easeInOut(prog(c.T, steps[0]?.at ?? 1e9, 2.4)));
  const hms = `${Math.floor(secs / 3600)}:${String(Math.floor(secs / 60) % 60).padStart(2, '0')}:${String(secs % 60).padStart(2, '0')}`;
  const blink = 0.55 + 0.45 * Math.sin(c.T * 4);
  return (
    <>
      <Box x={500} y={170} w={520} h={170} />
      <circle cx={300} cy={170} r={12} fill={C.pos} opacity={blink} />
      <Txt c={c} x={324} y={180} s={30} a="start" wt={700}>
        LIVE
      </Txt>
      <Txt c={c} x={720} y={188} s={64} a="end" wt={700}>
        {hms}
      </Txt>
      <Txt c={c} x={720} y={226} s={20} col={C.mute} a="end" o={c.k(0, 0.4)}>
        interview
      </Txt>
      <g {...appear(c.k(1, 0.5))}>
        <rect x={420} y={300} width={160} height={60} rx={30} fill={C.card} stroke={C.line} strokeWidth={3} />
        <Txt c={c} x={500} y={341} s={30} col={C.mute}>
          fake?
        </Txt>
      </g>
    </>
  );
};

// phone feed: short reels scroll past, a 1.5 h live never shows up
const feed = (c: Ctx, steps: Steps) => {
  const off = glide(c.T - (steps[0]?.at ?? 1e9), 90);
  return (
    <>
      <defs>
        <clipPath id="phone">
          <rect x={392} y={34} width={216} height={392} rx={26} />
        </clipPath>
      </defs>
      <rect x={380} y={20} width={240} height={420} rx={36} fill="none" stroke={C.ink} strokeWidth={4} />
      <g clipPath="url(#phone)">
        {[0, 1, 2, 3, 4].map((i) => {
          const y = wrap(40 + i * 104 - off, -64, 456);
          return (
            <g key={i}>
              <rect x={408} y={y} width={184} height={88} rx={14} fill={C.card} stroke={C.line} strokeWidth={2} />
              <Txt c={c} x={500} y={y + 52} s={20} col={C.mute}>
                {['15 s', '30 s', '20 s', '45 s', '10 s'][i]}
              </Txt>
            </g>
          );
        })}
      </g>
      <g {...appear(c.k(1, 0.5))}>
        <Box x={810} y={200} w={250} h={120} col={C.line} />
        <circle cx={720} cy={178} r={9} fill={C.pos} />
        <Txt c={c} x={745} y={186} s={24} a="start" wt={700}>
          1.5 h live
        </Txt>
        <Txt c={c} x={810} y={232} s={20} col={C.mute}>
          not in your feed
        </Txt>
        <Cross x={810} y={310} o={c.k(1, 0.5)} s={16} />
      </g>
      <StepText c={c} steps={steps} y={455} />
    </>
  );
};

// followers -> one live -> what it brings
const reach = (c: Ctx) => (
  <>
    <g {...appear(c.k(0))}>
      <circle cx={180} cy={190} r={92} fill={C.card} stroke={C.line} strokeWidth={3} />
      <Txt c={c} x={180} y={196} s={40} wt={700}>
        11,000
      </Txt>
      <Txt c={c} x={180} y={230} s={20} col={C.mute}>
        followers
      </Txt>
    </g>
    <g {...appear(c.k(1))}>
      <Arrow x1={290} x2={390} y={190} />
      <Box x={500} y={190} w={190} h={96} />
      <circle cx={438} cy={190} r={9} fill={C.pos} />
      <Txt c={c} x={510} y={200} s={28} wt={700}>
        LIVE
      </Txt>
      <Arrow x1={610} x2={690} y={190} />
      <Txt c={c} x={710} y={160} s={44} a="start" wt={700}>
        2-3k
      </Txt>
      <Txt c={c} x={712} y={192} s={20} col={C.mute} a="start">
        views
      </Txt>
    </g>
    <g {...appear(c.k(2))}>
      <Txt c={c} x={710} y={262} s={44} a="start" wt={700} col={C.ok}>
        +10-12
      </Txt>
      <Txt c={c} x={712} y={294} s={20} col={C.mute} a="start">
        new followers
      </Txt>
    </g>
  </>
);

// two bars: what a live brings vs what short-form brings
const compare = (c: Ctx) => {
  const grow = c.k(2, 0.9);
  return (
    <>
      <g {...appear(c.k(0))}>
        <Txt c={c} x={120} y={110} s={26} a="start" col={C.mute}>
          1.5 h live interview
        </Txt>
        <rect x={120} y={128} width={80} height={44} rx={12} fill="rgba(255,255,255,0.18)" />
        <Txt c={c} x={216} y={160} s={24} a="start">
          +12 followers
        </Txt>
      </g>
      <g {...appear(c.k(1))}>
        <Txt c={c} x={120} y={260} s={26} a="start" col={C.mute}>
          short-form reels
        </Txt>
        <rect x={120} y={278} width={80 + 560 * grow} height={44} rx={12} fill={C.e} opacity={0.85} />
        <Txt c={c} x={216 + 560 * grow} y={310} s={24} a="start" o={grow}>
          more followers
        </Txt>
        <Txt c={c} x={216 + 560 * grow} y={350} s={22} a="start" col={C.ok} o={c.k(3)}>
          + collabs
        </Txt>
      </g>
    </>
  );
};

// ₹2,000 collab vs what I already earn; "fake it for ₹2,000?" -> no
const money = (c: Ctx) => {
  const base = 360;
  const tall = 260 * c.k(1, 0.9);
  return (
    <>
      <line x1={180} x2={820} y1={base} y2={base} stroke={C.line} strokeWidth={3} />
      <g {...appear(c.k(0))}>
        <rect x={270} y={base - 56} width={120} height={56} rx={10} fill="rgba(255,255,255,0.2)" />
        <Txt c={c} x={330} y={base - 74} s={34} wt={700}>
          ₹2,000
        </Txt>
        <Txt c={c} x={330} y={base + 34} s={20} col={C.mute}>
          one collab
        </Txt>
      </g>
      <rect x={610} y={base - tall} width={120} height={tall} rx={10} fill={C.e} opacity={0.85} />
      <Txt c={c} x={670} y={base + 34} s={20} col={C.mute} o={c.k(1)}>
        what I earn
      </Txt>
      <Txt c={c} x={500} y={50} s={26} col={C.mute} o={c.k(2)}>
        a fake 1.5 h interview for ₹2,000?
      </Txt>
      <Cross x={330} y={base - 140} o={c.k(3, 0.3)} s={22} />
    </>
  );
};

// video call: me + the interviewer; "if it were fake, why do I fail?"
const interview = (c: Ctx, steps: Steps) => {
  const fail = c.k(1);
  return (
    <>
      {[0, 1].map((i) => {
        const x = i ? 700 : 300;
        return (
          <g key={i}>
            <Box x={x} y={150} w={340} h={210} r={18} />
            <circle cx={x} cy={128} r={36} fill="none" stroke={C.mute} strokeWidth={3} />
            <path d={`M${x - 62},${236} a62,50 0 0 1 124,0`} fill="none" stroke={C.mute} strokeWidth={3} />
            <Txt c={c} x={x - 154} y={84} s={20} col={C.mute} a="start">
              {i ? '' : 'me'}
            </Txt>
          </g>
        );
      })}
      <Txt c={c} x={546} y={84} s={20} col={C.mute} a="start" o={1 - c.k(2, 0.3)}>
        interviewer
      </Txt>
      <Txt c={c} x={546} y={84} s={20} col={C.e} a="start" o={c.k(2, 0.3)}>
        my friend?
      </Txt>
      <g {...appear(fail)}>
        <rect x={210} y={290} width={180} height={52} rx={26} fill="rgba(255,138,128,0.12)" stroke={C.pos} strokeWidth={3} />
        <Txt c={c} x={300} y={325} s={26} col={C.pos}>
          I fail
        </Txt>
      </g>
      <StepText c={c} steps={steps} y={410} />
    </>
  );
};

// what a fake interview would cost: a friend for 1.5 h, sometimes two interviewers
const cost = (c: Ctx) => {
  const ppl = [
    {x: 600, k: c.k(1)},
    {x: 800, k: c.k(3)},
  ];
  return (
    <>
      <g {...appear(c.k(0))}>
        <Box x={210} y={190} w={260} h={150} />
        <Txt c={c} x={210} y={190} s={44} wt={700}>
          ₹2,000
        </Txt>
        <Txt c={c} x={210} y={226} s={20} col={C.mute}>
          per collab
        </Txt>
      </g>
      {ppl.map((p, i) => (
        <g key={i} {...appear(p.k)}>
          <circle cx={p.x} cy={160} r={40} fill="none" stroke={C.ink} strokeWidth={3} />
          <path d={`M${p.x - 66},${262} a66,54 0 0 1 132,0`} fill="none" stroke={C.ink} strokeWidth={3} />
          <Txt c={c} x={p.x} y={300} s={20} col={C.mute}>
            {i ? 'interviewer 2' : 'a friend'}
          </Txt>
          <Txt c={c} x={p.x} y={92} s={26} col={C.ok} o={c.k(4)}>
            ₹ ?
          </Txt>
        </g>
      ))}
      <Txt c={c} x={600} y={350} s={24} col={C.e} o={c.k(2)}>
        1.5 hours
      </Txt>
      <Txt c={c} x={210} y={320} s={24} col={C.pos} o={c.k(4)}>
        doesn't add up
      </Txt>
    </>
  );
};

// comment -> real life -> people; the loop becomes a habit, people step away
const habit = (c: Ctx) => {
  const names = ['Comments', 'Real life', 'People'];
  const xs = [180, 500, 820];
  const loop = c.k(3, 1.0);
  const away = c.k(4, 0.8);
  const L = 760;
  return (
    <>
      {names.map((n, i) => {
        const a = c.k(i);
        const dx = i === 2 ? away * 60 : 0;
        return (
          <g key={n} opacity={a * (i === 2 ? 1 - 0.6 * away : 1)} transform={`translate(${dx} ${(1 - a) * 14})`}>
            <Box x={xs[i]} y={170} w={240} h={110} />
            <Txt c={c} x={xs[i]} y={180} s={30}>
              {n}
            </Txt>
          </g>
        );
      })}
      {[1, 2].map((i) => (
        <g key={i} opacity={c.k(i)}>
          <Arrow x1={xs[i - 1] + 128} x2={xs[i] - 128} y={170} />
        </g>
      ))}
      <path d="M820,232 C820,340 180,340 180,232" fill="none" stroke={C.e} strokeWidth={4} strokeDasharray={L} strokeDashoffset={L * (1 - loop)} />
      <Txt c={c} x={500} y={360} s={28} col={C.e} o={loop}>
        habit
      </Txt>
      <Txt c={c} x={880} y={262} s={20} col={C.mute} o={away}>
        they step away
      </Txt>
    </>
  );
};

// ---- opinion scenes, round 2: verdict, the herd, career paths, a pointless counter, a balanced day ----

// a topic box, "hate it?" -> "No"
const verdict = (c: Ctx, steps: Steps) => (
  <>
    <Box x={500} y={150} w={320} h={140} />
    <Txt c={c} x={500} y={170} s={58} wt={700}>
      DSA
    </Txt>
    <g {...appear(c.k(0) * (1 - c.k(1, 0.3)))}>
      <rect x={410} y={262} width={180} height={56} rx={28} fill={C.card} stroke={C.line} strokeWidth={3} />
      <Txt c={c} x={500} y={299} s={28} col={C.mute}>
        hate it?
      </Txt>
    </g>
    <g {...appear(c.k(1))}>
      <rect x={430} y={262} width={140} height={56} rx={28} fill="rgba(166,227,161,0.12)" stroke={C.ok} strokeWidth={3} />
      <Txt c={c} x={500} y={299} s={30} col={C.ok}>
        No
      </Txt>
    </g>
    <StepText c={c} steps={steps} y={410} />
  </>
);

// a crowd that drifts after one leader; texts come from steps[3+]
const HERD = Array.from({length: 46}, (_, i) => ({x: 140 + rand(i + 1) * 520, y: 70 + rand(i + 101) * 280, p: rand(i + 7) * 6}));
const crowd = (c: Ctx, steps: Steps) => {
  const pull = c.k(2, 1.2);
  const lx = 840;
  const ly = 210;
  return (
    <>
      {HERD.map((d, i) => {
        const a = clamp(c.k(0, 1.0) * 1.6 - (i / HERD.length) * 0.6);
        const walk = pull > 0 ? Math.sin(c.T * 3 + d.p) * 5 * pull : 0;
        const x = lerp(d.x, d.x + 70, pull) + walk;
        const y = lerp(d.y, lerp(d.y, ly, 0.35), pull);
        return <circle key={i} cx={x} cy={y} r={9} fill={C.mute} opacity={a} />;
      })}
      <g {...appear(c.k(1))}>
        <circle cx={lx} cy={ly} r={22} fill={C.e} />
        <circle cx={lx} cy={ly} r={36 + 4 * Math.sin(c.T * 2)} fill="none" stroke={C.e} strokeWidth={2} opacity={0.5} />
        <Txt c={c} x={lx} y={ly + 70} s={22} col={C.e}>
          one leader
        </Txt>
      </g>
      <Arrow x1={700} x2={790} y={ly} col={C.mute} o={pull} />
      <StepText c={c} steps={steps.slice(3)} from={3} y={420} />
    </>
  );
};

// college -> DSA -> one company?  vs  college -> startups/projects -> many companies
const paths = (c: Ctx) => {
  const up = c.k(1, 0.7);
  const down = c.k(2, 0.7);
  return (
    <>
      <g {...appear(c.k(0))}>
        <circle cx={140} cy={220} r={64} fill={C.card} stroke={C.ink} strokeWidth={3} />
        <Txt c={c} x={140} y={228} s={24}>
          College
        </Txt>
      </g>
      <path d={`M204,220 L${lerp(204, 360, up)},${lerp(220, 110, up)}`} stroke={C.mute} strokeWidth={3} fill="none" />
      <g opacity={up}>
        <Box x={470} y={110} w={210} h={80} />
        <Txt c={c} x={470} y={120} s={26}>
          only DSA
        </Txt>
        <Arrow x1={580} x2={690} y={110} />
        <Box x={800} y={110} w={200} h={80} col={C.line} />
        <Txt c={c} x={800} y={120} s={26} col={C.mute}>
          Google?
        </Txt>
      </g>
      <path d={`M204,220 L${lerp(204, 360, down)},${lerp(220, 330, down)}`} stroke={C.e} strokeWidth={3} fill="none" />
      <g opacity={down}>
        <Box x={470} y={330} w={210} h={80} col={C.e} />
        <Txt c={c} x={470} y={340} s={24}>
          startups
        </Txt>
      </g>
      {[250, 330, 410].map((y, i) => {
        const a = clamp(c.k(3, 0.9) * 3 - i);
        return (
          <g key={y} opacity={a}>
            <path d={`M578,330 L688,${y}`} stroke={C.e} strokeWidth={3} fill="none" />
            <rect x={700} y={y - 26} width={200} height={52} rx={14} fill={C.card} stroke={C.line} strokeWidth={2} />
            <Txt c={c} x={800} y={y + 8} s={22}>
              {['company', 'company', 'company'][i]}
            </Txt>
          </g>
        );
      })}
      <Txt c={c} x={800} y={176} s={20} col={C.mute} o={c.k(4)}>
        not everyone works there
      </Txt>
    </>
  );
};

// 0 -> 300 questions solved, then "so what?" and the trophies that change nothing
const count = (c: Ctx, steps: Steps) => {
  const n = Math.round(300 * easeInOut(prog(c.T, steps[0]?.at ?? 1e9, 2.2)));
  const dim = c.k(3, 0.6);
  return (
    <>
      <g opacity={1 - 0.6 * dim}>
        <Txt c={c} x={500} y={150} s={110} wt={700}>
          {String(n)}
        </Txt>
        <Txt c={c} x={500} y={198} s={24} col={C.mute}>
          questions solved
        </Txt>
      </g>
      <Txt c={c} x={500} y={260} s={30} col={C.e} o={c.k(1) * (1 - c.k(2, 0.3))}>
        …and then?
      </Txt>
      {['LeetCode topper', 'UPSC topper'].map((t, i) => (
        <g key={t} {...appear(c.k(2))} opacity={c.k(2) * (1 - 0.6 * dim)}>
          <rect x={i ? 530 : 230} y={240} width={240} height={56} rx={28} fill={C.card} stroke={C.line} strokeWidth={3} />
          <Txt c={c} x={i ? 650 : 350} y={276} s={24}>
            {t}
          </Txt>
        </g>
      ))}
      <Txt c={c} x={500} y={370} s={30} col={C.pos} o={dim}>
        changes nothing
      </Txt>
    </>
  );
};

// a waking day: a thin 40-min DSA slice, the week streak, then everything else
const DAY = [
  {label: 'startup', col: '#A6E3A1'},
  {label: 'events', col: '#C9B8FF'},
  {label: 'hackathons', col: '#FFD38A'},
  {label: 'workshops', col: '#8FD4C9'},
  {label: 'social life', col: '#FFB0C8'},
];
const day = (c: Ctx) => {
  const L = 100;
  const R = 900;
  const dsa = 44;
  const w = (R - L - dsa) / DAY.length;
  return (
    <>
      <Txt c={c} x={L} y={110} s={22} col={C.mute} a="start">
        your day
      </Txt>
      <rect x={L} y={130} width={R - L} height={64} rx={14} fill={C.card} stroke={C.line} strokeWidth={2} />
      <rect x={L} y={130} width={dsa * c.k(0)} height={64} rx={10} fill={C.e} />
      <Txt c={c} x={L} y={236} s={24} col={C.e} a="start" o={c.k(0)}>
        DSA · 40 min
      </Txt>
      {DAY.map((d, i) => {
        const a = c.k(2 + i, 0.6);
        const x = L + dsa + 4 + i * w;
        return (
          <g key={d.label}>
            <rect x={x} y={134} width={Math.max(0, (w - 6) * a)} height={56} rx={10} fill={d.col} opacity={0.75} />
            <Txt c={c} x={x + w / 2} y={236 + (i % 2) * 30 + 30} s={21} col={C.mute} o={a}>
              {d.label}
            </Txt>
          </g>
        );
      })}
      {Array.from({length: 7}, (_, i) => {
        const a = clamp(c.k(1, 1.4) * 7 - i);
        return (
          <g key={i} opacity={c.k(1, 0.3) * (1 - c.k(2, 0.4))}>
            <circle cx={340 + i * 54} cy={330} r={16} fill={a > 0.5 ? C.e : 'none'} stroke={C.mute} strokeWidth={2} />
            <Txt c={c} x={340 + i * 54} y={376} s={18} col={C.mute}>
              {'MTWTFSS'[i]}
            </Txt>
          </g>
        );
      })}
      <Txt c={c} x={500} y={400} s={30} col={C.ok} o={c.k(7)}>
        get a balance
      </Txt>
    </>
  );
};

// three free places to learn, all ₹0
const free = (c: Ctx) => (
  <>
    {['YouTube', 'ChatGPT', 'Gemini'].map((n, i) => (
      <g key={n} {...appear(c.k(i))}>
        <Box x={200 + i * 300} y={180} w={250} h={120} />
        <Txt c={c} x={200 + i * 300} y={190} s={30}>
          {n}
        </Txt>
        <Txt c={c} x={200 + i * 300} y={290} s={36} col={C.ok} wt={700} o={c.k(3)}>
          ₹0
        </Txt>
      </g>
    ))}
    <Txt c={c} x={500} y={390} s={26} col={C.mute} o={c.k(3)}>
      you don't have to pay anybody
    </Txt>
  </>
);

// my mission -> jobs across India -> without the DSA grind
const mission = (c: Ctx) => {
  const names = ['My mission', 'Jobs across India', 'No DSA grind'];
  const xs = [180, 500, 820];
  return (
    <>
      {names.map((n, i) => (
        <g key={n} {...appear(c.k(i))}>
          <Box x={xs[i]} y={190} w={260} h={110} col={i === 2 ? C.e : C.line} />
          <Txt c={c} x={xs[i]} y={200} s={i === 1 ? 26 : 28}>
            {n}
          </Txt>
        </g>
      ))}
      {[1, 2].map((i) => (
        <g key={i} opacity={c.k(i)}>
          <Arrow x1={xs[i - 1] + 138} x2={xs[i] - 138} y={190} />
        </g>
      ))}
    </>
  );
};

// ---- opinion scenes, round 3: good vs bad influencer ----

const Person: React.FC<{c: Ctx; x: number; y: number; r?: number; col?: string; label?: string; lc?: string; o?: number}> = ({
  c, x, y, r = 40, col = C.ink, label, lc = C.mute, o = 1,
}) => (
  <g opacity={o}>
    <circle cx={x} cy={y - r * 0.4} r={r * 0.55} fill="none" stroke={col} strokeWidth={3} />
    <path d={`M${x - r},${y + r * 0.95} a${r},${r * 0.8} 0 0 1 ${2 * r},0`} fill="none" stroke={col} strokeWidth={3} />
    {label ? (
      <Txt c={c} x={x} y={y + r * 0.95 + 36} s={22} col={lc}>
        {label}
      </Txt>
    ) : null}
  </g>
);

// two outlines, then "good" and "bad" light up
const versus = (c: Ctx) => (
  <g {...appear(c.k(0))}>
    <Person c={c} x={300} y={190} r={70} col={c.k(1) > 0.5 ? C.ok : C.mute} />
    <Person c={c} x={700} y={190} r={70} col={c.k(2) > 0.5 ? C.pos : C.mute} />
    <Txt c={c} x={500} y={210} s={30} col={C.mute}>
      vs
    </Txt>
    <Txt c={c} x={300} y={344} s={28} col={C.ok} o={c.k(1)}>
      good influencer
    </Txt>
    <Txt c={c} x={700} y={344} s={28} col={C.pos} o={c.k(2)}>
      bad influencer
    </Txt>
  </g>
);

// "become like me": you are pulled onto his exact spot; his badge = army rank, then one job
const mirror = (c: Ctx, steps: Steps) => {
  const pull = c.k(1, 0.9);
  const yx = lerp(200, 520, pull);
  return (
    <>
      <g {...appear(c.k(0))}>
        <Person c={c} x={720} y={170} r={66} />
        <Txt c={c} x={720} y={60} s={22} col={C.mute}>
          influencer
        </Txt>
      </g>
      <g opacity={c.k(1, 0.3)}>
        <path d={`M260,190 L${lerp(260, 600, pull)},190`} stroke={C.mute} strokeWidth={3} strokeDasharray="8 10" fill="none" />
        <Person c={c} x={yx} y={180} r={38} col={C.e} />
        <Txt c={c} x={yx} y={270} s={22} col={C.e}>
          you
        </Txt>
      </g>
      <g opacity={c.k(2) * (1 - c.k(3, 0.4))}>
        <Box x={720} y={320} w={220} h={56} r={28} />
        <Txt c={c} x={720} y={329} s={24}>
          his army rank
        </Txt>
      </g>
      <g opacity={c.k(3)}>
        <Box x={720} y={320} w={240} h={56} r={28} />
        <Txt c={c} x={720} y={329} s={24}>
          his one job
        </Txt>
      </g>
      <g {...appear(c.k(4))}>
        <rect x={150} y={300} width={220} height={52} rx={26} fill="rgba(255,138,128,0.12)" stroke={C.pos} strokeWidth={3} />
        <Txt c={c} x={260} y={334} s={24} col={C.pos}>
          bad influencer
        </Txt>
      </g>
      <StepText c={c} steps={steps} y={415} />
    </>
  );
};

// you in the middle, branches reaching out to what you could explore
const BR = [[-1, -0.55], [-0.6, 0.75], [0, -1], [0.62, 0.78], [1, -0.5]];
const explore = (c: Ctx) => {
  const grow = c.k(1, 1.0);
  return (
    <>
      {BR.map(([dx, dy], i) => {
        const a = clamp(grow * BR.length - i);
        const x = 500 + dx * 330;
        const y = 210 + dy * 140;
        return (
          <g key={i} opacity={a}>
            <path d={`M500,210 L${lerp(500, x, a)},${lerp(210, y, a)}`} stroke={C.ok} strokeWidth={3} strokeDasharray="6 9" fill="none" />
            <circle cx={x} cy={y} r={22} fill={C.card} stroke={C.ok} strokeWidth={3} />
            <Txt c={c} x={x} y={y + 9} s={24} col={C.ok}>
              ?
            </Txt>
          </g>
        );
      })}
      <g {...appear(c.k(0))}>
        <circle cx={500} cy={210} r={54} fill="rgba(14,14,16,0.95)" stroke={C.e} strokeWidth={3} />
        <Txt c={c} x={500} y={219} s={26} col={C.e}>
          you
        </Txt>
      </g>
      <Txt c={c} x={500} y={420} s={30} col={C.mute} o={c.k(1)}>
        helps you explore yourself
      </Txt>
    </>
  );
};

// a trail of footprints with a walker on it; then someone steps off and makes new prints
const PRINTS = Array.from({length: 9}, (_, i) => ({x: 120 + i * 95, y: 250 + (i % 2 ? 18 : -18)}));
const NEWP = Array.from({length: 6}, (_, i) => ({x: 405 + i * 92, y: 228 - i * 30 - (i % 2 ? 0 : 20)}));
const Print: React.FC<{x: number; y: number; col: string; o: number}> = ({x, y, col, o}) => (
  <ellipse cx={x} cy={y} rx={13} ry={20} fill={col} opacity={o} />
);
const footprints = (c: Ctx, steps: Steps) => {
  const walk = c.k(0, 4.0);
  const make = c.k(1, 3.0);
  return (
    <>
      {PRINTS.map((p, i) => (
        <Print key={i} x={p.x} y={p.y} col={C.mute} o={clamp(c.k(0, 0.8) * 3 - i * 0.25) * 0.7} />
      ))}
      <circle cx={lerp(120, 880, walk)} cy={250} r={20} fill="none" stroke={C.ink} strokeWidth={3} opacity={c.k(0)} />
      {NEWP.map((p, i) => (
        <Print key={i} x={p.x} y={p.y} col={C.e} o={clamp(make * NEWP.length - i)} />
      ))}
      <circle
        cx={lerp(405, 405 + 5 * 92, make)}
        cy={lerp(208, 58, make)}
        r={20}
        fill={C.e}
        opacity={c.k(1, 0.3)}
      />
      <Txt c={c} x={lerp(120, 880, walk)} y={310} s={22} col={C.mute} o={c.k(2)}>
        you?
      </Txt>
      <StepText c={c} steps={steps} y={410} />
    </>
  );
};

// your energy flows out of you into someone else's roadmap and dream
const energy = (c: Ctx, steps: Steps) => {
  const flow = c.k(0, 0.6);
  const drain = c.k(0, 4.0);
  const L = 520;
  return (
    <>
      <g>
        <Person c={c} x={170} y={150} r={46} col={C.e} />
        <rect x={110} y={250} width={120} height={30} rx={8} fill="none" stroke={C.line} strokeWidth={3} />
        <rect x={114} y={254} width={112 * (1 - 0.8 * drain)} height={22} rx={5} fill={C.e} opacity={0.85} />
        <Txt c={c} x={170} y={316} s={22} col={C.mute}>
          your energy
        </Txt>
      </g>
      {Array.from({length: 7}, (_, i) => {
        const x = wrap(280 + glide(c.T - (steps[0]?.at ?? 1e9), 160) + i * 60, 280, 620);
        return <circle key={i} cx={x} cy={200} r={7} fill={C.e} opacity={flow * edge(x, 280, 620, 40)} />;
      })}
      <Box x={790} y={200} w={300} h={220} />
      <path
        d="M680,260 C730,160 780,300 830,190 S880,140 900,130"
        stroke={C.mute}
        strokeWidth={3}
        fill="none"
        strokeDasharray={L}
        strokeDashoffset={L * (1 - c.k(1, 1.0))}
      />
      <Txt c={c} x={790} y={80} s={22} col={C.mute} o={c.k(1)}>
        their roadmap
      </Txt>
      <circle cx={900} cy={130} r={14} fill="none" stroke={C.ink} strokeWidth={3} opacity={c.k(2)} />
      <Txt c={c} x={790} y={346} s={22} col={C.mute} o={c.k(2)}>
        their dream
      </Txt>
      <StepText c={c} steps={steps} y={415} />
    </>
  );
};

// three faint paths; one lights up as yours and glows "exciting"
const ENDS = [110, 210, 310];
const choose = (c: Ctx) => {
  const pick = c.k(1, 0.6);
  const go = c.k(1, 1.6);
  const glow = c.k(2, 0.8);
  const L = 560;
  return (
    <>
      <Person c={c} x={140} y={190} r={44} col={C.e} />
      {ENDS.map((y, i) => {
        const mine = i === 1;
        const d = `M210,210 C380,210 420,${y} 760,${y}`;
        return (
          <g key={y} opacity={c.k(0)}>
            <path d={d} stroke={C.line} strokeWidth={3} fill="none" opacity={mine ? 1 : 1 - 0.5 * pick} />
            {mine ? <path d={d} stroke={C.e} strokeWidth={4} fill="none" strokeDasharray={L} strokeDashoffset={L * (1 - go)} /> : null}
            <circle cx={800} cy={y} r={mine ? 26 : 20} fill={C.card} stroke={mine && go > 0.95 ? C.ok : C.line} strokeWidth={3} opacity={mine ? 1 : 1 - 0.5 * pick} />
          </g>
        );
      })}
      {[0, 1].map((i) => {
        const r = 30 + ((c.T * 22 + i * 24) % 48);
        return <circle key={i} cx={800} cy={210} r={r} fill="none" stroke={C.ok} strokeWidth={2} opacity={glow * (1 - (r - 30) / 48) * 0.8} />;
      })}
      <Txt c={c} x={500} y={190} s={22} col={C.e} o={pick}>
        your path
      </Txt>
      <Txt c={c} x={800} y={290} s={28} col={C.ok} o={glow}>
        exciting
      </Txt>
    </>
  );
};

// someone else's straight rail: you just slide along it; no fun, still can fail, no joy
const follow = (c: Ctx, steps: Steps) => {
  const ride = c.k(0, 6.0);
  const fail = c.k(2);
  const x = lerp(170, 830, ride);
  return (
    <>
      <g opacity={c.k(0, 0.5)}>
        <line x1={150} x2={850} y1={170} y2={170} stroke={C.line} strokeWidth={3} />
        <line x1={150} x2={850} y1={250} y2={250} stroke={C.line} strokeWidth={3} />
        <Txt c={c} x={150} y={140} s={22} col={C.mute} a="start">
          someone else's path
        </Txt>
        <circle cx={x} cy={210} r={22} fill={fail > 0.5 ? 'rgba(255,138,128,0.12)' : C.card} stroke={fail > 0.5 ? C.pos : C.e} strokeWidth={3} />
      </g>
      <Cross x={x} y={210} o={fail} s={10} />
      <StepText c={c} steps={steps} y={360} />
    </>
  );
};

// bad: "do it this way" -> one arrow, one box.  good: "do it your way" -> a fan, one of them yours
const ways = (c: Ctx) => {
  const fan = c.k(4, 1.0);
  const L = 380;
  return (
    <>
      <g {...appear(c.k(0))}>
        <Txt c={c} x={70} y={108} s={24} col={C.pos} a="start">
          bad influencer
        </Txt>
        <Txt c={c} x={70} y={298} s={24} col={C.ok} a="start">
          good influencer
        </Txt>
        <line x1={70} x2={930} y1={200} y2={200} stroke={C.line} strokeWidth={2} strokeDasharray="4 10" />
      </g>
      <g {...appear(c.k(1))}>
        <Box x={360} y={100} w={210} h={60} r={30} />
        <Txt c={c} x={360} y={109} s={22}>
          here's how
        </Txt>
      </g>
      <g opacity={c.k(2)}>
        <Arrow x1={470} x2={lerp(470, 700, c.k(2, 0.7))} y={100} />
        <Box x={810} y={100} w={200} h={60} r={30} col={C.mute} />
        <Txt c={c} x={810} y={109} s={22} col={C.mute}>
          my way only
        </Txt>
      </g>
      <g {...appear(c.k(3))}>
        <Box x={360} y={290} w={210} h={60} r={30} />
        <Txt c={c} x={360} y={299} s={22}>
          here's how
        </Txt>
      </g>
      {[230, 280, 330, 380].map((y, i) => {
        const a = clamp(fan * 4 - i);
        const mine = i === 1;
        const d = `M470,290 C560,290 600,${y} 700,${y}`;
        return (
          <g key={y} opacity={a}>
            <path d={d} stroke={mine ? C.e : C.mute} strokeWidth={3} fill="none" strokeDasharray={L} strokeDashoffset={L * (1 - a)} />
            <circle cx={716} cy={y} r={12} fill={mine ? C.e : 'none'} stroke={mine ? C.e : C.mute} strokeWidth={3} />
          </g>
        );
      })}
      <Txt c={c} x={750} y={290} s={26} col={C.e} a="start" o={c.k(5)}>
        your way
      </Txt>
    </>
  );
};

// ---- opinion scenes, round 4: career gap ----

// a career line with a hole in it: job | gap | job
const Timeline: React.FC<{c: Ctx; y: number; o: number; draw: number; gapCol?: string}> = ({c, y, o, draw, gapCol = C.mute}) => (
  <g opacity={o}>
    <rect x={100} y={y - 14} width={300 * draw} height={28} rx={14} fill={C.e} opacity={0.85} />
    <rect x={600} y={y - 14} width={300 * clamp(draw * 2 - 1)} height={28} rx={14} fill={C.e} opacity={0.85} />
    <rect x={412} y={y - 14} width={176} height={28} rx={14} fill="none" stroke={gapCol} strokeWidth={2} strokeDasharray="6 8" opacity={draw} />
    <Txt c={c} x={500} y={y - 32} s={22} col={gapCol} o={draw}>
      gap
    </Txt>
  </g>
);

// gap reasons pop under the hole one by one, then "HR should allow it"
const gap = (c: Ctx) => {
  const why = ["don't feel like working", 'an injury', 'marriage'];
  return (
    <>
      <Timeline c={c} y={130} o={c.k(0)} draw={c.k(0, 1.0)} />
      {why.map((t, i) => (
        <g key={t} {...appear(c.k(i + 1))}>
          <path d={`M500,152 L${[230, 500, 770][i]},228`} stroke={C.line} strokeWidth={2} fill="none" />
          <rect x={[230, 500, 770][i] - 130} y={228} width={260} height={56} rx={28} fill={C.card} stroke={C.line} strokeWidth={3} />
          <Txt c={c} x={[230, 500, 770][i]} y={264} s={22}>
            {t}
          </Txt>
        </g>
      ))}
      <g {...appear(c.k(4))}>
        <rect x={340} y={330} width={320} height={60} rx={30} fill="rgba(166,227,161,0.12)" stroke={C.ok} strokeWidth={3} />
        <Txt c={c} x={500} y={369} s={26} col={C.ok}>
          HR should allow it
        </Txt>
      </g>
    </>
  );
};

// Poland, London, America: gap = fine, flaunted on LinkedIn; then India with a question mark
const abroad = (c: Ctx) => {
  const xs = [220, 500, 780];
  return (
    <>
      {['Poland', 'London', 'America'].map((n, i) => {
        const a = clamp(c.k(0, 1.2) * 3 - i);
        return (
          <g key={n} opacity={a} transform={`translate(0 ${(1 - a) * 14})`}>
            <Box x={xs[i]} y={80} w={220} h={70} r={35} />
            <Txt c={c} x={xs[i]} y={89} s={26}>
              {n}
            </Txt>
            <Txt c={c} x={xs[i]} y={152} s={22} col={C.ok} o={c.k(1)}>
              gap? no problem
            </Txt>
          </g>
        );
      })}
      <g {...appear(c.k(2))}>
        <Box x={500} y={250} w={560} h={96} r={18} />
        <rect x={238} y={222} width={56} height={56} rx={10} fill="none" stroke={C.e} strokeWidth={3} />
        <Txt c={c} x={266} y={260} s={26} col={C.e} wt={700}>
          in
        </Txt>
        <Txt c={c} x={316} y={260} s={26} a="start">
          "I had 4 months of gap"
        </Txt>
      </g>
      <g {...appear(c.k(3))}>
        <rect x={370} y={346} width={260} height={64} rx={32} fill="rgba(255,138,128,0.12)" stroke={C.pos} strokeWidth={3} />
        <Txt c={c} x={500} y={388} s={28} col={C.pos}>
          India? problem
        </Txt>
      </g>
    </>
  );
};

// the gap gets filled: a company block snaps in, then the papers and the tools
const fill = (c: Ctx) => {
  const snap = c.k(1, 0.6);
  return (
    <>
      <Timeline c={c} y={110} o={c.k(0)} draw={c.k(0, 0.8)} gapCol={snap > 0.95 ? C.ok : C.mute} />
      <g opacity={snap} transform={`translate(0 ${(1 - snap) * -60})`}>
        <rect x={412} y={96} width={176} height={28} rx={14} fill={C.ok} opacity={0.85} />
      </g>
      <Txt c={c} x={500} y={170} s={24} col={C.ok} o={snap}>
        The Boring Education
      </Txt>
      {['offer letter', 'salary slip'].map((t, i) => {
        const a = clamp(c.k(2, 1.0) * 2 - i);
        return (
          <g key={t} {...appear(a)}>
            <rect x={i ? 520 : 240} y={210} width={240} height={64} rx={14} fill={C.card} stroke={C.line} strokeWidth={3} />
            <Txt c={c} x={i ? 640 : 360} y={250} s={24}>
              {t}
            </Txt>
          </g>
        );
      })}
      <Txt c={c} x={500} y={326} s={24} col={C.mute} o={c.k(3)}>
        AI · Figma · Canva
      </Txt>
      <Txt c={c} x={500} y={400} s={30} col={C.e} o={c.k(4)}>
        modern problem, modern solution
      </Txt>
    </>
  );
};

// a good candidate in front of HR: everything fine, one gap -> no job; whose fault?
const reject = (c: Ctx) => {
  const no = c.k(3);
  return (
    <>
      <g {...appear(c.k(0))}>
        <Box x={770} y={170} w={260} h={170} />
        <Txt c={c} x={770} y={160} s={34} wt={700}>
          HR
        </Txt>
        <Txt c={c} x={770} y={210} s={24} col={C.mute}>
          doesn't get it
        </Txt>
      </g>
      <g {...appear(c.k(1))}>
        <Person c={c} x={230} y={150} r={52} col={C.e} />
        <rect x={110} y={240} width={240} height={52} rx={26} fill="rgba(166,227,161,0.12)" stroke={C.ok} strokeWidth={3} />
        <Txt c={c} x={230} y={274} s={22} col={C.ok}>
          everything good
        </Txt>
      </g>
      <g {...appear(c.k(2))}>
        <Arrow x1={330} x2={620} y={170} />
        <rect x={400} y={118} width={150} height={34} rx={17} fill="none" stroke={C.mute} strokeWidth={2} strokeDasharray="5 6" />
        <Txt c={c} x={475} y={142} s={20} col={C.mute}>
          career gap
        </Txt>
      </g>
      <g {...appear(no)}>
        <rect x={680} y={290} width={180} height={56} rx={28} fill="rgba(255,138,128,0.12)" stroke={C.pos} strokeWidth={3} />
        <Txt c={c} x={770} y={326} s={26} col={C.pos}>
          no job
        </Txt>
      </g>
      <Txt c={c} x={500} y={410} s={30} col={C.mute} o={c.k(4)}>
        whose fault is that?
      </Txt>
    </>
  );
};

// ---- How Computers Work, Day 3: binary -> switches -> transistors -> logic gates ----

const Switch: React.FC<{x: number; y: number; on: number; w?: number; o?: number}> = ({x, y, on, w = 120, o = 1}) => (
  <g opacity={o}>
    <path d={`M${x - w},${y} L${x - w / 2},${y} M${x + w / 2},${y} L${x + w},${y}`} stroke={C.line} strokeWidth={4} fill="none" />
    <circle cx={x - w / 2} cy={y} r={6} fill={C.ink} />
    <circle cx={x + w / 2} cy={y} r={6} fill={C.ink} />
    <line
      x1={x - w / 2}
      y1={y}
      x2={x - w / 2 + w * Math.cos(-0.55 * (1 - on))}
      y2={y + w * Math.sin(-0.55 * (1 - on))}
      stroke={on > 0.5 ? C.e : C.ink}
      strokeWidth={5}
      strokeLinecap="round"
    />
  </g>
);

// 0 and 1; 0 = an open switch (off), 1 = a closed one (on)
const binary = (c: Ctx) => (
  <>
    {[0, 1].map((i) => {
      const x = i ? 710 : 290;
      const a = c.k(i + 1);
      return (
        <g key={i} opacity={c.k(0)}>
          <Txt c={c} x={x} y={130} s={100} wt={700} col={i && a > 0.5 ? C.e : C.ink}>
            {String(i)}
          </Txt>
          <Switch x={x} y={250} on={i ? a : 0} w={100} o={0.3 + 0.7 * a} />
          <Txt c={c} x={x} y={340} s={30} col={i ? C.e : C.mute} o={a}>
            {i ? 'on' : 'off'}
          </Txt>
        </g>
      );
    })}
    <Txt c={c} x={500} y={425} s={26} col={C.mute} o={c.k(2)}>
      the whole electronics industry runs on these two
    </Txt>
  </>
);

// one switch -> many -> wired in series and in parallel -> a network
const GRID = [0, 1, 2].flatMap((r) => [0, 1, 2, 3, 4].map((col) => ({r, col, x: 180 + col * 160, y: 110 + r * 110})));
const network = (c: Ctx) => {
  const many = c.k(1, 1.0);
  const live = c.k(4, 0.6);
  return (
    <>
      {[0, 1, 2].map((r) => (
        <line key={r} x1={100} x2={100 + 800 * c.k(2, 0.9)} y1={110 + r * 110} y2={110 + r * 110} stroke={C.line} strokeWidth={3} />
      ))}
      {[100, 900].map((x) => (
        <line key={x} x1={x} x2={x} y1={110} y2={110 + 220 * c.k(3, 0.7)} stroke={C.line} strokeWidth={3} />
      ))}
      {GRID.map((g, i) => {
        const first = g.r === 1 && g.col === 2;
        const a = first ? c.k(0) : clamp(many * GRID.length - i);
        return (
          <g key={i} opacity={a}>
            <rect x={g.x - 34} y={g.y - 20} width={68} height={40} rx={10} fill="rgba(14,14,16,0.95)" stroke={live > 0.5 ? C.e : C.ink} strokeWidth={3} />
            <circle cx={g.x} cy={g.y} r={6} fill={live > 0.5 ? C.e : C.mute} />
          </g>
        );
      })}
      {[0, 1, 2].flatMap((r) =>
        [0, 1, 2].map((j) => {
          const x = wrap(100 + j * 270 + 140 * c.T + r * 90, 100, 900);
          return <circle key={`${r}${j}`} cx={x} cy={110 + r * 110} r={6} fill={C.e} opacity={live * edge(x, 100, 900, 40)} />;
        }),
      )}
      <Txt c={c} x={500} y={410} s={30} col={C.e} o={live * (1 - c.k(5, 0.3))}>
        a network of switches
      </Txt>
      <Txt c={c} x={500} y={410} s={30} col={C.ink} o={c.k(5)}>
        = the whole electronics industry
      </Txt>
    </>
  );
};

// transistors: input from the one behind, forward to the next; a chain of them = a chip -> a computer
const TX = [200, 400, 600, 800];
const transistor = (c: Ctx) => {
  const y = 200;
  const t1 = c.k(1, 0.6);
  const t2 = c.k(2, 0.6);
  const loop = c.k(3, 0.5);
  const x = lerp(lerp(60, TX[0], t1), TX[1], t2);
  return (
    <>
      <line x1={60} x2={940} y1={y} y2={y} stroke={C.line} strokeWidth={3} opacity={c.k(0)} />
      {TX.map((tx, i) => {
        const a = i === 0 ? c.k(0) : i === 1 ? c.k(2, 0.4) : clamp(c.k(3, 0.8) * 2 - (i - 2));
        return (
          <g key={tx} opacity={a}>
            <Box x={tx} y={y} w={120} h={76} r={14} fill="rgba(14,14,16,0.95)" col={C.ink} />
            <Txt c={c} x={tx} y={y + 8} s={20} col={C.mute}>
              T{i + 1}
            </Txt>
          </g>
        );
      })}
      <Txt c={c} x={TX[0]} y={y - 62} s={24} col={C.e} o={c.k(0) * (1 - c.k(3, 0.3))}>
        transistor
      </Txt>
      <circle cx={x} cy={y} r={10} fill={C.e} opacity={t1 * (1 - loop)} />
      {[0, 1, 2, 3, 4].map((j) => {
        const px = wrap(60 + j * 176 + 160 * c.T, 60, 940);
        return <circle key={j} cx={px} cy={y} r={8} fill={C.e} opacity={loop * edge(px, 60, 940, 40)} />;
      })}
      <rect
        x={110}
        y={120}
        width={780}
        height={160}
        rx={24}
        fill="none"
        stroke={C.ok}
        strokeWidth={3}
        strokeDasharray="10 8"
        opacity={c.k(4)}
      />
      <Txt c={c} x={500} y={320} s={28} col={C.ok} o={c.k(4)}>
        a chip
      </Txt>
      <Txt c={c} x={500} y={400} s={28} col={C.ink} o={c.k(5)}>
        chips → a computer
      </Txt>
    </>
  );
};

// why only 0/1: voltage can be anything; 50 = on, 49 = off is fragile -> just two states
const vx = (v: number) => 130 + (v / 60) * 640;
const voltage = (c: Ctx) => {
  const show = 1 - c.k(5, 0.5);
  const ptr = c.k(2);
  const v = lerp(50, 49, c.k(3, 0.6));
  const on = ptr * (1 - c.k(3, 0.3));
  return (
    <>
      <g opacity={c.k(0) * show}>
        <Txt c={c} x={130} y={110} s={22} col={C.mute} a="start">
          voltage
        </Txt>
        <line x1={vx(0)} x2={vx(60)} y1={200} y2={200} stroke={C.line} strokeWidth={4} />
        {[0, 1, 20, 30, 50].map((n, i) => (
          <g key={n} opacity={clamp(c.k(1, 1.0) * 5 - i)}>
            <line x1={vx(n)} x2={vx(n)} y1={190} y2={210} stroke={C.mute} strokeWidth={3} />
            <Txt c={c} x={vx(n)} y={248} s={22} col={C.mute}>
              {String(n)}
            </Txt>
          </g>
        ))}
        <g opacity={ptr}>
          <path d={`M${vx(v)},180 l-12,-22 h24 z`} fill={on > 0.5 ? C.e : C.pos} />
          <Txt c={c} x={vx(v)} y={140} s={26} col={on > 0.5 ? C.e : C.pos} wt={700}>
            {c.k(3) > 0.5 ? '49' : '50'}
          </Txt>
        </g>
        <circle cx={880} cy={200} r={44} fill={on > 0.5 ? '#FFE28C' : 'rgba(14,14,16,0.95)'} stroke={C.ink} strokeWidth={3} opacity={ptr} />
        <Txt c={c} x={880} y={278} s={24} col={on > 0.5 ? C.e : C.pos} o={ptr}>
          {on > 0.5 ? 'on' : 'off'}
        </Txt>
        <Txt c={c} x={500} y={360} s={30} col={C.pos} o={c.k(4)}>
          too complicated
        </Txt>
      </g>
      {['0 = off', '1 = on'].map((t, i) => (
        <g key={t} {...appear(c.k(5))}>
          <rect x={i ? 530 : 230} y={170} width={240} height={90} rx={45} fill={C.card} stroke={i ? C.e : C.line} strokeWidth={3} />
          <Txt c={c} x={i ? 650 : 350} y={228} s={36} col={i ? C.e : C.ink} wt={700}>
            {t}
          </Txt>
        </g>
      ))}
      <Txt c={c} x={500} y={350} s={26} col={C.mute} o={c.k(5)}>
        just two numbers
      </Txt>
    </>
  );
};

// a logic gate: inputs in, output out; many of them = your chip
const logic = (c: Ctx) => {
  const inK = c.k(1, 0.6);
  const out = c.k(2, 0.5);
  return (
    <>
      <g {...appear(c.k(0))}>
        <path d="M440,130 h60 a70,70 0 0 1 0,140 h-60 z" fill="rgba(14,14,16,0.95)" stroke={C.ink} strokeWidth={4} />
        <Txt c={c} x={490} y={208} s={22} col={C.mute}>
          gate
        </Txt>
        {[170, 230].map((y) => (
          <line key={y} x1={240} x2={440} y1={y} y2={y} stroke={C.line} strokeWidth={4} />
        ))}
        <line x1={570} x2={780} y1={200} y2={200} stroke={C.line} strokeWidth={4} />
      </g>
      {[170, 230].map((y, i) => (
        <g key={y} opacity={inK}>
          <circle cx={lerp(240, 430, inK)} cy={y} r={9} fill={C.e} />
          <Txt c={c} x={220} y={y + 9} s={26} a="end" col={C.e}>
            {i ? '0' : '1'}
          </Txt>
        </g>
      ))}
      <Txt c={c} x={200} y={110} s={22} col={C.mute} o={inK}>
        input
      </Txt>
      <circle cx={lerp(580, 770, out)} cy={200} r={9} fill={C.e} opacity={out} />
      <Txt c={c} x={800} y={209} s={26} a="start" col={C.e} o={out}>
        {'0/1'}
      </Txt>
      <Txt c={c} x={780} y={160} s={22} col={C.mute} o={out}>
        output
      </Txt>
      <Txt c={c} x={500} y={390} s={28} col={C.ok} o={c.k(3)}>
        logic gates → your chips
      </Txt>
    </>
  );
};

// one big network of gates; every task you do lights a line back to it
const TASKS = [
  {t: 'add', x: 170, y: 90},
  {t: 'delete', x: 830, y: 90},
  {t: 'store data', x: 170, y: 320},
  {t: 'show on screen', x: 830, y: 320},
];
const tasks = (c: Ctx) => (
  <>
    {TASKS.map((k, i) => {
      const a = c.k(i + 1);
      return (
        <g key={k.t} opacity={a}>
          <line x1={500} y1={205} x2={k.x} y2={k.y} stroke={c.k(5) > 0.5 ? C.e : C.line} strokeWidth={3} />
          <Box x={k.x} y={k.y} w={k.t.length > 8 ? 240 : 180} h={64} r={32} fill="rgba(14,14,16,0.95)" />
          <Txt c={c} x={k.x} y={k.y + 9} s={24}>
            {k.t}
          </Txt>
        </g>
      );
    })}
    <g {...appear(c.k(0))}>
      <Box x={500} y={205} w={240} h={100} col={C.e} fill="rgba(14,14,16,0.95)" />
      <Txt c={c} x={500} y={214} s={28}>
        logic gates
      </Txt>
    </g>
    <Txt c={c} x={500} y={430} s={26} col={C.mute} o={c.k(5)}>
      all of it runs on logic gates
    </Txt>
  </>
);

// Charles Babbage's machine: add, subtract, multiply
const babbage = (c: Ctx) => (
  <>
    <g {...appear(c.k(0))}>
      <Txt c={c} x={500} y={110} s={22} col={C.mute}>
        the first computer
      </Txt>
      <Txt c={c} x={500} y={160} s={40} wt={700}>
        Charles Babbage
      </Txt>
    </g>
    {['+', '−', '×'].map((s, i) => (
      <g key={s} {...appear(c.k(i + 1))}>
        <circle cx={300 + i * 200} cy={290} r={58} fill={C.card} stroke={C.e} strokeWidth={3} />
        <Txt c={c} x={300 + i * 200} y={310} s={60} col={C.e} wt={700}>
          {s}
        </Txt>
      </g>
    ))}
  </>
);

// today: internet, songs, movies - all on the same gates
const today = (c: Ctx) => {
  const xs = [220, 500, 780];
  return (
    <>
      {['internet', 'songs', 'movies'].map((n, i) => (
        <g key={n} {...appear(c.k(i))}>
          <Box x={xs[i]} y={150} w={200} h={150} />
          {i === 0 ? (
            <g stroke={C.e} strokeWidth={3} fill="none">
              <circle cx={xs[i]} cy={130} r={34} />
              <ellipse cx={xs[i]} cy={130} rx={14} ry={34} />
              <line x1={xs[i] - 34} x2={xs[i] + 34} y1={130} y2={130} />
            </g>
          ) : i === 1 ? (
            <g stroke={C.e} strokeWidth={4} fill="none">
              <path d={`M${xs[i] - 8},150 V100 l34,-8 V140`} />
              <circle cx={xs[i] - 20} cy={152} r={12} fill={C.e} />
              <circle cx={xs[i] + 14} cy={142} r={12} fill={C.e} />
            </g>
          ) : (
            <path d={`M${xs[i] - 18},100 L${xs[i] + 26},130 L${xs[i] - 18},160 Z`} fill="none" stroke={C.e} strokeWidth={4} />
          )}
          <Txt c={c} x={xs[i]} y={205} s={24}>
            {n}
          </Txt>
        </g>
      ))}
      <g opacity={c.k(3)}>
        {xs.map((x) => (
          <line key={x} x1={x} x2={x} y1={228} y2={300} stroke={C.e} strokeWidth={3} />
        ))}
        <Box x={500} y={340} w={700} h={72} col={C.e} />
        <Txt c={c} x={500} y={350} s={28}>
          logic gates
        </Txt>
      </g>
    </>
  );
};

const SCENES: Record<string, (c: Ctx, steps: Steps) => React.ReactNode> = {
  stack, three, conductor, insulator, spectrum, direction, silicon, types, doping, junction, gate,
  live, feed, reach, compare, money, interview, cost, habit,
  verdict, crowd, paths, count, day, free, mission,
  versus, mirror, explore, footprints, energy, choose, follow, ways,
  gap, abroad, fill, reject,
  binary, network, transistor, voltage, logic, tasks, babbage, today,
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
