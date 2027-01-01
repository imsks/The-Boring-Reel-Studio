import React from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import {clamp, countUp, easeInOut, easeOut, fitSize, pop, prog} from '../anim';
import {Card, Emoji, Icon, Kicker, Rich} from '../primitives';
import type {OverlayProps} from './types';

const S = (v: unknown, d = '') => (typeof v === 'string' ? v : d);
const N = (v: unknown, d: number) => (typeof v === 'number' ? v : d);

// Hook / title card: kicker + 1-4 heavy lines. *word* = accent; accent: [lineIdx] colours whole lines.
export const Hook: React.FC<OverlayProps> = ({o, t, theme}) => {
  const lines = (o.lines as string[]) ?? [];
  const accent = new Set((o.accent as number[]) ?? []);
  const size = N(o.size, 88);
  const plate = o.plate !== false;
  const body = (
    <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 18}}>
      {o.kicker ? (
        <div style={{opacity: easeOut(prog(t, 0, 0.3))}}>
          <Kicker theme={theme} text={S(o.kicker)} />
        </div>
      ) : null}
      <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center'}}>
        {lines.map((ln, i) => {
          const k = easeOut(prog(t, 0.08 + i * 0.09, 0.35));
          const fs = fitSize(ln, size, N(o.maxWidth, 860));
          return (
            <div
              key={i}
              style={{
                fontFamily: theme.display,
                fontWeight: 900,
                fontSize: fs,
                lineHeight: 1.0,
                letterSpacing: -fs * 0.025,
                textTransform: 'uppercase',
                textAlign: 'center',
                color: accent.has(i) ? theme.accent : theme.text,
                opacity: k,
                transform: `translateY(${(1 - k) * 40}px)`,
                textShadow: plate ? 'none' : '0 6px 24px rgba(0,0,0,0.55)',
                whiteSpace: 'nowrap',
              }}
            >
              <Rich text={ln} accent={theme.accent} />
            </div>
          );
        })}
      </div>
      {o.sub ? (
        <div style={{fontFamily: theme.body, fontWeight: 600, fontSize: 32, color: theme.muted, opacity: easeOut(prog(t, 0.35, 0.3))}}>
          {S(o.sub)}
        </div>
      ) : null}
    </div>
  );
  return plate ? <Card theme={theme} pad="36px 52px 40px">{body}</Card> : body;
};

// Big kinetic word(s): "IN *5 STEPS*". Quote titles: font serif|body|hand (or a family name), upper false, "\n" = new line,
// italic true. mark "underline" | "highlight" (yellow marker sweeps behind *keyword* at `at`, colour `markColor`)
export const Title: React.FC<OverlayProps> = ({o, T, theme}) => {
  const font = S(o.font, 'display');
  const upper = o.upper !== undefined ? Boolean(o.upper) : font === 'display';
  const lines = S(o.text).split('\n');
  const longest = lines.reduce((a, b) => (b.length > a.length ? b : a), '');
  // emWidth measures heavy uppercase Montserrat; mixed-case text is narrower (Instrument Serif ~0.6 of it)
  const narrow = upper ? 1 : /instrument/i.test(font) ? 0.62 : 0.75;
  const size = fitSize(longest, N(o.size, 120), N(o.maxWidth, 900) / narrow);
  const display = font === 'display';
  const mk = easeOut(prog(T, N(o.at, o.s + 0.2), 0.4));
  const marker = S(o.markColor, 'rgba(255,221,64,0.92)');
  // markH: marker height in % of the line (100 = solid box behind the words)
  const markH = N(o.markH, 58);
  // mark "underline": *keyword* keeps the text colour and gets an accent underline (explainer titles)
  const accentStyle: React.CSSProperties | undefined =
    o.mark === 'underline'
      ? {color: 'inherit', textDecoration: 'underline', textDecorationColor: theme.accent, textDecorationThickness: '0.075em', textUnderlineOffset: '0.12em'}
      : o.mark === 'highlight'
        ? {
            color: 'inherit',
            backgroundImage: `linear-gradient(${marker}, ${marker})`,
            backgroundRepeat: 'no-repeat',
            backgroundSize: `${mk * 100}% ${markH}%`,
            backgroundPosition: markH >= 90 ? '0 50%' : '0 82%',
            padding: '0 0.1em',
            margin: '0 -0.04em',
          }
        : undefined;
  const txt = (
    <div
      style={{
        fontFamily: (theme as unknown as Record<string, string>)[font] ?? font,
        fontWeight: N(o.weight, display ? 900 : font === 'serif' ? 500 : 700),
        fontStyle: o.italic ? 'italic' : 'normal',
        fontSize: size,
        lineHeight: display ? 1 : 1.12,
        letterSpacing: display ? -size * 0.03 : 0,
        textTransform: upper ? 'uppercase' : 'none',
        textAlign: 'center',
        color: S(o.color, theme.text),
        whiteSpace: 'nowrap',
        textShadow: o.plate === false && o.shadow !== false ? '0 8px 30px rgba(0,0,0,0.6)' : 'none',
      }}
    >
      {lines.map((ln, i) => (
        <div key={i}>
          <Rich text={ln} accent={theme.accent} accentStyle={accentStyle} />
        </div>
      ))}
    </div>
  );
  return o.plate === false ? txt : <Card theme={theme} pad="26px 46px">{txt}</Card>;
};

// Section pill: [01] LABEL  + optional step-progress rail underneath
export const Chip: React.FC<OverlayProps> = ({o, t, theme}) => {
  const steps = N(o.steps, 0);
  const step = N(o.step, 0);
  const num = o.num !== undefined ? String(o.num) : step ? String(step).padStart(2, '0') : '';
  const railK = easeInOut(prog(t, 0.25, 0.55));
  const gapPx = 70;
  const railW = (steps - 1) * gapPx;
  const doneX = Math.max(0, (step - 2 + railK) * gapPx);
  return (
    <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 20}}>
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 22,
          height: 104,
          padding: num || o.icon ? '0 46px 0 20px' : '0 46px',
          borderRadius: 60,
          background: theme.card,
          border: `1.5px solid ${theme.line}`,
          boxShadow: theme.shadow,
        }}
      >
        {num ? (
          <div
            style={{
              minWidth: 70,
              height: 70,
              borderRadius: 20,
              background: theme.accent,
              color: theme.accentInk,
              fontFamily: theme.display,
              fontWeight: 900,
              fontSize: 38,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              padding: '0 10px',
            }}
          >
            {num}
          </div>
        ) : o.icon ? (
          <div style={{width: 70, height: 70, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
            <Icon name={S(o.icon)} size={48} color={theme.accent} stroke={2.6} />
          </div>
        ) : null}
        <div
          style={{
            fontFamily: theme.display,
            fontWeight: 800,
            fontSize: fitSize(S(o.label), N(o.size, 44), N(o.maxWidth, num || o.icon ? 760 : 860)),
            letterSpacing: 0.5,
            textTransform: 'uppercase',
            color: theme.text,
            whiteSpace: 'nowrap',
          }}
        >
          <Rich text={S(o.label)} accent={theme.accent} />
        </div>
      </div>
      {steps > 1 ? (
        <div
          style={{
            position: 'relative',
            width: railW + 64,
            height: 46,
            borderRadius: 30,
            background: theme.card,
            border: `1.5px solid ${theme.line}`,
          }}
        >
          <div style={{position: 'absolute', left: 32, top: 21, width: railW, height: 4, borderRadius: 4, background: 'rgba(255,255,255,0.18)'}} />
          <div style={{position: 'absolute', left: 32, top: 21, width: doneX, height: 4, borderRadius: 4, background: theme.accent}} />
          {Array.from({length: steps}).map((_, i) => {
            const n = i + 1;
            const cur = n === step;
            const done = n < step || (cur && railK > 0.95);
            const r = cur ? 13 + 2 * Math.sin(t * 6) * (railK > 0.95 ? 1 : 0) : 7;
            return (
              <div
                key={i}
                style={{
                  position: 'absolute',
                  left: 32 + i * gapPx - r,
                  top: 23 - r,
                  width: r * 2,
                  height: r * 2,
                  borderRadius: 99,
                  background: cur ? theme.ink : done ? theme.accent : 'rgba(255,255,255,0.35)',
                  border: cur ? `5px solid ${theme.accent}` : 'none',
                  boxSizing: 'border-box',
                }}
              />
            );
          })}
        </div>
      ) : null}
    </div>
  );
};

// Big number card: value counts up, label + sub, optional emoji sticker on the corner
export const Stat: React.FC<OverlayProps> = ({o, t, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const value = S(o.value);
  const shown = o.countUp === false ? value : countUp(value, prog(t, 0.1, N(o.countDur, 0.9)));
  const color = o.color === 'danger' ? theme.danger : o.color === 'white' ? theme.text : theme.accent;
  const ek = pop(frame, fps, 0.35);
  return (
    <div style={{position: 'relative'}}>
      <Card theme={theme} pad="30px 56px 36px" style={{textAlign: 'center'}}>
        {o.kicker ? <Kicker theme={theme} text={S(o.kicker)} size={24} /> : null}
        <div
          style={{
            fontFamily: theme.display,
            fontWeight: 900,
            fontSize: fitSize(value, N(o.size, 150), N(o.maxWidth, 820)),
            lineHeight: 1.02,
            letterSpacing: -4,
            color,
            whiteSpace: 'nowrap',
            fontVariantNumeric: 'tabular-nums',
          }}
        >
          {shown}
        </div>
        {o.label ? (
          <div style={{fontFamily: theme.display, fontWeight: 800, fontSize: 42, textTransform: 'uppercase', letterSpacing: 1, marginTop: 4}}>
            <Rich text={S(o.label)} accent={theme.accent} />
          </div>
        ) : null}
        {o.sub ? (
          <div style={{fontFamily: theme.body, fontWeight: 500, fontSize: 28, color: theme.muted, marginTop: 10}}>{S(o.sub)}</div>
        ) : null}
      </Card>
      {o.emoji ? (
        <div
          style={{
            position: 'absolute',
            right: -54,
            top: -64,
            transform: `scale(${ek}) rotate(${12 + Math.sin(t * 2.2) * 5}deg) translateY(${Math.sin(t * 2.6) * 6}px)`,
          }}
        >
          <Emoji name={S(o.emoji)} size={N(o.emojiSize, 150)} style={{filter: 'drop-shadow(0 12px 18px rgba(0,0,0,0.35))'}} />
        </div>
      ) : null}
    </div>
  );
};

// Handwritten annotation + hand-drawn arrow that draws on
export const Callout: React.FC<OverlayProps> = ({o, t, theme}) => {
  const dir = S(o.arrow, 'down');
  const k = easeOut(prog(t, 0.15, 0.45));
  const len = 260;
  const paths: Record<string, string> = {
    down: 'M60 10 C 40 60, 90 110, 60 170 M38 140 L60 172 L84 146',
    'down-left': 'M150 10 C 120 70, 80 110, 30 160 M28 118 L28 162 L72 160',
    'down-right': 'M20 10 C 50 70, 90 110, 140 160 M142 118 L142 162 L98 160',
    up: 'M60 170 C 80 120, 30 60, 60 10 M36 42 L60 8 L84 40',
    left: 'M170 60 C 120 40, 70 90, 10 60 M44 36 L8 60 L42 86',
    right: 'M10 60 C 60 40, 110 90, 170 60 M136 36 L172 60 L138 86',
  };
  const color = S(o.color) || theme.accent;
  const arrow = (
    <svg width={180} height={180} viewBox="0 0 180 180" style={{overflow: 'visible'}}>
      <path
        d={paths[dir] ?? paths.down}
        fill="none"
        stroke={color}
        strokeWidth={7}
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeDasharray={len * 2}
        strokeDashoffset={len * 2 * (1 - k)}
        style={{filter: 'drop-shadow(0 3px 6px rgba(0,0,0,0.5))'}}
      />
    </svg>
  );
  const label = (
    <div
      style={{
        fontFamily: theme.hand,
        fontWeight: 700,
        fontSize: N(o.size, 72),
        color,
        whiteSpace: 'nowrap',
        textShadow: '0 4px 14px rgba(0,0,0,0.65)',
        transform: `rotate(${N(o.tilt, -4)}deg)`,
      }}
    >
      {S(o.text)}
    </div>
  );
  const vertical = dir.startsWith('down') || dir === 'up';
  return (
    <div style={{display: 'flex', flexDirection: vertical ? 'column' : 'row', alignItems: 'center', gap: 6}}>
      {dir === 'up' || dir === 'left' ? arrow : null}
      {label}
      {dir !== 'up' && dir !== 'left' ? arrow : null}
    </div>
  );
};

export const Flash: React.FC<OverlayProps> = ({o, t}) => (
  <AbsoluteFill style={{background: S(o.color, '#FFFFFF'), opacity: N(o.peak, 0.85) * (1 - easeOut(prog(t, 0, N(o.len, 0.22))))}} />
);

// Full-screen dark outro: kicker, numbered recap list, big CTA, tagline
export const EndCard: React.FC<OverlayProps> = ({o, t, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const items = (o.items as string[]) ?? [];
  const bgK = easeOut(prog(t, 0, 0.35));
  const titleK = pop(frame, fps, 0.25 + items.length * 0.12, 200, 12);
  return (
    <AbsoluteFill style={{background: `rgba(14,14,14,${0.97 * bgK})`, alignItems: 'center', justifyContent: 'center'}}>
      <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', width: 860, opacity: bgK}}>
        <Kicker theme={theme} text={S(o.kicker)} dot={false} size={28} />
        <div style={{width: 90, height: 6, borderRadius: 6, background: 'rgba(255,255,255,0.75)', margin: '18px 0 46px'}} />
        <div style={{display: 'flex', flexDirection: 'column', gap: 26, alignSelf: 'stretch', paddingLeft: 40}}>
          {items.map((it, i) => {
            const k = easeOut(prog(t, 0.2 + i * 0.12, 0.35));
            return (
              <div key={i} style={{display: 'flex', alignItems: 'baseline', gap: 28, opacity: k, transform: `translateX(${(1 - k) * -40}px)`}}>
                <div style={{fontFamily: theme.display, fontWeight: 800, fontSize: 36, color: theme.accent, width: 58}}>
                  {String(i + 1).padStart(2, '0')}
                </div>
                <div style={{fontFamily: theme.display, fontWeight: 800, fontSize: fitSize(it, 48, 720), color: theme.text, textTransform: 'uppercase', lineHeight: 1.1}}>
                  <Rich text={it} accent={theme.accent} />
                </div>
              </div>
            );
          })}
        </div>
        <div
          style={{
            marginTop: 90,
            fontFamily: theme.display,
            fontWeight: 900,
            fontSize: 138,
            letterSpacing: -5,
            color: theme.text,
            transform: `scale(${0.6 + 0.4 * titleK})`,
            opacity: clamp(titleK * 2),
            textTransform: 'uppercase',
          }}
        >
          {S(o.title, 'SAVE THIS.')}
        </div>
        {o.tagline ? (
          <div
            style={{
              marginTop: 18,
              fontFamily: theme.display,
              fontWeight: 800,
              fontSize: 40,
              letterSpacing: 3,
              color: theme.accent,
              textTransform: 'uppercase',
              opacity: easeOut(prog(t, 0.5 + items.length * 0.12, 0.4)),
            }}
          >
            {S(o.tagline)}
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};

// Monospace label box (explainer look). color: dark | teal | light | ice | red | purple | plain (no box, accent text)
const TAGS: Record<string, [string, string]> = {
  dark: ['#141010', '#FFFFFF'],
  teal: ['#22A2A5', '#031314'],
  light: ['#ECE6DE', '#111111'],
  ice: ['#BCE3EC', '#0A1A1E'],
  red: ['#D23A2E', '#FFFFFF'],
  purple: ['#A68AFA', '#0B0614'],
};
export const Tag: React.FC<OverlayProps> = ({o, theme}) => {
  const size = N(o.size, 30);
  const [bg, fg] = TAGS[S(o.color, 'dark')] ?? ['transparent', theme.accent];
  const boxed = S(o.bg, bg) !== 'transparent';
  return (
    <div
      style={{
        background: S(o.bg, bg),
        color: S(o.fg, fg),
        fontFamily: theme.mono,
        fontWeight: 700,
        fontSize: size,
        lineHeight: 1,
        letterSpacing: size * 0.14,
        textTransform: 'uppercase',
        whiteSpace: 'nowrap',
        padding: boxed ? `${size * 0.32}px ${size * 0.42}px ${size * 0.3}px ${size * 0.56}px` : 0,
        borderRadius: 3,
        boxShadow: boxed ? '0 6px 16px rgba(0,0,0,0.22)' : 'none',
      }}
    >
      {S(o.text)}
    </div>
  );
};

export const textOverlays = {hook: Hook, title: Title, chip: Chip, stat: Stat, callout: Callout, flash: Flash, endcard: EndCard, tag: Tag};
