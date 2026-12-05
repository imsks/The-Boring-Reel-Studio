// Cinematic 3D documentary look (samples/cinematic-3d-documentary): near-black space, extended letter-spaced titles,
// metallic gold numbers, red failures, violet mono dates, slow camera drift. 3D is projected by hand into SVG/CSS,
// so every frame stays deterministic. Text markup: *gold*  ~red~  ^violet^.
import React, {useMemo} from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import {clamp, countUp, easeInOut, easeOut, emWidth, lerp, pop, prog, rand} from '../anim';
import {Emoji, Icon} from '../primitives';
import type {Theme} from '../theme';
import type {OverlayProps} from './types';

const S = (v: unknown, d = '') => (typeof v === 'string' ? v : d);
const N = (v: unknown, d: number) => (typeof v === 'number' ? v : d);
const L = <T,>(v: unknown): T[] => (Array.isArray(v) ? (v as T[]) : []);

const rgb = (c: string) => {
  const m = c.match(/^#([0-9a-f]{6})$/i);
  if (!m) return null;
  const n = parseInt(m[1], 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
};
export const alpha = (c: string, a: number) => {
  const v = rgb(c);
  return v ? `rgba(${v.join(',')},${a})` : c;
};
const shade = (c: string, k: number) => {
  const v = rgb(c);
  return v ? `rgb(${v.map((x) => Math.round(k >= 0 ? x + (255 - x) * k : x * (1 + k))).join(',')})` : c;
};
// metallic gradient text (light top, base middle, dark bottom)
const metal = (c: string): React.CSSProperties => ({
  backgroundImage: `linear-gradient(180deg, ${shade(c, 0.72)} 0%, ${c} 50%, ${shade(c, -0.42)} 100%)`,
  WebkitBackgroundClip: 'text',
  backgroundClip: 'text',
  color: 'transparent',
  WebkitTextFillColor: 'transparent',
});

// gold/accent, red/danger, alt/violet, muted, ok/green, white (default) or any CSS colour
export const tone = (theme: Theme, c?: string) => {
  switch (c) {
    case 'gold':
    case 'accent':
      return theme.accent;
    case 'red':
    case 'danger':
      return theme.danger;
    case 'alt':
    case 'violet':
    case 'purple':
      return theme.alt;
    case 'muted':
      return theme.muted;
    case 'ok':
    case 'green':
      return theme.ok;
    case undefined:
    case '':
    case 'white':
      return theme.text;
    default:
      return c;
  }
};
const glow = (theme: Theme, c: string, a = 0.32, r = 30) => `drop-shadow(0 0 ${r}px ${alpha(tone(theme, c), a)})`;

// extended caps (Archivo 125% wdth, 800-900) run ~32% wider than the Montserrat table in anim.ts, plus tracking
const wideEm = (s: string, track: number) => emWidth(s) * 1.32 + track * s.replace(/[*~^]/g, '').length;
export const fitWide = (s: string, size: number, maxW: number, track = 0.04) => Math.min(size, maxW / Math.max(0.5, wideEm(s, track)));

const MARK: Record<string, string> = {'*': 'gold', '~': 'red', '^': 'alt'};
const Segs: React.FC<{text: string; theme: Theme; base?: string; flat?: boolean; outline?: number}> = ({text, theme, base, flat, outline}) => (
  <>
    {text
      .split(/(\*[^*]+\*|~[^~]+~|\^[^^]+\^)/g)
      .filter(Boolean)
      .map((p, i) => {
        const m = MARK[p[0]] && p.length > 2 && p.endsWith(p[0]) ? p[0] : '';
        const c = tone(theme, m ? MARK[m] : base);
        const style: React.CSSProperties = outline
          ? {color: 'transparent', WebkitTextStroke: `${outline}px ${c}`}
          : flat
            ? {color: c}
            : metal(c);
        return (
          <span key={i} style={style}>
            {m ? p.slice(1, -1) : p}
          </span>
        );
      })}
  </>
);
const plain = (s: string) => s.replace(/[*~^]/g, '');

export const Mono: React.FC<{theme: Theme; text: string; color?: string; size?: number; k?: number; dot?: boolean; style?: React.CSSProperties}> = ({
  theme,
  text,
  color = 'alt',
  size = 26,
  k = 1,
  dot,
  style,
}) => {
  const c = tone(theme, color);
  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        gap: size * 0.55,
        fontFamily: theme.mono,
        fontWeight: 600,
        fontSize: size,
        letterSpacing: '0.26em',
        textTransform: 'uppercase',
        whiteSpace: 'nowrap',
        color: c,
        opacity: k,
        transform: `translateY(${(1 - k) * 12}px)`,
        ...style,
      }}
    >
      {dot ? <span style={{width: size * 0.36, height: size * 0.36, borderRadius: 99, background: c, boxShadow: `0 0 14px ${c}`}} /> : null}
      <span style={{marginRight: '-0.26em'}}>{text}</span>
    </div>
  );
};

// ---------- backdrop ----------

const NOISE =
  "url(\"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='240' height='240'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='2' stitchTiles='stitch'/><feColorMatrix type='saturate' values='0'/></filter><rect width='100%' height='100%' filter='url(%23n)'/></svg>\")";

// deep-space backdrop: blue/violet nebula drift + three parallax star layers
export const Space: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const t = frame / fps;
  const stars = useMemo(
    () =>
      Array.from({length: 260}, (_, i) => ({
        x: rand(i * 5 + 1) * width,
        y: rand(i * 5 + 2) * height,
        r: 0.6 + 1.9 * Math.pow(rand(i * 5 + 3), 4),
        ph: rand(i * 5 + 4) * 6.28,
        layer: i % 3,
      })),
    [width, height],
  );
  const speed = [3, 6, 11];
  return (
    <AbsoluteFill style={{background: 'radial-gradient(ellipse 120% 85% at 50% 36%, #0C1628 0%, #060A14 42%, #020306 100%)'}}>
      <AbsoluteFill
        style={{
          background: `radial-gradient(circle at ${28 + 5 * Math.sin(t * 0.05)}% ${26 + 4 * Math.cos(t * 0.04)}%, rgba(64,96,200,0.16), transparent 40%), radial-gradient(circle at ${76 - 4 * Math.sin(t * 0.03)}% ${72 + 3 * Math.sin(t * 0.05)}%, rgba(124,74,200,0.13), transparent 44%)`,
        }}
      />
      <svg width={width} height={height} style={{position: 'absolute', inset: 0}}>
        {stars.map((s, i) => {
          const y = (((s.y - t * speed[s.layer]) % height) + height) % height;
          const tw = 0.55 + 0.45 * Math.sin(t * 1.4 + s.ph);
          return <circle key={i} cx={s.x} cy={y} r={s.r} fill="#DCE6FF" opacity={(0.25 + 0.6 * tw) * (s.layer === 2 ? 1 : 0.65)} />;
        })}
      </svg>
    </AbsoluteFill>
  );
};

// vignette + moving film grain over the whole frame
export const SpaceTop: React.FC = () => {
  const frame = useCurrentFrame();
  return (
    <>
      <AbsoluteFill style={{background: 'radial-gradient(ellipse 92% 80% at 50% 46%, transparent 60%, rgba(0,0,0,0.6) 100%)'}} />
      <AbsoluteFill
        style={{
          backgroundImage: NOISE,
          backgroundSize: '240px 240px',
          backgroundPosition: `${Math.floor(rand(frame) * 240)}px ${Math.floor(rand(frame + 77) * 240)}px`,
          opacity: 0.07,
          mixBlendMode: 'screen',
        }}
      />
    </>
  );
};

// ---------- type ----------

// Extended letter-spaced title that tracks in out of a blur. kicker/sub = small mono lines.
export const CTitle: React.FC<OverlayProps> = ({o, t, dur, theme}) => {
  const size = N(o.size, 84);
  const track = N(o.tracking, 0.05);
  const maxW = N(o.maxWidth, 960);
  const base = S(o.color, 'white');
  const delay = N(o.delay, 0.05);
  const reveal = N(o.reveal, 0.8);
  const align = S(o.align, 'center');
  const outline = o.outline === true ? Math.max(2, size * 0.022) : 0;
  const push = 1 + N(o.drift, 0.03) * easeInOut(prog(t, 0, dur));
  const lines = S(o.text).split('\n');
  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: align === 'left' ? 'flex-start' : align === 'right' ? 'flex-end' : 'center',
        width: maxW,
        transform: `scale(${push})`,
      }}
    >
      {o.kicker ? (
        <Mono
          theme={theme}
          text={S(o.kicker)}
          color={S(o.kickerColor, 'alt')}
          size={N(o.kickerSize, 26)}
          k={easeOut(prog(t, 0, 0.45))}
          dot={o.dot !== false}
          style={{marginBottom: 18}}
        />
      ) : null}
      {lines.map((ln, i) => {
        const lk = easeOut(prog(t, delay + i * 0.12, reveal));
        const ls = lerp(track + 0.3, track, lk);
        return (
          <div
            key={i}
            style={{
              fontFamily: theme.display,
              fontStretch: '125%',
              fontWeight: N(o.weight, 800),
              fontSize: fitWide(ln, size, maxW, track),
              lineHeight: 1.1,
              letterSpacing: `${ls}em`,
              paddingLeft: align === 'center' ? `${ls}em` : 0,
              textTransform: o.upper === false ? 'none' : 'uppercase',
              whiteSpace: 'nowrap',
              opacity: clamp(lk * 1.4),
              filter: `blur(${(1 - lk) * 10}px) ${glow(theme, ln.includes('*') ? 'gold' : ln.includes('~') ? 'red' : base, 0.26)}`,
            }}
          >
            <Segs text={ln} theme={theme} base={base} flat={o.flat === true} outline={outline} />
          </div>
        );
      })}
      {o.sub ? (
        <Mono
          theme={theme}
          text={S(o.sub)}
          color={S(o.subColor, 'muted')}
          size={N(o.subSize, 24)}
          k={easeOut(prog(t, delay + 0.4, 0.5))}
          style={{marginTop: 22}}
        />
      ) : null}
    </div>
  );
};

const scramble = (s: string, k: number, frame: number) =>
  k >= 1 ? s : s.replace(/\d/g, (_d: string, i: number) => String(Math.floor(rand(frame * 13 + i * 7) * 10)));

// Big metallic number: count-up (default), scramble (digits roll like an ID being decoded) or static; outline = hollow
export const CNum: React.FC<OverlayProps> = ({o, t, dur, theme}) => {
  const frame = useCurrentFrame();
  const value = S(o.value);
  const delay = N(o.delay, 0.1);
  const ck = prog(t, delay, N(o.countDur, 1.0));
  const shown = o.scramble === true ? scramble(value, ck, frame) : o.countUp === false ? value : countUp(value, ck);
  const color = S(o.color, 'gold');
  const size = fitWide(value, N(o.size, 230), N(o.maxWidth, 960), 0.02);
  const ek = easeOut(prog(t, 0, 0.5));
  const push = 1 + N(o.drift, 0.04) * easeInOut(prog(t, 0, dur));
  const c = tone(theme, color);
  return (
    <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', transform: `scale(${push})`}}>
      {o.kicker ? (
        <Mono theme={theme} text={S(o.kicker)} color={S(o.kickerColor, 'muted')} size={N(o.kickerSize, 28)} k={ek} style={{marginBottom: 14}} />
      ) : null}
      <div
        style={{
          fontFamily: theme.display,
          fontStretch: '125%',
          fontWeight: 900,
          fontSize: size,
          lineHeight: 1,
          letterSpacing: '0.02em',
          fontVariantNumeric: 'tabular-nums',
          whiteSpace: 'nowrap',
          opacity: ek,
          filter: `blur(${(1 - ek) * 14}px) ${glow(theme, color, 0.34, 44)}`,
        }}
      >
        <span style={o.outline === true ? {color: 'transparent', WebkitTextStroke: `${Math.max(3, size * 0.016)}px ${c}`} : metal(c)}>{shown}</span>
      </div>
      {o.label ? (
        <div
          style={{
            fontFamily: theme.display,
            fontStretch: '125%',
            fontWeight: 800,
            fontSize: fitWide(S(o.label), N(o.labelSize, 54), 960, 0.14),
            letterSpacing: '0.14em',
            paddingLeft: '0.14em',
            textTransform: 'uppercase',
            whiteSpace: 'nowrap',
            marginTop: 10,
            opacity: easeOut(prog(t, delay + 0.3, 0.5)),
          }}
        >
          <Segs text={S(o.label)} theme={theme} base={S(o.labelColor, 'white')} />
        </div>
      ) : null}
      {o.sub ? (
        <Mono theme={theme} text={S(o.sub)} color={S(o.subColor, 'muted')} size={N(o.subSize, 24)} k={easeOut(prog(t, delay + 0.6, 0.5))} style={{marginTop: 24}} />
      ) : null}
    </div>
  );
};

// A word whose chosen letters light up one by one (counting letters), with a running count underneath
export const Spell: React.FC<OverlayProps> = ({o, t, T, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const text = S(o.text, 'STRAWBERRY');
  const track = 0.06;
  const size = fitWide(text, N(o.size, 150), N(o.maxWidth, 960), track);
  const marks = L<{i: number; at: number}>(o.marks);
  const ek = easeOut(prog(t, 0, 0.6));
  const lit = marks.filter((m) => T >= m.at).length;
  const last = lit ? marks.filter((m) => T >= m.at).sort((a, b) => b.at - a.at)[0].at : 0;
  const nk = lit ? pop(frame, fps, last - o.s, 280, 12) : 0;
  return (
    <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 34}}>
      {o.kicker ? <Mono theme={theme} text={S(o.kicker)} color={S(o.kickerColor, 'muted')} size={26} k={ek} /> : null}
      <div
        style={{
          display: 'flex',
          fontFamily: theme.display,
          fontStretch: '125%',
          fontWeight: 900,
          fontSize: size,
          lineHeight: 1,
          letterSpacing: `${track}em`,
          paddingLeft: `${track}em`,
          opacity: ek,
          filter: `blur(${(1 - ek) * 10}px)`,
        }}
      >
        {text.split('').map((ch, i) => {
          const m = marks.find((x) => x.i === i);
          const mk = m ? easeOut(prog(T, m.at, 0.25)) : 0;
          const sp = m && T >= m.at ? pop(frame, fps, m.at - o.s, 260, 11) : 0;
          return (
            <span
              key={i}
              style={{
                position: 'relative',
                display: 'inline-block',
                transform: `translateY(${-mk * size * 0.06}px) scale(${1 + 0.16 * sp * (1 - mk * 0.5)})`,
                ...(mk > 0 ? metal(theme.accent) : {color: lit && o.dim !== false ? alpha(theme.text, 0.32) : theme.text}),
                filter: mk > 0 ? `drop-shadow(0 0 ${26 * mk}px ${alpha(theme.accent, 0.6)})` : undefined,
              }}
            >
              {ch}
              {m ? (
                <span
                  style={{
                    position: 'absolute',
                    left: '8%',
                    right: '22%',
                    bottom: -size * 0.16,
                    height: size * 0.05,
                    borderRadius: 9,
                    background: theme.accent,
                    opacity: mk,
                    transform: `scaleX(${mk})`,
                  }}
                />
              ) : null}
            </span>
          );
        })}
      </div>
      {o.count !== false && marks.length ? (
        <div style={{display: 'flex', alignItems: 'baseline', gap: 22, opacity: lit ? 1 : 0, marginTop: 18}}>
          <Mono theme={theme} text={S(o.countLabel, 'count')} color="muted" size={26} />
          <div
            style={{
              fontFamily: theme.display,
              fontStretch: '125%',
              fontWeight: 900,
              fontSize: N(o.countSize, 120),
              lineHeight: 1,
              transform: `scale(${0.8 + 0.2 * nk})`,
              ...metal(theme.accent),
              filter: glow(theme, 'gold', 0.4, 36),
            }}
          >
            {lit}
          </div>
        </div>
      ) : null}
    </div>
  );
};

// ---------- 3D planet / embedding cloud ----------

type V3 = [number, number, number];
const rotY = (p: V3, a: number): V3 => [p[0] * Math.cos(a) + p[2] * Math.sin(a), p[1], -p[0] * Math.sin(a) + p[2] * Math.cos(a)];
const rotX = (p: V3, a: number): V3 => [p[0], p[1] * Math.cos(a) - p[2] * Math.sin(a), p[1] * Math.sin(a) + p[2] * Math.cos(a)];
const rotZ = (p: V3, a: number): V3 => [p[0] * Math.cos(a) - p[1] * Math.sin(a), p[0] * Math.sin(a) + p[1] * Math.cos(a), p[2]];
const FOV = 3.4;
const proj = (p: V3, r: number) => {
  const s = FOV / (FOV - p[2]);
  return {x: p[0] * r * s, y: p[1] * r * s, z: p[2], s};
};
const gauss = (i: number) => Math.sqrt(-2 * Math.log(Math.max(1e-6, rand(i)))) * Math.cos(2 * Math.PI * rand(i + 0.5));

type GP = {p: V3; b: number; c: number};
// fibonacci sphere masked by smooth 3D noise into "continents" of city lights
const planetPts = (n: number, seed: number): GP[] => {
  const out: GP[] = [];
  const ga = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < n; i++) {
    const y = 1 - (2 * (i + 0.5)) / n;
    const rr = Math.sqrt(1 - y * y);
    const x = Math.cos(ga * i) * rr;
    const z = Math.sin(ga * i) * rr;
    const land =
      Math.sin(x * 2.3 + seed) * Math.cos(y * 2.1 - 0.4) +
      0.9 * Math.sin(z * 2.7 + y * 1.6 + seed * 0.5) +
      0.5 * Math.cos(x * 4.9 - z * 3.8 + seed) +
      0.3 * Math.sin(y * 7.3 + x * 5.1 - seed);
    if (land < 0.3 || Math.abs(y) > 0.86) continue;
    const j = 0.018;
    const q: V3 = [x + (rand(i * 3 + seed) - 0.5) * j, y + (rand(i * 3 + 1 + seed) - 0.5) * j, z + (rand(i * 3 + 2 + seed) - 0.5) * j];
    const m = Math.hypot(q[0], q[1], q[2]);
    const city = 0.55 + 0.45 * (0.5 + 0.5 * Math.sin(x * 9.7 + y * 7.3 + z * 8.1 + seed));
    out.push({p: [q[0] / m, q[1] / m, q[2] / m], b: (0.35 + 0.65 * Math.pow(rand(i * 7 + seed), 1.6)) * city, c: 0});
  }
  return out;
};
// gaussian clusters in a ball (embedding space)
const cloudPts = (n: number, k: number, seed: number) => {
  const centers: V3[] = Array.from({length: k}, (_, i) => {
    const a = rand(seed + i * 11) * Math.PI * 2;
    const b = Math.acos(2 * rand(seed + i * 13) - 1);
    const d = 0.38 + 0.38 * rand(seed + i * 17);
    return [Math.sin(b) * Math.cos(a) * d, Math.cos(b) * d, Math.sin(b) * Math.sin(a) * d];
  });
  const pts: GP[] = Array.from({length: n}, (_, i) => {
    const c = i % k;
    const cc = centers[c];
    const sp = 0.16;
    return {p: [cc[0] + gauss(i * 3 + seed) * sp, cc[1] + gauss(i * 3 + 1 + seed) * sp, cc[2] + gauss(i * 3 + 2 + seed) * sp], b: 0.4 + 0.6 * rand(i * 5 + seed), c};
  });
  return {pts, centers};
};

type Ring = {r?: number; tilt?: number; yaw?: number; speed?: number; sats?: number};
const RINGS: Ring[] = [
  {r: 1.42, tilt: 74, yaw: 16, speed: 0.32, sats: 1},
  {r: 1.78, tilt: 66, yaw: -30, speed: -0.2, sats: 1},
];
type Query = {at?: number; k?: number; cluster?: number; labels?: string[]};

// mode planet: night-side globe of gold city lights + blue atmosphere, orbit rings with satellites.
// mode cloud: rotating clusters of points; query {at, k, labels} drops a point and beams to its k nearest neighbours.
export const Globe: React.FC<OverlayProps> = ({o, t, T, dur, theme}) => {
  const mode = S(o.mode, 'planet');
  const seed = N(o.seed, 3);
  const r = N(o.r, 300);
  const n = N(o.n, mode === 'cloud' ? 560 : 3200);
  const kc = N(o.clusters, 6);
  const q = (o.query ?? null) as Query | null;
  const qc = q ? N(q.cluster, 0) : 0;
  const qn = q ? N(q.k, 5) : 0;
  const data = useMemo(() => {
    const d = mode === 'cloud' ? cloudPts(n, kc, seed) : {pts: planetPts(n, seed), centers: [] as V3[]};
    const c = d.centers[qc] ?? ([0, 0, 0] as V3);
    const qp: V3 = [c[0] + 0.06, c[1] - 0.05, c[2] + 0.07];
    const near = qn
      ? d.pts
          .map((g, i) => ({i, dd: Math.hypot(g.p[0] - qp[0], g.p[1] - qp[1], g.p[2] - qp[2])}))
          .sort((a, b) => a.dd - b.dd)
          .slice(0, qn)
          .map((x) => x.i)
      : [];
    return {...d, qp, near};
  }, [mode, n, kc, seed, qc, qn]);
  const spin = N(o.phase, 0) + N(o.spin, 0.2) * t;
  const tilt = (N(o.tilt, 14) * Math.PI) / 180;
  const view = (p: V3) => rotX(rotY(p, spin), tilt);
  const ek = easeOut(prog(t, 0, 1.0));
  const push = lerp(0.9, 1, ek) * (1 + N(o.drift, 0.05) * easeInOut(prog(t, 0, dur)));
  const W = Math.round(r * N(o.canvas, 4));
  const cx = W / 2;
  const cy = W / 2;
  const id = `g${Math.round(o.s * 1000)}`;
  const R0 = r * (FOV / Math.sqrt(FOV * FOV - 1));
  const planet = mode === 'planet';

  const rings = (o.rings === undefined ? (planet ? RINGS : []) : L<Ring>(o.rings)).map((rg, ri) => {
    const R = N(rg.r, 1.5);
    const tl = (N(rg.tilt, 70) * Math.PI) / 180;
    const yw = (N(rg.yaw, 0) * Math.PI) / 180;
    const at = (a: number) => proj(rotX(rotZ(rotX([Math.cos(a) * R, 0, Math.sin(a) * R], tl), yw), tilt), r);
    const back: string[] = [];
    const front: string[] = [];
    let run: string[] = [];
    let side = at(0).z >= 0;
    for (let j = 0; j <= 180; j++) {
      const p = at((j / 180) * Math.PI * 2);
      const f = p.z >= 0;
      const pt = `${(cx + p.x).toFixed(1)} ${(cy + p.y).toFixed(1)}`;
      run.push(pt);
      if (f !== side) {
        (side ? front : back).push(`M${run.join(' L')}`);
        run = [pt];
        side = f;
      }
    }
    if (run.length > 1) (side ? front : back).push(`M${run.join(' L')}`);
    const sats = Array.from({length: N(rg.sats, 1)}, (_, si) => at(N(rg.speed, 0.3) * t + si * 2.1 + ri * 1.3));
    return {back, front, sats};
  });
  const sat = (p: {x: number; y: number; s: number}, key: string, dim: boolean) => (
    <g key={key} transform={`translate(${cx + p.x} ${cy + p.y}) scale(${p.s})`} opacity={dim ? 0.35 : 1}>
      <circle r={16} fill={alpha('#9CC3FF', 0.18)} />
      <rect x={-17} y={-3} width={12} height={6} fill="#8FB4FF" />
      <rect x={5} y={-3} width={12} height={6} fill="#8FB4FF" />
      <circle r={4.5} fill="#FFFFFF" />
    </g>
  );

  const pts = data.pts.map((g, i) => ({...proj(view(g.p), r), b: g.b, c: g.c, i})).sort((a, b) => a.z - b.z);
  const qa = q ? N(q.at, o.s + 1) : 1e9;
  const qk = easeOut(prog(T, qa, 0.45));
  const qpp = proj(view(data.qp), r);
  const hit = new Set(data.near);
  const PAL = [theme.alt, '#5EC8FF', theme.text, '#FF7AA8', '#7CF0C0', theme.accent];
  const labels = q ? L<string>(q.labels) : [];

  return (
    <svg width={W} height={W} viewBox={`0 0 ${W} ${W}`} style={{overflow: 'visible', transform: `scale(${push})`, opacity: ek}}>
      <defs>
        <radialGradient id={`${id}b`} cx="36%" cy="30%" r="78%">
          <stop offset="0" stopColor="#1B3358" />
          <stop offset="0.45" stopColor="#0A1630" />
          <stop offset="1" stopColor="#020409" />
        </radialGradient>
        <radialGradient id={`${id}a`} cx="50%" cy="50%" r="50%">
          <stop offset="0.8" stopColor="#4A86FF" stopOpacity="0" />
          <stop offset="0.905" stopColor="#5C9BFF" stopOpacity="0.55" />
          <stop offset="1" stopColor="#5C9BFF" stopOpacity="0" />
        </radialGradient>
        <radialGradient id={`${id}s`} cx="96%" cy="34%" r="62%">
          <stop offset="0" stopColor="#CFE3FF" stopOpacity="0.85" />
          <stop offset="0.22" stopColor="#6FA6FF" stopOpacity="0.35" />
          <stop offset="0.5" stopColor="#3A6BD6" stopOpacity="0" />
        </radialGradient>
        <filter id={`${id}f`} x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="3.2" />
        </filter>
      </defs>
      {rings.map((rg, i) => (
        <g key={`rb${i}`}>
          {rg.back.map((d, j) => (
            <path key={j} d={d} fill="none" stroke="rgba(150,185,255,0.22)" strokeWidth={1.6} />
          ))}
          {rg.sats.filter((p) => p.z < 0).map((p, j) => sat(p, `sb${i}${j}`, true))}
        </g>
      ))}
      {planet ? (
        <>
          <circle cx={cx} cy={cy} r={R0 * 1.16} fill={`url(#${id}a)`} />
          <circle cx={cx} cy={cy} r={R0} fill={`url(#${id}b)`} />
          <circle cx={cx} cy={cy} r={R0} fill={`url(#${id}s)`} />
          <g filter={`url(#${id}f)`}>
            {pts
              .filter((p) => p.z > 0.02)
              .map((p) => (
                <circle key={p.i} cx={cx + p.x} cy={cy + p.y} r={3.4 * p.b * p.s} fill={theme.accent} opacity={p.b * clamp((p.z - 0.02) / 0.3)} />
              ))}
          </g>
          {pts
            .filter((p) => p.z > 0.02)
            .map((p) => (
              <circle
                key={`c${p.i}`}
                cx={cx + p.x}
                cy={cy + p.y}
                r={(1.1 + 1.3 * p.b) * p.s}
                fill={p.b > 0.7 ? '#FFF1D0' : theme.accent}
                opacity={(0.4 + 0.6 * p.b) * clamp((p.z - 0.02) / 0.3)}
              />
            ))}
          <circle cx={cx} cy={cy} r={R0} fill="none" stroke="rgba(140,180,255,0.3)" strokeWidth={2} />
        </>
      ) : (
        <>
          <g filter={`url(#${id}f)`} opacity={1 - 0.5 * qk}>
            {pts.map((p) => (
              <circle key={p.i} cx={cx + p.x} cy={cy + p.y} r={4.4 * p.s} fill={PAL[p.c % PAL.length]} opacity={0.5 * p.b} />
            ))}
          </g>
          {pts.map((p) => {
            const on = hit.has(p.i) && qk > 0;
            return (
              <circle
                key={`c${p.i}`}
                cx={cx + p.x}
                cy={cy + p.y}
                r={(on ? 10 : 2.2 + 2.6 * p.b) * p.s}
                fill={on ? theme.accent : PAL[p.c % PAL.length]}
                opacity={on ? 1 : (0.3 + 0.7 * clamp((p.z + 1) / 2)) * (1 - 0.6 * qk)}
              />
            );
          })}
          {q && T >= qa
            ? data.near.map((pi, j) => {
                const tp = proj(view(data.pts[pi].p), r);
                const bk = easeOut(prog(T, qa + 0.25 + j * 0.12, 0.45));
                const x2 = lerp(qpp.x, tp.x, bk);
                const y2 = lerp(qpp.y, tp.y, bk);
                // retrieved labels sit in a tidy column beside the cloud, joined by leader lines
                const lx = r * N(o.labelX, 1.02);
                const ly = (j - (qn - 1) / 2) * 56;
                const lk = clamp((bk - 0.6) / 0.4);
                return (
                  <g key={`q${j}`}>
                    <line x1={cx + qpp.x} y1={cy + qpp.y} x2={cx + x2} y2={cy + y2} stroke={alpha(theme.accent, 0.25)} strokeWidth={9} />
                    <line x1={cx + qpp.x} y1={cy + qpp.y} x2={cx + x2} y2={cy + y2} stroke={theme.accent} strokeWidth={2.4} />
                    {labels[j] ? (
                      <g opacity={lk}>
                        <line x1={cx + tp.x} y1={cy + tp.y} x2={cx + lx - 14} y2={cy + ly - 9} stroke={alpha(theme.accent, 0.45)} strokeWidth={1.4} strokeDasharray="4 5" />
                        <text x={cx + lx} y={cy + ly} fill={theme.accent} fontFamily={theme.mono} fontWeight={700} fontSize={28} letterSpacing={2}>
                          {labels[j]}
                        </text>
                      </g>
                    ) : null}
                  </g>
                );
              })
            : null}
          {q && T >= qa ? (
            <g>
              <circle cx={cx + qpp.x} cy={cy + qpp.y} r={11 + 54 * (((T - qa) % 1.2) / 1.2)} fill="none" stroke={theme.alt} strokeWidth={2.5} opacity={1 - ((T - qa) % 1.2) / 1.2} />
              <circle cx={cx + qpp.x} cy={cy + qpp.y} r={11 * qk} fill={theme.alt} />
            </g>
          ) : null}
        </>
      )}
      {rings.map((rg, i) => (
        <g key={`rf${i}`}>
          {rg.front.map((d, j) => (
            <path key={j} d={d} fill="none" stroke="rgba(170,200,255,0.5)" strokeWidth={1.8} />
          ))}
          {rg.sats.filter((p) => p.z >= 0).map((p, j) => sat(p, `sf${i}${j}`, false))}
        </g>
      ))}
    </svg>
  );
};

// ---------- tokens ----------

type Tok = {text: string; id?: number | string; at?: number};
const PAL = ['#9D8CFF', '#5EC8FF', '#F4C45F', '#FF7AA8', '#7CF0C0', '#FF9F5A'];

// Text split into glowing token chips with their vocabulary ids; hl + hlAt spotlights chips and dims the rest
export const Tokens: React.FC<OverlayProps> = ({o, t, T, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const items = L<Tok>(o.items);
  const size = N(o.size, 54);
  const hl = L<number>(o.hl);
  const hk = easeOut(prog(T, N(o.hlAt, 1e9), 0.4));
  const idsAt = N(o.idsAt, -1);
  const countAt = N(o.countAt, o.s + 0.3 + items.length * N(o.stagger, 0.1));
  return (
    <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 40, width: N(o.w, 980)}}>
      {o.kicker ? <Mono theme={theme} text={S(o.kicker)} color={S(o.kickerColor, 'muted')} size={24} dot k={easeOut(prog(t, 0, 0.4))} /> : null}
      <div style={{display: 'flex', flexWrap: 'wrap', justifyContent: 'center', alignItems: 'flex-start', gap: `${size * 0.6}px ${size * 0.26}px`}}>
        {items.map((tk, i) => {
          const at = tk.at ?? o.s + 0.15 + i * N(o.stagger, 0.1);
          const k = T >= at ? pop(frame, fps, at - o.s, 230, 15) : 0;
          const isHl = hl.includes(i);
          const col = isHl && hk > 0 ? theme.accent : PAL[i % PAL.length];
          const dim = hl.length && !isHl ? 1 - 0.72 * hk : 1;
          const ik = idsAt < 0 ? easeOut(prog(T, at + 0.15, 0.3)) : easeOut(prog(T, idsAt + i * 0.05, 0.3));
          return (
            <div
              key={i}
              style={{
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: 12,
                opacity: clamp(k * 2) * dim,
                transform: `translateY(${(1 - k) * 34}px) scale(${(0.75 + 0.25 * k) * (isHl ? 1 + 0.16 * hk : 1)})`,
              }}
            >
              <div
                style={{
                  fontFamily: theme.mono,
                  fontWeight: 600,
                  fontSize: size,
                  lineHeight: 1.1,
                  color: theme.text,
                  whiteSpace: 'pre',
                  padding: `${size * 0.22}px ${size * 0.3}px`,
                  borderRadius: size * 0.24,
                  background: `linear-gradient(180deg, ${alpha(col, 0.24)}, ${alpha(col, 0.06)})`,
                  border: `2px solid ${alpha(col, 0.85)}`,
                  boxShadow: `0 0 ${isHl ? 18 + 44 * hk : 18}px ${alpha(col, isHl ? 0.22 + 0.4 * hk : 0.18)}`,
                }}
              >
                {tk.text}
              </div>
              {tk.id !== undefined ? (
                <div style={{fontFamily: theme.mono, fontWeight: 600, fontSize: size * 0.52, color: col, letterSpacing: '0.06em', opacity: ik}}>
                  {String(tk.id)}
                </div>
              ) : null}
            </div>
          );
        })}
      </div>
      {o.count ? (
        <div
          style={{
            fontFamily: theme.display,
            fontStretch: '125%',
            fontWeight: 800,
            fontSize: N(o.countSize, 44),
            letterSpacing: '0.14em',
            paddingLeft: '0.14em',
            textTransform: 'uppercase',
            whiteSpace: 'nowrap',
            opacity: easeOut(prog(T, countAt, 0.4)),
            filter: glow(theme, 'gold', 0.3, 26),
          }}
        >
          <Segs text={S(o.count)} theme={theme} />
        </div>
      ) : null}
    </div>
  );
};

// ---------- chat ----------

type Msg = {from?: string; text: string; at: number; cps?: number; badAt?: number; cite?: string; citeAt?: number};

// Minimal dark chat: user bubbles type in, AI bubbles think then stream; badAt = red verdict, cite = source chip
export const Chat: React.FC<OverlayProps> = ({o, t, T, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const msgs = L<Msg>(o.msgs);
  const w = N(o.w, 940);
  const size = N(o.size, 46);
  return (
    <div style={{width: w, display: 'flex', flexDirection: 'column', gap: 30}}>
      {o.title ? (
        <Mono theme={theme} text={S(o.title)} color={S(o.titleColor, 'alt')} size={24} dot k={easeOut(prog(t, 0, 0.4))} style={{justifyContent: 'flex-start'}} />
      ) : null}
      {msgs.map((m, i) => {
        if (T < m.at) return null;
        const lt = T - m.at;
        const user = m.from !== 'ai';
        const think = user ? 0 : N(o.think, 0.45);
        const cps = m.cps ?? (user ? 26 : 42);
        const raw = plain(m.text);
        const n = Math.max(0, Math.floor((lt - think) * cps));
        const done = n >= raw.length;
        const k = pop(frame, fps, m.at - o.s, 220, 16);
        const bad = m.badAt !== undefined && T >= m.badAt ? easeOut(prog(T, m.badAt, 0.3)) : 0;
        const bp = m.badAt !== undefined && T >= m.badAt ? pop(frame, fps, m.badAt - o.s, 260, 12) : 0;
        const citeAt = m.citeAt ?? m.at + think + raw.length / cps + 0.2;
        const ck = m.cite ? easeOut(prog(T, citeAt, 0.35)) : 0;
        return (
          <div
            key={i}
            style={{display: 'flex', flexDirection: 'column', alignItems: user ? 'flex-end' : 'flex-start', opacity: clamp(k * 2), transform: `translateY(${(1 - k) * 30}px)`}}
          >
            <div style={{display: 'flex', alignItems: 'flex-start', gap: 18, flexDirection: user ? 'row-reverse' : 'row'}}>
              {!user ? (
                <div
                  style={{
                    width: 64,
                    height: 64,
                    borderRadius: 99,
                    flexShrink: 0,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    background: 'radial-gradient(circle at 35% 30%, #2A2F3D, #0C0F16)',
                    border: `1.5px solid ${alpha(theme.accent, 0.5)}`,
                  }}
                >
                  <Icon name="sparkles" size={34} color={theme.accent} />
                </div>
              ) : null}
              <div
                style={{
                  position: 'relative',
                  maxWidth: w - 110,
                  padding: '24px 32px',
                  borderRadius: 30,
                  borderTopRightRadius: user ? 8 : 30,
                  borderTopLeftRadius: user ? 30 : 8,
                  background: user ? 'rgba(255,255,255,0.09)' : 'rgba(10,13,20,0.85)',
                  border: `1.5px solid ${bad > 0 ? alpha(theme.danger, 0.4 + 0.5 * bad) : user ? 'rgba(255,255,255,0.16)' : alpha(theme.accent, 0.3)}`,
                  boxShadow: bad > 0 ? `0 0 ${40 * bad}px ${alpha(theme.danger, 0.35)}` : '0 20px 50px rgba(0,0,0,0.45)',
                  fontFamily: theme.body,
                  fontWeight: 500,
                  fontSize: size,
                  lineHeight: 1.32,
                  color: bad > 0 ? shade(theme.danger, 0.35) : theme.text,
                }}
              >
                {!user && lt < think ? (
                  <span style={{display: 'inline-flex', gap: 10, padding: '8px 0'}}>
                    {[0, 1, 2].map((d) => (
                      <span key={d} style={{width: 12, height: 12, borderRadius: 9, background: theme.muted, opacity: 0.4 + 0.6 * Math.abs(Math.sin(lt * 7 - d * 0.7))}} />
                    ))}
                  </span>
                ) : done ? (
                  <Segs text={m.text} theme={theme} base={bad > 0 ? 'red' : 'white'} flat />
                ) : (
                  raw.slice(0, n)
                )}
                {bad > 0 ? (
                  <div
                    style={{
                      position: 'absolute',
                      right: -22,
                      top: -22,
                      width: 56,
                      height: 56,
                      borderRadius: 99,
                      background: theme.danger,
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      transform: `scale(${bp})`,
                      boxShadow: `0 0 30px ${alpha(theme.danger, 0.6)}`,
                    }}
                  >
                    <Icon name="x" size={36} color="#FFFFFF" stroke={3.4} />
                  </div>
                ) : null}
              </div>
            </div>
            {m.cite && ck > 0 ? (
              <div
                style={{
                  marginTop: 16,
                  marginLeft: user ? 0 : 82,
                  display: 'flex',
                  alignItems: 'center',
                  gap: 12,
                  padding: '12px 22px',
                  borderRadius: 999,
                  border: `1.5px solid ${alpha(theme.alt, 0.75)}`,
                  background: alpha(theme.alt, 0.14),
                  fontFamily: theme.mono,
                  fontWeight: 600,
                  fontSize: 26,
                  letterSpacing: '0.08em',
                  color: theme.alt,
                  opacity: ck,
                  transform: `scale(${lerp(0.7, 1, ck)})`,
                  transformOrigin: 'left center',
                }}
              >
                <Icon name="file-text" size={28} color={theme.alt} />
                {m.cite}
              </div>
            ) : null}
          </div>
        );
      })}
    </div>
  );
};

// ---------- context window ----------

const Corners: React.FC<{color: string; size?: number}> = ({color, size = 38}) => (
  <>
    {[
      [0, 0],
      [1, 0],
      [0, 1],
      [1, 1],
    ].map(([x, y], i) => {
      const st: React.CSSProperties = {position: 'absolute', width: size, height: size, borderColor: color, borderStyle: 'solid', borderWidth: 0, borderRadius: 8};
      if (x) st.right = -3;
      else st.left = -3;
      if (y) {
        st.bottom = -3;
        st.borderBottomWidth = 4;
      } else {
        st.top = -3;
        st.borderTopWidth = 4;
      }
      if (x) st.borderRightWidth = 4;
      else st.borderLeftWidth = 4;
      return <div key={i} style={st} />;
    })}
  </>
);

type WSeg = {n: number; color?: string; label?: string; at: number; dur?: number};
type Scroll = {at: number; rows?: number; color?: string; label?: string; dur?: number};

// Viewfinder grid of token cells filling segment by segment (prompt / history / answer); scroll pushes old rows out
// the top in red - the window "forgetting".
export const CtxWindow: React.FC<OverlayProps> = ({o, t, T, theme}) => {
  const cols = N(o.cols, 12);
  const rows = N(o.rows, 7);
  const cs = N(o.cell, 56);
  const g = N(o.gap, 10);
  const segs = L<WSeg>(o.segs);
  const sc = (o.scroll ?? null) as Scroll | null;
  const cells: {at: number; c: string}[] = [];
  for (const s of segs) for (let j = 0; j < s.n; j++) cells.push({at: s.at + (N(s.dur, 0.9) * j) / s.n, c: tone(theme, s.color)});
  const sRows = sc ? N(sc.rows, 2) : 0;
  const sDur = sc ? N(sc.dur, 0.7 * sRows) : 0;
  if (sc) for (let j = 0; j < sRows * cols; j++) cells.push({at: sc.at + (sDur * j) / (sRows * cols), c: tone(theme, sc.color ?? 'gold')});
  const off = sc ? sRows * easeInOut(prog(T, sc.at, sDur)) : 0;
  const GW = cols * cs + (cols - 1) * g;
  const GH = rows * cs + (rows - 1) * g;
  const filled = cells.filter((c) => T >= c.at).length;
  const full = filled >= rows * cols && (!sc || T < sc.at + sDur + 0.6);
  const ek = easeOut(prog(t, 0, 0.5));
  return (
    <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 70}}>
      {o.title ? (
        <div
          style={{
            fontFamily: theme.display,
            fontStretch: '125%',
            fontWeight: 800,
            fontSize: fitWide(S(o.title), N(o.titleSize, 50), 960, 0.16),
            letterSpacing: '0.16em',
            paddingLeft: '0.16em',
            textTransform: 'uppercase',
            whiteSpace: 'nowrap',
            opacity: ek,
            filter: `blur(${(1 - ek) * 8}px)`,
          }}
        >
          <Segs text={S(o.title)} theme={theme} />
        </div>
      ) : null}
      <div
        style={{
          position: 'relative',
          width: GW + 56,
          height: GH + 56,
          borderRadius: 28,
          border: '1.5px solid rgba(255,255,255,0.16)',
          background: 'rgba(8,11,18,0.6)',
          boxShadow: `inset 0 0 70px ${alpha(theme.alt, 0.1)}, 0 30px 80px rgba(0,0,0,0.6)`,
          opacity: ek,
        }}
      >
        <Corners color={full ? theme.danger : theme.accent} />
        {sc && T >= sc.at && sc.label ? (
          <Mono theme={theme} text={sc.label} color="red" size={22} k={easeOut(prog(T, sc.at, 0.4))} style={{position: 'absolute', left: 0, top: -48}} />
        ) : full && o.fullLabel ? (
          <Mono theme={theme} text={S(o.fullLabel)} color="red" size={22} dot k={0.55 + 0.45 * Math.abs(Math.sin(T * 5))} style={{position: 'absolute', left: 0, top: -48}} />
        ) : null}
        <div style={{position: 'absolute', left: 28, top: 28, width: GW, height: GH, overflow: 'hidden'}}>
          {Array.from({length: rows * cols}, (_, j) => (
            <div
              key={`e${j}`}
              style={{
                position: 'absolute',
                left: (j % cols) * (cs + g),
                top: Math.floor(j / cols) * (cs + g),
                width: cs,
                height: cs,
                borderRadius: 10,
                border: '1px solid rgba(255,255,255,0.07)',
              }}
            />
          ))}
          {cells.map((c, j) => {
            if (T < c.at) return null;
            const row = Math.floor(j / cols) - off;
            if (row < -1.05 || row > rows) return null;
            const k = easeOut(prog(T, c.at, 0.25));
            const ex = clamp(-row * 1.4);
            const col = ex > 0.05 ? theme.danger : c.c;
            return (
              <div
                key={j}
                style={{
                  position: 'absolute',
                  left: (j % cols) * (cs + g),
                  top: row * (cs + g),
                  width: cs,
                  height: cs,
                  borderRadius: 10,
                  background: `linear-gradient(160deg, ${alpha(col, 0.95)}, ${alpha(col, 0.5)})`,
                  boxShadow: `0 0 18px ${alpha(col, 0.35)}`,
                  opacity: k * (1 - ex),
                  transform: `scale(${lerp(0.4, 1, k)})`,
                }}
              />
            );
          })}
        </div>
      </div>
      <div style={{display: 'flex', gap: 34, justifyContent: 'center', flexWrap: 'wrap', maxWidth: 980}}>
        {segs
          .filter((s) => s.label)
          .map((s, i) => (
            <div key={i} style={{display: 'flex', alignItems: 'center', gap: 12, opacity: easeOut(prog(T, s.at, 0.35))}}>
              <span style={{width: 22, height: 22, borderRadius: 6, background: tone(theme, s.color), boxShadow: `0 0 12px ${alpha(tone(theme, s.color), 0.5)}`}} />
              <Mono theme={theme} text={S(s.label)} color="white" size={22} />
            </div>
          ))}
      </div>
    </div>
  );
};

// ---------- bars / turns ----------

type BarItem = {label: string; value: number; text?: string; color?: string; at: number; sub?: string};
type Limit = {value: number; label?: string; at?: number};

// Horizontal bars with optional limit line; the part past the limit turns red and hatched. blocks: true draws one
// block per unit (token-count comparisons).
export const Bars: React.FC<OverlayProps> = ({o, t, T, theme}) => {
  const items = L<BarItem>(o.items);
  const W = N(o.w, 900);
  const bh = N(o.barH, 50);
  const lim = (o.limit ?? null) as Limit | null;
  const max = N(o.max, Math.max(...items.map((i) => i.value), lim ? lim.value : 0) * 1.06);
  const blocks = o.blocks === true;
  const lk = lim ? easeOut(prog(T, N(lim.at, o.s + 0.3), 0.5)) : 0;
  const lx = lim ? (W * lim.value) / max : 0;
  return (
    <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 34, width: W}}>
      {o.kicker ? <Mono theme={theme} text={S(o.kicker)} color={S(o.kickerColor, 'muted')} size={24} dot k={easeOut(prog(t, 0, 0.4))} /> : null}
      <div style={{position: 'relative', width: W, display: 'flex', flexDirection: 'column', gap: 50, marginTop: lim ? 40 : 0}}>
        {items.map((it, i) => {
          const fk = easeInOut(prog(T, it.at, N(o.fillDur, 1.1)));
          const vis = easeOut(prog(T, it.at - 0.15, 0.35));
          const c = tone(theme, it.color ?? (i === 0 ? 'white' : 'gold'));
          const cur = it.value * fk;
          const over = lim !== null && cur > lim.value;
          const txt = it.text ? countUp(it.text, fk) : Math.round(cur).toLocaleString('en-IN');
          const nb = Math.round(cur);
          const bw = W / max;
          return (
            <div key={i} style={{opacity: vis}}>
              <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 16}}>
                <div
                  style={{
                    fontFamily: theme.display,
                    fontStretch: '125%',
                    fontWeight: 800,
                    fontSize: N(o.labelSize, 34),
                    letterSpacing: '0.1em',
                    textTransform: 'uppercase',
                    color: theme.text,
                    whiteSpace: 'nowrap',
                  }}
                >
                  {it.label}
                </div>
                <div
                  style={{
                    fontFamily: theme.display,
                    fontStretch: '125%',
                    fontWeight: 900,
                    fontSize: N(o.valueSize, 48),
                    fontVariantNumeric: 'tabular-nums',
                    whiteSpace: 'nowrap',
                    ...metal(over ? theme.danger : c),
                  }}
                >
                  {txt}
                </div>
              </div>
              <div
                style={{
                  position: 'relative',
                  height: bh,
                  borderRadius: blocks ? 0 : bh / 2,
                  background: blocks ? 'transparent' : 'rgba(255,255,255,0.06)',
                  border: blocks ? 'none' : '1px solid rgba(255,255,255,0.1)',
                  overflow: 'hidden',
                }}
              >
                {blocks ? (
                  Array.from({length: nb}, (_, j) => {
                    const bc = lim && j >= lim.value ? theme.danger : c;
                    return (
                      <div
                        key={j}
                        style={{position: 'absolute', left: j * bw, top: 0, width: Math.max(2, bw - 2.5), height: bh, borderRadius: 2, background: alpha(bc, 0.9), boxShadow: `0 0 10px ${alpha(bc, 0.35)}`}}
                      />
                    );
                  })
                ) : (
                  <>
                    <div
                      style={{
                        position: 'absolute',
                        left: 0,
                        top: 0,
                        bottom: 0,
                        width: (W * Math.min(cur, lim ? lim.value : cur)) / max,
                        borderRadius: bh / 2,
                        background: `linear-gradient(90deg, ${alpha(c, 0.45)}, ${c})`,
                        boxShadow: `0 0 26px ${alpha(c, 0.4)}`,
                      }}
                    />
                    {over && lim ? (
                      <div
                        style={{
                          position: 'absolute',
                          left: lx,
                          top: 0,
                          bottom: 0,
                          width: (W * (cur - lim.value)) / max,
                          background: `repeating-linear-gradient(135deg, ${theme.danger} 0 12px, ${alpha(theme.danger, 0.5)} 12px 24px)`,
                          boxShadow: `0 0 26px ${alpha(theme.danger, 0.5)}`,
                        }}
                      />
                    ) : null}
                  </>
                )}
              </div>
              {it.sub ? <Mono theme={theme} text={it.sub} color="muted" size={20} style={{justifyContent: 'flex-start', marginTop: 12}} /> : null}
            </div>
          );
        })}
        {lim ? (
          <div style={{position: 'absolute', left: lx, top: -14, bottom: -14, borderLeft: `3px dashed ${theme.accent}`, opacity: lk}}>
            {lim.label ? (
              <Mono theme={theme} text={lim.label} color="gold" size={22} style={{position: 'absolute', top: -40, left: 0, transform: 'translateX(-50%)'}} />
            ) : null}
          </div>
        ) : null}
      </div>
    </div>
  );
};

// Chat re-send staircase: message n sends all n messages again; the counter totals tokens billed so far
export const Turns: React.FC<OverlayProps> = ({o, t, T, theme}) => {
  const items = L<{at: number; label?: string}>(o.items);
  const per = N(o.per, 500);
  const bw = N(o.block, 128);
  const bh = N(o.blockH, 56);
  const gap = 12;
  const lit = items.filter((it) => T >= it.at).length;
  const tot = (m: number) => (per * m * (m + 1)) / 2;
  const ck = lit ? easeOut(prog(T, items[lit - 1].at, 0.6)) : 0;
  const val = lit ? Math.round(lerp(tot(lit - 1), tot(lit), ck)) : 0;
  return (
    <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 16}}>
      {o.kicker ? <Mono theme={theme} text={S(o.kicker)} color={S(o.kickerColor, 'muted')} size={24} dot k={easeOut(prog(t, 0, 0.4))} style={{marginBottom: 14}} /> : null}
      {items.map((it, i) => {
        const rk = easeOut(prog(T, it.at, 0.4));
        return (
          <div key={i} style={{display: 'flex', alignItems: 'center', gap, height: bh, width: 150 + items.length * (bw + gap), opacity: rk, transform: `translateX(${(1 - rk) * -30}px)`}}>
            <div style={{width: 138, fontFamily: theme.mono, fontWeight: 600, fontSize: 21, letterSpacing: '0.16em', color: theme.muted, whiteSpace: 'nowrap'}}>
              {it.label ?? `MSG ${i + 1}`}
            </div>
            {Array.from({length: i + 1}, (_, j) => {
              const fresh = j === i;
              const bk = easeOut(prog(T, it.at + j * 0.05, 0.3));
              const c = fresh ? theme.accent : theme.alt;
              return (
                <div
                  key={j}
                  style={{
                    width: bw,
                    height: bh,
                    borderRadius: 12,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    background: alpha(c, fresh ? 0.24 : 0.12),
                    border: `2px solid ${alpha(c, fresh ? 0.95 : 0.55)}`,
                    boxShadow: fresh ? `0 0 26px ${alpha(c, 0.35)}` : 'none',
                    fontFamily: theme.mono,
                    fontWeight: 700,
                    fontSize: 22,
                    color: c,
                    opacity: bk,
                    transform: `scale(${lerp(0.7, 1, bk)})`,
                  }}
                >
                  {`M${j + 1}`}
                </div>
              );
            })}
            {i === 1 && o.resent !== false ? <Mono theme={theme} text={S(o.resentLabel, 're-sent')} color="alt" size={20} k={rk} style={{marginLeft: 10}} /> : null}
          </div>
        );
      })}
      <div style={{marginTop: 30, display: 'flex', flexDirection: 'column', alignItems: 'center', opacity: lit ? 1 : 0}}>
        <div
          style={{
            fontFamily: theme.display,
            fontStretch: '125%',
            fontWeight: 900,
            fontSize: N(o.countSize, 100),
            lineHeight: 1,
            fontVariantNumeric: 'tabular-nums',
            ...metal(theme.accent),
            filter: glow(theme, 'gold', 0.35, 36),
          }}
        >
          {val.toLocaleString('en-IN')}
        </div>
        <Mono theme={theme} text={S(o.unit, 'tokens billed')} color="muted" size={22} style={{marginTop: 14}} />
      </div>
    </div>
  );
};

// ---------- documents ----------

const PageText: React.FC<{theme: Theme; title: string}> = ({theme, title}) => (
  <div style={{position: 'absolute', inset: '8% 10%', display: 'flex', flexDirection: 'column', gap: 11}}>
    <div style={{fontFamily: theme.serif, fontWeight: 800, fontSize: 21, letterSpacing: '0.08em', color: '#1C1A16', textAlign: 'center'}}>{title}</div>
    <div style={{height: 2, background: '#1C1A16', opacity: 0.6, margin: '2px 18% 8px'}} />
    {Array.from({length: 17}, (_, i) => (
      <div key={i} style={{display: 'flex', gap: 8, alignItems: 'center'}}>
        {i % 4 === 0 ? <div style={{fontFamily: theme.mono, fontSize: 12, fontWeight: 700, color: '#3A352C'}}>{`${i / 4 + 1}.`}</div> : null}
        <div style={{height: 7, borderRadius: 4, background: 'rgba(40,34,26,0.28)', width: `${i % 4 === 3 ? 50 + rand(i) * 25 : 86 + rand(i) * 12}%`}} />
      </div>
    ))}
  </div>
);

// 3D stack of contract pages dropping into place and slowly turning
export const Pages: React.FC<OverlayProps> = ({o, t, dur, theme}) => {
  const n = N(o.n, 30);
  const w = N(o.w, 420);
  const h = N(o.h, 560);
  const gap = N(o.gap, 4.2);
  const ek = easeOut(prog(t, 0, 0.6));
  const rz = N(o.rz, -36) + N(o.turn, 10) * easeInOut(prog(t, 0, dur));
  const tint = o.tint ? tone(theme, S(o.tint)) : '';
  const tk = tint ? easeOut(prog(t, N(o.tintAt, 0), 0.4)) : 0;
  return (
    <div style={{width: w * 1.8, height: h * 1.3, perspective: 2400, display: 'flex', alignItems: 'center', justifyContent: 'center', opacity: ek}}>
      <div style={{position: 'relative', width: w, height: h, transformStyle: 'preserve-3d', transform: `rotateX(${N(o.rx, 56)}deg) rotateZ(${rz}deg)`}}>
        <div style={{position: 'absolute', inset: -50, background: 'radial-gradient(closest-side, rgba(0,0,0,0.7), transparent)', filter: 'blur(16px)'}} />
        {Array.from({length: n}, (_, i) => {
          const k = easeOut(prog(t, 0.05 + i * N(o.stagger, 0.022), 0.45));
          const top = i === n - 1;
          return (
            <div
              key={i}
              style={{
                position: 'absolute',
                inset: 0,
                transform: `translateZ(${i * gap + (1 - k) * 260}px)`,
                opacity: clamp(k * 1.5),
                background: top ? '#F4F1EA' : `linear-gradient(135deg, #EEEAE1, ${i % 2 ? '#D6D1C5' : '#E0DCD2'})`,
                border: `1px solid ${tk > 0 ? alpha(tint, 0.35 + 0.5 * tk) : 'rgba(60,50,35,0.35)'}`,
                boxShadow: tk > 0 ? `0 0 ${24 * tk}px ${alpha(tint, 0.45 * tk)}` : 'inset 0 0 18px rgba(0,0,0,0.08)',
                borderRadius: 6,
              }}
            >
              {top ? <PageText theme={theme} title={S(o.title, 'MASTER SERVICES AGREEMENT')} /> : null}
            </div>
          );
        })}
      </div>
    </div>
  );
};

// Contract clauses flying out of the centre into a grid (chunking); hl {at, idx} lights the retrieved ones
export const Chunks: React.FC<OverlayProps> = ({o, t, T, theme}) => {
  const n = N(o.n, 12);
  const cols = N(o.cols, 4);
  const cw = N(o.cw, 200);
  const ch = N(o.ch, 128);
  const g = N(o.gap, 20);
  const rows = Math.ceil(n / cols);
  const W = cols * cw + (cols - 1) * g;
  const H = rows * ch + (rows - 1) * g;
  const labels = L<string>(o.labels);
  const hl = (o.hl ?? {}) as {at?: number; idx?: number[]};
  const hk = easeOut(prog(T, N(hl.at, 1e9), 0.4));
  const idx = hl.idx ?? [];
  return (
    <div style={{position: 'relative', width: W, height: H}}>
      {Array.from({length: n}, (_, i) => {
        const k = easeOut(prog(t, 0.1 + i * N(o.stagger, 0.07), 0.55));
        const x = (i % cols) * (cw + g);
        const y = Math.floor(i / cols) * (ch + g);
        const on = idx.includes(i) && hk > 0;
        const dim = idx.length && !idx.includes(i) ? 1 - 0.7 * hk : 1;
        return (
          <div
            key={i}
            style={{
              position: 'absolute',
              left: lerp((W - cw) / 2, x, k),
              top: lerp((H - ch) / 2, y, k),
              width: cw,
              height: ch,
              boxSizing: 'border-box',
              padding: '14px 16px',
              display: 'flex',
              flexDirection: 'column',
              gap: 9,
              borderRadius: 12,
              background: 'linear-gradient(160deg, #F2EFE8, #D8D3C8)',
              border: on ? `3px solid ${theme.accent}` : '1px solid rgba(60,50,35,0.4)',
              boxShadow: on ? `0 0 ${50 * hk}px ${alpha(theme.accent, 0.55 * hk)}, 0 18px 40px rgba(0,0,0,0.5)` : '0 18px 40px rgba(0,0,0,0.5)',
              opacity: clamp(k * 2) * dim,
              transform: `rotate(${(1 - k) * (rand(i) - 0.5) * 30}deg) scale(${lerp(0.5, 1, k) * (on ? 1 + 0.08 * hk : 1)})`,
            }}
          >
            <div style={{fontFamily: theme.mono, fontWeight: 700, fontSize: 20, color: on ? '#7A5A12' : '#3A352C'}}>{labels[i] ?? `§${i + 1}`}</div>
            {[0.92, 0.78, 0.86, 0.6].map((wv, j) => (
              <div key={j} style={{height: 7, borderRadius: 4, background: 'rgba(40,34,26,0.25)', width: `${wv * 100}%`}} />
            ))}
          </div>
        );
      })}
    </div>
  );
};

type Level = {n: number; label?: string; at: number; text?: string};

// Map-reduce pyramid: many pages -> section summaries -> one final summary, links drawing upward
export const Tree: React.FC<OverlayProps> = ({o, T, theme}) => {
  const levels = L<Level>(o.levels);
  const W = N(o.w, 940);
  const H = N(o.h, 640);
  const nL = levels.length;
  const yOf = (li: number) => H - 70 - (li * (H - 150)) / Math.max(1, nL - 1);
  const xOf = (li: number, j: number) => (W * (j + 0.5)) / levels[li].n;
  const box = (li: number) => (li === nL - 1 ? {w: 460, h: 96} : li === 0 ? {w: 66, h: 86} : {w: 150, h: 70});
  return (
    <div style={{position: 'relative', width: W, height: H}}>
      <svg width={W} height={H} style={{position: 'absolute', inset: 0, overflow: 'visible'}}>
        {levels.slice(0, -1).map((lv, li) =>
          Array.from({length: lv.n}, (_, j) => {
            const pj = Math.floor((j * levels[li + 1].n) / lv.n);
            const x1 = xOf(li, j);
            const y1 = yOf(li) - box(li).h / 2;
            const x2 = xOf(li + 1, pj);
            const y2 = yOf(li + 1) + box(li + 1).h / 2;
            const k = easeOut(prog(T, levels[li + 1].at - 0.45, 0.5));
            const my = (y1 + y2) / 2;
            return (
              <path
                key={`${li}-${j}`}
                d={`M${x1} ${y1} C${x1} ${my} ${x2} ${my} ${x2} ${y2}`}
                fill="none"
                stroke={alpha(theme.accent, 0.6)}
                strokeWidth={2.2}
                pathLength={1}
                strokeDasharray={1}
                strokeDashoffset={1 - k}
              />
            );
          }),
        )}
      </svg>
      {levels.map((lv, li) =>
        Array.from({length: lv.n}, (_, j) => {
          const k = easeOut(prog(T, lv.at + j * 0.04, 0.4));
          const b = box(li);
          const top = li === nL - 1;
          const base: React.CSSProperties = {
            position: 'absolute',
            left: xOf(li, j) - b.w / 2,
            top: yOf(li) - b.h / 2,
            width: b.w,
            height: b.h,
            boxSizing: 'border-box',
            opacity: k,
            transform: `scale(${lerp(0.6, 1, k)})`,
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'center',
            alignItems: top ? 'center' : 'stretch',
            gap: 7,
          };
          if (top)
            return (
              <div
                key={`${li}-${j}`}
                style={{
                  ...base,
                  borderRadius: 20,
                  border: `2.5px solid ${theme.accent}`,
                  background: alpha(theme.accent, 0.12),
                  boxShadow: `0 0 50px ${alpha(theme.accent, 0.35)}`,
                  fontFamily: theme.display,
                  fontStretch: '125%',
                  fontWeight: 800,
                  fontSize: 32,
                  letterSpacing: '0.1em',
                  color: theme.accent,
                  whiteSpace: 'nowrap',
                }}
              >
                {lv.text ?? 'FINAL SUMMARY'}
              </div>
            );
          return (
            <div
              key={`${li}-${j}`}
              style={{
                ...base,
                padding: li === 0 ? '10px 9px' : '12px 16px',
                borderRadius: li === 0 ? 5 : 14,
                background: li === 0 ? 'linear-gradient(160deg, #F2EFE8, #D3CEC2)' : 'rgba(12,16,26,0.85)',
                border: li === 0 ? '1px solid rgba(60,50,35,0.4)' : `1.5px solid ${alpha(theme.alt, 0.7)}`,
                boxShadow: li === 0 ? '0 10px 24px rgba(0,0,0,0.5)' : `0 0 24px ${alpha(theme.alt, 0.25)}`,
              }}
            >
              {[0.9, 0.7, 0.82, 0.55].slice(0, li === 0 ? 4 : 3).map((wv, q) => (
                <div key={q} style={{height: li === 0 ? 5 : 7, borderRadius: 4, width: `${wv * 100}%`, background: li === 0 ? 'rgba(40,34,26,0.3)' : alpha(theme.alt, 0.6)}} />
              ))}
            </div>
          );
        }),
      )}
      {levels.map((lv, li) =>
        lv.label && li < nL - 1 ? (
          <Mono
            key={`l${li}`}
            theme={theme}
            text={lv.label}
            color={li === 0 ? 'muted' : 'alt'}
            size={20}
            k={easeOut(prog(T, lv.at, 0.4))}
            style={{position: 'absolute', left: 0, top: yOf(li) - box(li).h / 2 - 44, justifyContent: 'flex-start'}}
          />
        ) : null,
      )}
    </div>
  );
};

// Line chart that draws itself; band {from, to, at, label} marks a region (e.g. "lost in the middle")
export const Curve: React.FC<OverlayProps> = ({o, t, T, theme}) => {
  const vals = L<number>(o.pts);
  const pts = vals.length ? vals : [0.82, 0.68, 0.57, 0.52, 0.55, 0.65, 0.8];
  const W = N(o.w, 880);
  const H = N(o.h, 400);
  const pad = 34;
  const xy = pts.map((v, i) => [pad + (i * (W - 2 * pad)) / (pts.length - 1), H - pad - v * (H - 2 * pad)]);
  let d = `M${xy[0][0]} ${xy[0][1]}`;
  for (let i = 0; i < xy.length - 1; i++) {
    const p0 = xy[Math.max(0, i - 1)];
    const p1 = xy[i];
    const p2 = xy[i + 1];
    const p3 = xy[Math.min(xy.length - 1, i + 2)];
    d += ` C${p1[0] + (p2[0] - p0[0]) / 6} ${p1[1] + (p2[1] - p0[1]) / 6} ${p2[0] - (p3[0] - p1[0]) / 6} ${p2[1] - (p3[1] - p1[1]) / 6} ${p2[0]} ${p2[1]}`;
  }
  const k = easeInOut(prog(t, 0.2, N(o.drawDur, 1.4)));
  const band = (o.band ?? null) as {from: number; to: number; at?: number; label?: string} | null;
  const bk = band ? easeOut(prog(T, N(band.at, o.s + 1.6), 0.5)) : 0;
  const xl = L<string>(o.xLabels);
  const ek = easeOut(prog(t, 0, 0.4));
  return (
    <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 18, opacity: ek}}>
      {o.kicker ? <Mono theme={theme} text={S(o.kicker)} color={S(o.kickerColor, 'muted')} size={24} dot /> : null}
      <svg width={W} height={H} style={{overflow: 'visible'}}>
        {[0.25, 0.5, 0.75].map((g) => (
          <line key={g} x1={pad} x2={W - pad} y1={pad + g * (H - 2 * pad)} y2={pad + g * (H - 2 * pad)} stroke="rgba(255,255,255,0.08)" strokeDasharray="6 8" />
        ))}
        <line x1={pad} x2={W - pad} y1={H - pad} y2={H - pad} stroke="rgba(255,255,255,0.3)" strokeWidth={2} />
        <line x1={pad} x2={pad} y1={pad} y2={H - pad} stroke="rgba(255,255,255,0.3)" strokeWidth={2} />
        {band ? (
          <g opacity={bk}>
            <rect
              x={pad + band.from * (W - 2 * pad)}
              y={pad}
              width={(band.to - band.from) * (W - 2 * pad)}
              height={H - 2 * pad}
              fill={alpha(theme.danger, 0.13)}
              stroke={alpha(theme.danger, 0.55)}
              strokeDasharray="8 8"
            />
            {band.label ? (
              <text
                x={pad + ((band.from + band.to) / 2) * (W - 2 * pad)}
                y={pad + 40}
                fill={theme.danger}
                fontFamily={theme.mono}
                fontWeight={700}
                fontSize={24}
                letterSpacing={4}
                textAnchor="middle"
              >
                {band.label}
              </text>
            ) : null}
          </g>
        ) : null}
        <path d={d} fill="none" stroke={alpha(theme.accent, 0.22)} strokeWidth={14} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - k} strokeLinecap="round" />
        <path d={d} fill="none" stroke={theme.accent} strokeWidth={5} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - k} strokeLinecap="round" />
        {k >= 1
          ? [xy[0], xy[xy.length - 1]].map((p, i) => <circle key={i} cx={p[0]} cy={p[1]} r={10} fill={theme.accent} />)
          : null}
        {o.yLabel ? (
          <text x={pad + 14} y={pad - 12} fill={theme.muted} fontFamily={theme.mono} fontSize={20} letterSpacing={3}>
            {S(o.yLabel)}
          </text>
        ) : null}
      </svg>
      {xl.length ? (
        <div style={{width: W - 2 * pad, display: 'flex', justifyContent: 'space-between'}}>
          {xl.map((x, i) => (
            <Mono key={i} theme={theme} text={x} color="muted" size={22} />
          ))}
        </div>
      ) : null}
      {o.source ? <Mono theme={theme} text={S(o.source)} color="muted" size={18} k={easeOut(prog(t, 0.8, 0.5))} style={{marginTop: 10}} /> : null}
    </div>
  );
};

// ---------- end card ----------

// Full-screen series outro: kicker, hollow "DAY 01", numbered recap, CTA, tagline
export const CEnd: React.FC<OverlayProps> = ({o, t, theme}) => {
  const items = L<string>(o.items);
  const bg = easeOut(prog(t, 0, 0.4));
  const bk = easeOut(prog(t, 0.15, 0.9));
  const ls = lerp(0.4, 0.04, bk);
  const big = S(o.big, 'DAY 01');
  const ctaK = easeOut(prog(t, 0.55 + items.length * 0.14, 0.6));
  return (
    <AbsoluteFill style={{background: `rgba(2,3,6,${0.9 * bg})`, alignItems: 'center', justifyContent: 'center'}}>
      <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', width: 940, marginTop: -80}}>
        <Mono theme={theme} text={S(o.kicker, 'till i crack fde')} color="alt" size={26} dot k={bg} />
        <div
          style={{
            marginTop: 20,
            fontFamily: theme.display,
            fontStretch: '125%',
            fontWeight: 900,
            fontSize: fitWide(big, N(o.bigSize, 190), 940, 0.04),
            letterSpacing: `${ls}em`,
            paddingLeft: `${ls}em`,
            lineHeight: 1,
            color: 'transparent',
            WebkitTextStroke: `4px ${theme.accent}`,
            whiteSpace: 'nowrap',
            opacity: bk,
            filter: `blur(${(1 - bk) * 10}px) ${glow(theme, 'gold', 0.3, 40)}`,
          }}
        >
          {big}
        </div>
        {o.status ? <Mono theme={theme} text={S(o.status)} color="ok" size={26} dot k={easeOut(prog(t, 0.6, 0.4))} style={{marginTop: 22}} /> : null}
        <div style={{display: 'flex', flexDirection: 'column', gap: 28, alignSelf: 'stretch', margin: '70px 0 0 30px'}}>
          {items.map((it, i) => {
            const k = easeOut(prog(t, 0.45 + i * 0.14, 0.4));
            return (
              <div key={i} style={{display: 'flex', alignItems: 'baseline', gap: 26, opacity: k, transform: `translateX(${(1 - k) * -40}px)`}}>
                <div style={{fontFamily: theme.mono, fontWeight: 700, fontSize: 28, color: theme.accent, width: 50}}>{String(i + 1).padStart(2, '0')}</div>
                <div
                  style={{
                    fontFamily: theme.display,
                    fontStretch: '125%',
                    fontWeight: 800,
                    fontSize: fitWide(it, 36, 800, 0.04),
                    letterSpacing: '0.04em',
                    textTransform: 'uppercase',
                    whiteSpace: 'nowrap',
                  }}
                >
                  <Segs text={it} theme={theme} flat />
                </div>
              </div>
            );
          })}
        </div>
        <div
          style={{
            marginTop: 84,
            fontFamily: theme.display,
            fontStretch: '125%',
            fontWeight: 900,
            fontSize: fitWide(S(o.title, 'FOLLOW FOR *DAY 02*'), N(o.titleSize, 64), 940, 0.06),
            letterSpacing: '0.06em',
            paddingLeft: '0.06em',
            textTransform: 'uppercase',
            whiteSpace: 'nowrap',
            opacity: ctaK,
            transform: `scale(${lerp(0.9, 1, ctaK)})`,
            filter: glow(theme, 'gold', 0.3, 30),
          }}
        >
          <Segs text={S(o.title, 'FOLLOW FOR *DAY 02*')} theme={theme} />
        </div>
        {o.emoji ? (
          <div style={{marginTop: 26, opacity: ctaK, transform: `translateY(${Math.sin(t * 2.4) * 6}px)`}}>
            <Emoji name={S(o.emoji)} size={N(o.emojiSize, 120)} style={{filter: 'drop-shadow(0 14px 22px rgba(0,0,0,0.5))'}} />
          </div>
        ) : null}
        {o.tagline ? (
          <Mono theme={theme} text={S(o.tagline)} color="muted" size={24} k={easeOut(prog(t, 0.9 + items.length * 0.14, 0.5))} style={{marginTop: 24}} />
        ) : null}
      </div>
    </AbsoluteFill>
  );
};

export const cinemaOverlays = {
  ctitle: CTitle,
  cnum: CNum,
  spell: Spell,
  globe: Globe,
  tokens: Tokens,
  chat: Chat,
  window: CtxWindow,
  bars: Bars,
  turns: Turns,
  pages: Pages,
  chunks: Chunks,
  tree: Tree,
  curve: Curve,
  cend: CEnd,
};
