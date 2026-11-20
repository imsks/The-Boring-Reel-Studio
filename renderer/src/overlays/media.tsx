import React from 'react';
import {AbsoluteFill, Img, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {easeOut, pop, prog, rand} from '../anim';
import {Backdrop, Card, Emoji, Kicker, Logo, Marked, logoTitle} from '../primitives';
import type {OverlayProps} from './types';

const S = (v: unknown, d = '') => (typeof v === 'string' ? v : d);
const N = (v: unknown, d: number) => (typeof v === 'number' ? v : d);

const torn = (seed: number, amp = 1.4, step = 2.5) => {
  const top: string[] = [];
  const bot: string[] = [];
  for (let x = 0; x <= 100.001; x += step) {
    top.push(`${x.toFixed(2)}% ${(rand(seed + x) * amp).toFixed(2)}%`);
    bot.push(`${(100 - x).toFixed(2)}% ${(100 - rand(seed + 50 + x) * amp).toFixed(2)}%`);
  }
  return `polygon(${[...top, ...bot].join(',')})`;
};

// Newspaper cutting. Keep headlines factual + attributed (masthead/date = the real source).
export const News: React.FC<OverlayProps> = ({o, t, theme}) => {
  const w = N(o.w, 860);
  const markK = easeOut(prog(t, N(o.markAt, 0.55), 0.5));
  const body = S(o.body);
  const seed = N(o.seed, 7);
  return (
    <div style={{filter: 'drop-shadow(0 26px 40px rgba(0,0,0,0.45)) drop-shadow(0 6px 10px rgba(0,0,0,0.3))'}}>
      <div
        style={{
          width: w,
          position: 'relative',
          clipPath: torn(seed),
          background: theme.paper,
          padding: '44px 46px 52px',
          color: '#141414',
          boxSizing: 'border-box',
        }}
      >
        <Img
          src={staticFile(S(o.texture, 'assets/textures/paper_paper005.jpg'))}
          style={{position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', opacity: 0.32, mixBlendMode: 'multiply'}}
        />
        <div style={{position: 'relative'}}>
          <div style={{fontFamily: 'UnifrakturMaguntia', fontSize: N(o.mastSize, 58), textAlign: 'center', lineHeight: 1.05}}>{S(o.masthead)}</div>
          <div style={{borderTop: '3px solid #141414', borderBottom: '1px solid #141414', height: 4, margin: '12px 0 8px'}} />
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              fontFamily: 'Old Standard TT',
              fontSize: 19,
              letterSpacing: 2,
              textTransform: 'uppercase',
              color: '#333',
            }}
          >
            <span>{S(o.place, 'New Delhi')}</span>
            <span>{S(o.date)}</span>
            <span>{S(o.section, 'Education')}</span>
          </div>
          <div style={{borderTop: '1px solid #141414', margin: '8px 0 22px'}} />
          <div style={{fontFamily: 'Playfair Display', fontWeight: 800, fontSize: N(o.size, 60), lineHeight: 1.04, letterSpacing: -0.5}}>
            <Marked text={S(o.headline)} mark={S(o.highlight) || undefined} k={markK} color={S(o.markColor) || 'rgba(200,247,62,0.85)'} />
          </div>
          {o.dek ? (
            <div style={{fontFamily: 'Old Standard TT', fontStyle: 'italic', fontSize: 29, lineHeight: 1.25, color: '#2a2a2a', marginTop: 16}}>
              {S(o.dek)}
            </div>
          ) : null}
          {o.image ? (
            <Img
              src={staticFile(S(o.image))}
              style={{width: '100%', height: N(o.imageH, 300), objectFit: 'cover', marginTop: 20, filter: 'grayscale(1) contrast(1.15)', mixBlendMode: 'multiply'}}
            />
          ) : null}
          <div style={{columnCount: 2, columnGap: 28, marginTop: 20}}>
            {body ? (
              <div style={{fontFamily: 'Old Standard TT', fontSize: 20, lineHeight: 1.35, textAlign: 'justify', color: '#2b2b2b'}}>{body}</div>
            ) : (
              Array.from({length: N(o.bars, 8)}).map((_, i) => (
                <div key={i} style={{height: 9, margin: '0 0 11px', borderRadius: 2, background: 'rgba(20,20,20,0.28)', width: `${72 + rand(seed + i * 3) * 28}%`}} />
              ))
            )}
          </div>
          {o.credit ? (
            <div style={{fontFamily: theme.body, fontSize: 17, color: '#555', marginTop: 14, textAlign: 'right'}}>{S(o.credit)}</div>
          ) : null}
        </div>
      </div>
    </div>
  );
};

// Photo / screenshot card: frame polaroid | rounded | none, optional tape + handwritten caption
export const ImageCard: React.FC<OverlayProps> = ({o, t, theme}) => {
  const w = N(o.w, 680);
  const h = N(o.h, Math.round(w * 0.66));
  const frame = S(o.frame, 'rounded');
  const radius = N(o.radius, frame === 'polaroid' ? 6 : frame === 'rounded' ? 26 : 4);
  const img = (
    <Img
      src={staticFile(S(o.src))}
      style={{
        width: w,
        height: h,
        objectFit: (S(o.fit, 'cover') as 'cover' | 'contain'),
        borderRadius: frame === 'rounded' ? Math.max(0, radius - 4) : 2,
        display: 'block',
        background: frame === 'none' ? 'transparent' : '#222',
        transform: `scale(${1 + 0.04 * prog(t, 0, 6)})`,
      }}
    />
  );
  const tape = (x: number, rot: number) => (
    <div
      style={{
        position: 'absolute',
        top: -24,
        left: x,
        width: 150,
        height: 46,
        background: 'rgba(245,240,220,0.78)',
        transform: `rotate(${rot}deg)`,
        boxShadow: '0 2px 6px rgba(0,0,0,0.18)',
      }}
    />
  );
  return (
    <div style={{position: 'relative', filter: 'drop-shadow(0 24px 40px rgba(0,0,0,0.42))'}}>
      <div
        style={{
          background: frame === 'polaroid' ? '#FBFBF8' : 'transparent',
          padding: frame === 'polaroid' ? '22px 22px 0' : 0,
          borderRadius: radius,
          overflow: 'hidden',
          border: frame === 'rounded' ? `${N(o.border, 4)}px solid rgba(255,255,255,0.92)` : 'none',
        }}
      >
        <div style={{overflow: 'hidden', borderRadius: frame === 'rounded' ? Math.max(0, radius - 4) : 2}}>{img}</div>
        {frame === 'polaroid' ? (
          <div style={{fontFamily: theme.hand, fontWeight: 700, fontSize: 54, color: '#1b1b1b', textAlign: 'center', padding: '10px 0 18px'}}>
            {S(o.caption)}
          </div>
        ) : null}
      </div>
      {o.tape ? (
        <>
          {tape(-30, -14)}
          {tape(w - 100, 12)}
        </>
      ) : null}
      {frame !== 'polaroid' && o.caption ? (
        <div
          style={{
            position: 'absolute',
            left: '50%',
            bottom: -34,
            transform: 'translateX(-50%)',
            background: theme.card,
            color: theme.text,
            borderRadius: 40,
            padding: '12px 28px',
            fontFamily: theme.display,
            fontWeight: 800,
            fontSize: 32,
            whiteSpace: 'nowrap',
            textTransform: 'uppercase',
          }}
        >
          {S(o.caption)}
        </div>
      ) : null}
      {o.credit ? (
        <div style={{position: 'absolute', right: 12, bottom: 10, fontFamily: theme.body, fontSize: 16, color: 'rgba(255,255,255,0.8)'}}>{S(o.credit)}</div>
      ) : null}
    </div>
  );
};

// Fluent 3D emoji sticker with idle motion
export const Sticker: React.FC<OverlayProps> = ({o, t, theme}) => {
  const anim = S(o.anim, 'float');
  const size = N(o.size, 220);
  const ph = N(o.phase, 0);
  let tf = '';
  if (anim === 'float') tf = `translateY(${Math.sin(t * 2.4 + ph) * 10}px) rotate(${Math.sin(t * 1.7 + ph) * 4}deg)`;
  if (anim === 'bounce') tf = `translateY(${-Math.abs(Math.sin(t * 5 + ph)) * 26}px)`;
  if (anim === 'wiggle') tf = `rotate(${Math.sin(t * 9 + ph) * 9}deg)`;
  if (anim === 'spin') tf = `rotate(${t * 140}deg)`;
  if (anim === 'pulse') tf = `scale(${1 + Math.sin(t * 6 + ph) * 0.05})`;
  return (
    <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 6}}>
      <div style={{transform: tf}}>
        <Emoji name={S(o.name)} size={size} style={{filter: 'drop-shadow(0 16px 22px rgba(0,0,0,0.35))'}} />
      </div>
      {o.label ? (
        <div
          style={{
            background: theme.card,
            color: theme.text,
            borderRadius: 40,
            padding: '10px 24px',
            fontFamily: theme.display,
            fontWeight: 800,
            fontSize: N(o.labelSize, 38),
            textTransform: 'uppercase',
            whiteSpace: 'nowrap',
            boxShadow: theme.shadow,
          }}
        >
          {S(o.label)}
        </div>
      ) : null}
    </div>
  );
};

type LogoItem = {name: string; label?: string; at?: number};

// Row of brand tiles that pop in one by one (use `at` = the word's time)
export const Logos: React.FC<OverlayProps> = ({o, T, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const items = ((o.items as LogoItem[]) ?? []).map((it, i) => ({...it, at: it.at ?? o.s + 0.15 + i * 0.25}));
  const tile = N(o.tile, 150);
  return (
    <Card theme={theme} pad="28px 36px 30px" style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 22}}>
      {o.title ? <Kicker theme={theme} text={S(o.title)} size={26} /> : null}
      <div style={{display: 'flex', gap: 28}}>
        {items.map((it, i) => {
          const k = pop(frame, fps, (it.at as number) - o.s, 220, 12);
          const on = T >= (it.at as number);
          return (
            <div key={i} style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 12, transform: `scale(${on ? k : 0})`}}>
              <div
                style={{
                  width: tile,
                  height: tile,
                  borderRadius: 32,
                  background: '#FFFFFF',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  boxShadow: '0 10px 24px rgba(0,0,0,0.35)',
                }}
              >
                <Logo name={it.name} size={tile * 0.56} />
              </div>
              <div style={{fontFamily: theme.display, fontWeight: 800, fontSize: 28, color: theme.text, whiteSpace: 'nowrap'}}>
                {it.label ?? logoTitle(it.name)}
              </div>
            </div>
          );
        })}
      </div>
    </Card>
  );
};

// Full-frame image with Ken Burns; optional title strip
export const Broll: React.FC<OverlayProps> = ({o, t, dur, theme}) => {
  const z0 = N(o.zoomFrom, 1.0);
  const z1 = N(o.zoomTo, 1.12);
  const z = z0 + (z1 - z0) * prog(t, 0, dur);
  return (
    <AbsoluteFill style={{background: '#000'}}>
      <Img src={staticFile(S(o.src))} style={{width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${z})`}} />
      <AbsoluteFill style={{background: `linear-gradient(180deg, rgba(0,0,0,${N(o.darken, 0.35)}) 0%, rgba(0,0,0,0) 40%, rgba(0,0,0,${N(o.darken, 0.35)}) 100%)`}} />
      {o.title ? (
        <div style={{position: 'absolute', top: 260, left: 0, right: 0, display: 'flex', justifyContent: 'center'}}>
          <Card theme={theme} pad="22px 40px">
            <div style={{fontFamily: theme.display, fontWeight: 900, fontSize: 64, textTransform: 'uppercase', color: theme.text}}>{S(o.title)}</div>
          </Card>
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

// Explainer scene backdrop that hides the camera; its titles, images and tags go on top. h < 1 covers only the top
// part of the frame (h = source.split swaps the split-screen panel, e.g. dark/binary, while the face stays visible)
export const Scene: React.FC<OverlayProps> = ({o}) => (
  <div style={{position: 'absolute', left: 0, right: 0, top: 0, height: `${N(o.h, 1) * 100}%`, overflow: 'hidden'}}>
    <Backdrop kind={S(o.bg, 'paper')} />
  </div>
);

export const mediaOverlays = {news: News, image: ImageCard, sticker: Sticker, logos: Logos, broll: Broll, scene: Scene};
