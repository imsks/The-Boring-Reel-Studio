import React from 'react';
import {AbsoluteFill, Img, staticFile} from 'remotion';
import {icons} from 'lucide-react';
import * as SI from 'simple-icons';
import type {Theme} from './theme';
import {clamp, rand} from './anim';

const pascal = (n: string) => n.replace(/(^|[-_ ])(\w)/g, (_m, _s, c: string) => c.toUpperCase());

// Lucide icon by kebab/snake/Pascal name ("lightbulb", "circle-plus", "GitBranch")
export const Icon: React.FC<{name: string; size?: number; color?: string; stroke?: number}> = ({
  name,
  size = 40,
  color = '#fff',
  stroke = 2.4,
}) => {
  const all = icons as unknown as Record<string, React.FC<{size?: number; color?: string; strokeWidth?: number}>>;
  const C = all[pascal(name)] ?? all.Circle;
  return <C size={size} color={color} strokeWidth={stroke} />;
};

type SimpleIcon = {slug: string; path: string; hex: string; title: string};
const SI_BY_SLUG: Record<string, SimpleIcon> = {};
for (const v of Object.values(SI) as unknown[]) {
  const ic = v as SimpleIcon;
  if (ic && typeof ic === 'object' && ic.slug) SI_BY_SLUG[ic.slug] = ic;
}
// downloaded by tools/fetch_assets.py (svgl.app) for brands simple-icons dropped
const SVG_LOGOS = new Set(['linkedin', 'aws', 'aws_light', 'openai', 'openai_light', 'twitter', 'azure', 'microsoft', 'canva', 'heroku']);
const ALIAS: Record<string, string> = {gcp: 'googlecloud', 'google-cloud': 'googlecloud', nextjs: 'nextdotjs', node: 'nodedotjs', 'product-hunt': 'producthunt'};

export const logoTitle = (name: string) => SI_BY_SLUG[ALIAS[name] ?? name]?.title ?? name;

// Brand logo: svgl file if we have one, else a simple-icons glyph. mono = force a single colour.
export const Logo: React.FC<{name: string; size?: number; mono?: string}> = ({name, size = 80, mono}) => {
  const slug = ALIAS[name] ?? name;
  if (SVG_LOGOS.has(slug)) {
    return <Img src={staticFile(`assets/logos/${slug}.svg`)} style={{width: size, height: size, objectFit: 'contain'}} />;
  }
  const ic = SI_BY_SLUG[slug];
  if (!ic) return <Icon name="box" size={size} color={mono ?? '#888'} />;
  const fill = mono ?? (ic.hex.toLowerCase() === 'ffffff' ? '#111111' : `#${ic.hex}`);
  return (
    <svg viewBox="0 0 24 24" width={size} height={size}>
      <path d={ic.path} fill={fill} />
    </svg>
  );
};

export const Emoji: React.FC<{name: string; size?: number; style?: React.CSSProperties}> = ({name, size = 120, style}) => (
  <Img src={staticFile(`assets/emoji/${name}.png`)} style={{width: size, height: size, objectFit: 'contain', ...style}} />
);

// "plain *accent* plain" -> spans; accent segments coloured
export const Rich: React.FC<{text: string; accent: string; style?: React.CSSProperties; accentStyle?: React.CSSProperties}> = ({
  text,
  accent,
  style,
  accentStyle,
}) => {
  const parts = text.split(/(\*[^*]+\*)/g).filter(Boolean);
  return (
    <span style={style}>
      {parts.map((p, i) =>
        p.startsWith('*') && p.endsWith('*') ? (
          <span key={i} style={{color: accent, ...accentStyle}}>
            {p.slice(1, -1)}
          </span>
        ) : (
          <span key={i}>{p}</span>
        ),
      )}
    </span>
  );
};

const PAPER = 'radial-gradient(ellipse 72% 72% at 50% 50%, #EBE5DA 0%, #E0D9CF 68%, #A29D96 92%, #8E8983 100%)';
const BACKDROPS: Record<string, string> = {
  paper: PAPER,
  linen: 'radial-gradient(ellipse 85% 75% at 50% 42%, #F3F1EC 0%, #EBE8E1 62%, #D9D5CC 100%)',
  kraft: 'radial-gradient(ellipse 72% 72% at 50% 50%, #B2926A 0%, #A78A64 68%, #7F6C51 100%)',
  notebook:
    'repeating-linear-gradient(180deg, transparent 0 76px, #64689A 76px 78px), radial-gradient(ellipse 72% 72% at 50% 50%, #F3F1F4 0%, #E6E3E8 68%, #A9A6AD 100%)',
  dark: 'radial-gradient(ellipse 95% 70% at 50% 40%, #13202A 0%, #0A1013 58%, #05080A 100%)',
  binary: '#070409',
};
const GRAIN = new Set(['paper', 'linen', 'kraft', 'notebook']);

// columns of 0/1 in teal and grey, fading out towards the top (data / "how computers count" moments)
const Binary: React.FC = () => (
  <div
    style={{
      position: 'absolute',
      inset: '0 0 0 22px',
      display: 'grid',
      gridTemplateColumns: 'repeat(16, 66px)',
      gridAutoRows: 40,
      fontFamily: 'JetBrains Mono',
      fontWeight: 600,
      fontSize: 27,
      WebkitMaskImage: 'linear-gradient(180deg, transparent 4%, #000 30%)',
    }}
  >
    {Array.from({length: 16 * 48}, (_, i) => (
      <span key={i} style={{color: rand(i + 7) > 0.55 ? '#2FA7A0' : '#59606A', opacity: 0.45 + 0.5 * rand(i + 31)}}>
        {rand(i) > 0.5 ? '1' : '0'}
      </span>
    ))}
  </div>
);

// Explainer backdrop: paper (warm grey) | linen (flat off-white) | kraft (brown, history) | notebook (ruled) | dark | binary | any CSS background
export const Backdrop: React.FC<{kind?: string}> = ({kind = 'paper'}) => (
  <AbsoluteFill style={{background: BACKDROPS[kind] ?? kind}}>
    {GRAIN.has(kind) ? (
      <Img
        src={staticFile('assets/textures/paper_paper005.jpg')}
        style={{width: '100%', height: '100%', objectFit: 'cover', opacity: 0.22, filter: 'grayscale(1)', mixBlendMode: 'multiply'}}
      />
    ) : null}
    {kind === 'binary' ? <Binary /> : null}
  </AbsoluteFill>
);

// highlighter sweep behind a substring of `text`; k = 0..1 sweep progress
export const Marked: React.FC<{text: string; mark?: string; k: number; color: string; style?: React.CSSProperties}> = ({
  text,
  mark,
  k,
  color,
  style,
}) => {
  const i = mark ? text.toLowerCase().indexOf(mark.toLowerCase()) : -1;
  if (!mark || i < 0) return <span style={style}>{text}</span>;
  const a = text.slice(0, i);
  const b = text.slice(i, i + mark.length);
  const c = text.slice(i + mark.length);
  return (
    <span style={style}>
      {a}
      <span
        style={{
          backgroundImage: `linear-gradient(${color}, ${color})`,
          backgroundRepeat: 'no-repeat',
          backgroundSize: `${clamp(k) * 100}% 78%`,
          backgroundPosition: '0 70%',
          WebkitBoxDecorationBreak: 'clone',
          boxDecorationBreak: 'clone',
          padding: '0 4px',
          margin: '0 -4px',
        }}
      >
        {b}
      </span>
      {c}
    </span>
  );
};

export const Card: React.FC<{theme: Theme; children: React.ReactNode; style?: React.CSSProperties; pad?: string}> = ({
  theme,
  children,
  style,
  pad = '34px 40px',
}) => (
  <div
    style={{
      background: theme.card,
      border: `1.5px solid ${theme.line}`,
      borderRadius: 34,
      padding: pad,
      boxShadow: theme.shadow,
      color: theme.text,
      ...style,
    }}
  >
    {children}
  </div>
);

export const Kicker: React.FC<{theme: Theme; text: string; dot?: boolean; color?: string; size?: number}> = ({
  theme,
  text,
  dot = true,
  color,
  size = 26,
}) => (
  <div
    style={{
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      gap: 14,
      fontFamily: theme.display,
      fontWeight: 800,
      fontSize: size,
      letterSpacing: size * 0.24,
      textTransform: 'uppercase',
      color: color ?? theme.accent,
    }}
  >
    {dot && <span style={{width: size * 0.42, height: size * 0.42, borderRadius: 99, background: color ?? theme.accent}} />}
    {text}
  </div>
);
