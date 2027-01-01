import React from 'react';
import {spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {clamp, easeOut, lerp} from './anim';
import type {Theme} from './theme';
import type {CaptionChunk, CaptionsData} from './types';

const STYLE = {
  'bold-caps': {size: 78, weight: 900, upper: true, stroke: 14, family: 'display' as const, track: -1},
  minimal: {size: 52, weight: 600, upper: false, stroke: 0, family: 'body' as const, track: 0},
  boxed: {size: 68, weight: 900, upper: true, stroke: 0, family: 'display' as const, track: -0.5},
  // cinematic: extended caps with a soft dark halo instead of an outline
  cine: {size: 46, weight: 800, upper: true, stroke: 0, family: 'display' as const, track: 1.5},
};

const Line: React.FC<{chunk: CaptionChunk; t: number; theme: Theme; cap: CaptionsData; layer: 'stroke' | 'fill'}> = ({
  chunk,
  t,
  theme,
  cap,
  layer,
}) => {
  const st = STYLE[cap.style ?? 'bold-caps'];
  const size = cap.size ?? st.size;
  const active = cap.active ?? 'bump';
  const family = cap.font
    ? (theme as unknown as Record<string, string>)[cap.font] ?? cap.font
    : st.family === 'display'
      ? theme.display
      : theme.body;
  return (
    <div
      style={{
        display: 'flex',
        flexWrap: 'wrap',
        justifyContent: cap.align === 'left' ? 'flex-start' : 'center',
        columnGap: size * 0.36,
        rowGap: 0,
        fontFamily: family,
        fontWeight: cap.weight ?? st.weight,
        fontStyle: cap.italic ? 'italic' : 'normal',
        fontSize: size,
        lineHeight: 1.12,
        letterSpacing: st.track,
        textTransform: cap.upper ?? st.upper ? 'uppercase' : 'none',
        textAlign: cap.align === 'left' ? 'left' : 'center',
      }}
    >
      {chunk.words.map((w, i) => {
        const on = t >= w.s - 0.03 && t < w.e + 0.04;
        const bump = active === 'bump' && on ? 1 + 0.05 * easeOut(clamp((t - w.s + 0.03) / 0.1)) : 1;
        const dim = active === 'karaoke' && t < w.s - 0.03 ? 0.45 : 1;
        const color = w.hl ? theme.accent : cap.color ?? theme.text;
        const strokeStyle: React.CSSProperties =
          layer === 'stroke'
            ? {color: 'transparent', WebkitTextStroke: `${st.stroke}px rgba(0,0,0,0.92)`, textShadow: '0 8px 26px rgba(0,0,0,0.55)'}
            : {color};
        return (
          <span key={i} style={{display: 'inline-block', transform: `scale(${bump})`, opacity: dim, ...strokeStyle}}>
            {w.w}
          </span>
        );
      })}
    </div>
  );
};

export const Captions: React.FC<{cap: CaptionsData; theme: Theme}> = ({cap, theme}) => {
  const frame = useCurrentFrame();
  const {fps, height, width} = useVideoConfig();
  const t = frame / fps;
  const chunk = cap.chunks.find((c) => t >= c.s && t < c.e);
  if (!chunk) return null;
  const spk = chunk.speaker ? cap.speakers?.[chunk.speaker] : undefined;
  const c2 = spk?.color ? {...cap, color: spk.color} : cap;
  const boxW = cap.w ?? width - 180;
  const left = (cap.x ?? 0.5) * width - boxW / 2;
  const justify = cap.align === 'left' ? 'flex-start' : 'center';
  const k = spring({frame: frame - Math.round(chunk.s * fps), fps, config: {damping: 16, stiffness: 300, mass: 0.55}});
  const st = cap.style ?? 'bold-caps';
  const boxed = st === 'boxed';
  const size = cap.size ?? STYLE[st].size;
  return (
    <div
      style={{
        position: 'absolute',
        left,
        width: boxW,
        top: (cap.y ?? 0.775) * height,
        transform: `translateY(-50%) scale(${lerp(0.86, 1, k)})`,
        transformOrigin: cap.align === 'left' ? '0% 50%' : '50% 50%',
        opacity: clamp(k * 3),
        display: 'flex',
        flexDirection: 'column',
        alignItems: justify,
      }}
    >
      {spk?.label ? (
        <div
          style={{
            fontFamily: theme.mono,
            fontWeight: 700,
            fontSize: Math.round(size * 0.36),
            letterSpacing: size * 0.06,
            color: spk.color ?? theme.muted,
            textTransform: 'uppercase',
            marginBottom: size * 0.18,
            textShadow: '0 2px 8px rgba(0,0,0,0.8)',
          }}
        >
          {spk.label}
        </div>
      ) : null}
      <div
        style={{
          position: 'relative',
          background: boxed ? cap.bg ?? 'rgba(14,14,14,0.9)' : 'transparent',
          borderRadius: boxed ? size * 0.32 : 0,
          padding: boxed ? `${size * 0.15}px ${size * 0.38}px ${size * 0.2}px` : 0,
          textShadow:
            st === 'minimal'
              ? '0 3px 14px rgba(0,0,0,0.75)'
              : st === 'cine'
                ? '0 2px 4px rgba(0,0,0,0.9), 0 6px 26px rgba(0,0,0,0.95)'
                : undefined,
        }}
      >
        {st === 'bold-caps' ? (
          <>
            <Line chunk={chunk} t={t} theme={theme} cap={c2} layer="stroke" />
            <div style={{position: 'absolute', inset: 0}}>
              <Line chunk={chunk} t={t} theme={theme} cap={c2} layer="fill" />
            </div>
          </>
        ) : (
          <Line chunk={chunk} t={t} theme={theme} cap={c2} layer="fill" />
        )}
      </div>
    </div>
  );
};
