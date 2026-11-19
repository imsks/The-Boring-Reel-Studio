import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {clamp, easeOut, fitSize, pop, prog} from '../anim';
import {Icon, Rich} from '../primitives';
import type {OverlayProps} from './types';

const S = (v: unknown, d = '') => (typeof v === 'string' ? v : d);
const N = (v: unknown, d: number) => (typeof v === 'number' ? v : d);

// Framework letter boxes (CIRCLES, STAR, RICE, AARRR...) with the current letter lit + big step title
export const Framework: React.FC<OverlayProps> = ({o, t, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const letters = S(o.letters, 'CIRCLES').split('');
  const active = N(o.active, 0);
  const box = N(o.box, 66);
  const title = S(o.title);
  const tk = pop(frame, fps, 0.12, 190, 14);
  return (
    <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 22}}>
      <div style={{display: 'flex', gap: 10}}>
        {letters.map((l, i) => {
          const isActive = i === active;
          const done = i < active;
          const k = easeOut(prog(t, i * 0.04, 0.25));
          return (
            <div
              key={i}
              style={{
                width: box,
                height: box,
                borderRadius: 14,
                border: `3px solid ${isActive || done ? theme.accent : 'rgba(200,247,62,0.35)'}`,
                background: isActive ? theme.accent : 'transparent',
                color: isActive ? theme.accentInk : done ? theme.accent : 'rgba(200,247,62,0.45)',
                fontFamily: theme.display,
                fontWeight: 900,
                fontSize: box * 0.5,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                boxSizing: 'border-box',
                opacity: k,
                transform: `translateY(${(1 - k) * 18}px) scale(${isActive ? 1 + 0.06 * Math.sin(t * 5) : 1})`,
              }}
            >
              {l}
            </div>
          );
        })}
      </div>
      {title ? (
        <div
          style={{
            fontFamily: theme.display,
            fontWeight: 900,
            fontSize: fitSize(title, N(o.size, 104), 900),
            color: theme.accent,
            textTransform: 'uppercase',
            letterSpacing: -1,
            lineHeight: 1,
            transform: `scale(${0.7 + 0.3 * tk})`,
            opacity: clamp(tk * 2),
            whiteSpace: 'nowrap',
          }}
        >
          {title}
        </div>
      ) : null}
      {o.sub ? (
        <div style={{fontFamily: theme.body, fontWeight: 500, fontSize: 38, color: theme.text, opacity: easeOut(prog(t, 0.3, 0.3)), marginTop: -8}}>
          {S(o.sub)}
        </div>
      ) : null}
    </div>
  );
};

type Pill = {text: string; icon?: string; at?: number};

// Stacked outlined pills (AI PM signature); flow: true adds down-arrows between them
export const Pills: React.FC<OverlayProps> = ({o, T, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const items = ((o.items as Pill[]) ?? []).map((p, i) => ({...p, at: p.at ?? o.s + 0.2 + i * 0.45}));
  const flow = o.flow === true;
  return (
    <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: flow ? 6 : 18}}>
      {o.kicker ? (
        <div style={{display: 'flex', alignItems: 'center', gap: 12, marginBottom: 6}}>
          {o.kickerIcon ? <Icon name={S(o.kickerIcon)} size={34} color={theme.accent} /> : null}
          <div style={{fontFamily: theme.display, fontWeight: 800, fontSize: 30, letterSpacing: 6, color: theme.accent, textTransform: 'uppercase'}}>
            {S(o.kicker)}
          </div>
        </div>
      ) : null}
      {o.title ? (
        <div style={{fontFamily: theme.display, fontWeight: 900, fontSize: fitSize(S(o.title), N(o.titleSize, 68), 920), color: theme.accent, marginBottom: 14, whiteSpace: 'nowrap'}}>
          <Rich text={S(o.title)} accent={theme.text} />
        </div>
      ) : null}
      {items.map((p, i) => {
        const k = pop(frame, fps, (p.at as number) - o.s, 210, 14);
        const on = T >= (p.at as number);
        return (
          <React.Fragment key={i}>
            {flow && i > 0 ? (
              <div style={{opacity: on ? 1 : 0}}>
                <Icon name="arrow-down" size={34} color={theme.accent} stroke={2.6} />
              </div>
            ) : null}
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 16,
                border: `3px solid ${theme.accent}`,
                borderRadius: 60,
                padding: '16px 34px',
                background: 'rgba(14,14,14,0.85)',
                transform: `scale(${on ? k : 0})`,
                opacity: on ? clamp(k * 2) : 0,
              }}
            >
              {p.icon ? <Icon name={p.icon} size={40} color={theme.accent} stroke={2.4} /> : null}
              <div style={{fontFamily: theme.body, fontWeight: 700, fontSize: N(o.size, 40), color: theme.accent, whiteSpace: 'nowrap'}}>
                <Rich text={p.text} accent={theme.text} />
              </div>
            </div>
          </React.Fragment>
        );
      })}
    </div>
  );
};

export const pmOverlays = {framework: Framework, pills: Pills};
