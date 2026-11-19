import React from 'react';
import {Img, staticFile} from 'remotion';
import {icons} from 'lucide-react';
import * as SI from 'simple-icons';
import type {Theme} from './theme';
import {clamp} from './anim';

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
export const Rich: React.FC<{text: string; accent: string; style?: React.CSSProperties}> = ({text, accent, style}) => {
  const parts = text.split(/(\*[^*]+\*)/g).filter(Boolean);
  return (
    <span style={style}>
      {parts.map((p, i) =>
        p.startsWith('*') && p.endsWith('*') ? (
          <span key={i} style={{color: accent}}>
            {p.slice(1, -1)}
          </span>
        ) : (
          <span key={i}>{p}</span>
        ),
      )}
    </span>
  );
};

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
