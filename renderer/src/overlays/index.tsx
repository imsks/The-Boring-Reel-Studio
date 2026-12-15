import React from 'react';
import {AbsoluteFill, Sequence, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {clamp, easeOut, lerp, prog} from '../anim';
import type {Theme} from '../theme';
import type {Enter, Exit, OverlayBase} from '../types';
import {mediaOverlays} from './media';
import {cinemaOverlays} from './cinema';
import {microOverlays} from './micro';
import {pmOverlays} from './pm';
import {textOverlays} from './text';
import type {OverlayProps} from './types';
import {uiOverlays} from './ui';

import catalogJson from './catalog.json';
import customCatalogJson from './custom/catalog.json';
import {customOverlays} from './custom';

type CatalogEntry = {kind?: string; x?: number; y?: number; enter?: Enter; exit?: Exit};
// catalog.json is the single source for overlay defaults (also read by the plan compiler, evals and `reel docs`)
const CATALOG = {...catalogJson.overlays, ...customCatalogJson.overlays} as Record<string, CatalogEntry>;

export const REGISTRY: Record<string, React.FC<OverlayProps>> = {
  ...textOverlays,
  ...mediaOverlays,
  ...uiOverlays,
  ...pmOverlays,
  ...cinemaOverlays,
  ...microOverlays,
  ...customOverlays,
};

const drift = [
  ...Object.keys(REGISTRY).filter((k) => !CATALOG[k]).map((k) => `${k}: component without a catalog.json entry`),
  ...Object.keys(CATALOG).filter((k) => !REGISTRY[k]).map((k) => `${k}: catalog.json entry without a component`),
];
if (drift.length) throw new Error(`overlay catalogue out of sync - ${drift.join('; ')}`);

const FULLSCREEN = new Set(Object.keys(CATALOG).filter((k) => CATALOG[k].kind === 'fullscreen'));

// default centre position + entrance per type (overlay zone for talking heads is the top third)
export const DEFAULTS: Record<string, {x?: number; y?: number; enter?: Enter; exit?: Exit}> = Object.fromEntries(
  Object.entries(CATALOG).map(([k, {x, y, enter, exit}]) => [k, {x, y, enter, exit}]),
);

const OUT = 0.22;

const OverlayBody: React.FC<{o: OverlayBase; theme: Theme}> = ({o, theme}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const t = frame / fps;
  const dur = o.e - o.s;
  const Comp = REGISTRY[o.type];
  if (!Comp) throw new Error(`unknown overlay type "${o.type}"`);
  const d = DEFAULTS[o.type] ?? {};
  const enter = o.enter ?? d.enter ?? 'pop';
  const exit = o.exit ?? d.exit ?? 'fade';
  const kin = enter === 'none' ? 1 : enter === 'fade' ? easeOut(prog(t, 0, 0.3)) : spring({frame, fps, config: {damping: 15, stiffness: 170, mass: 0.75}});
  const kout = exit === 'none' ? 0 : clamp((t - (dur - OUT)) / OUT);
  const body = <Comp o={o} t={t} T={o.s + t} dur={dur} theme={theme} />;

  let opacity = 1;
  let tf = '';
  if (enter === 'pop') {
    tf += `scale(${lerp(0.55, 1, kin)}) `;
    opacity *= clamp(kin * 2.2);
  } else if (enter === 'slide-up') {
    tf += `translateY(${(1 - kin) * 90}px) `;
    opacity *= clamp(kin * 1.6);
  } else if (enter === 'slide-down') {
    tf += `translateY(${-(1 - kin) * 90}px) `;
    opacity *= clamp(kin * 1.6);
  } else if (enter === 'slide-left') {
    tf += `translateX(${(1 - kin) * 160}px) `;
    opacity *= clamp(kin * 1.6);
  } else if (enter === 'slide-right') {
    tf += `translateX(${-(1 - kin) * 160}px) `;
    opacity *= clamp(kin * 1.6);
  } else if (enter === 'drop') {
    tf += `translateY(${-(1 - kin) * 280}px) rotate(${(1 - kin) * -9}deg) scale(${1 + (1 - kin) * 0.18}) `;
    opacity *= clamp(kin * 3);
  } else if (enter === 'fade') {
    opacity *= kin;
  }
  if (exit === 'fade') opacity *= 1 - kout;
  if (exit === 'pop') {
    tf += `scale(${1 - 0.45 * kout}) `;
    opacity *= 1 - kout;
  }
  if (exit === 'slide-up') {
    tf += `translateY(${-kout * 70}px) `;
    opacity *= 1 - kout;
  }
  if (exit === 'slide-down') {
    tf += `translateY(${kout * 70}px) `;
    opacity *= 1 - kout;
  }

  if (FULLSCREEN.has(o.type)) {
    const fades = o.type === 'broll' || o.type === 'scene';
    return <AbsoluteFill style={{opacity: fades ? opacity : 1 - (exit === 'none' ? 0 : kout)}}>{body}</AbsoluteFill>;
  }
  const x = (o.x ?? d.x ?? 0.5) * width;
  const y = (o.y ?? d.y ?? 0.22) * height;
  return (
    <div
      style={{
        position: 'absolute',
        left: x,
        top: y,
        transform: `translate(-50%, -50%) ${tf} rotate(${o.rotate ?? 0}deg) scale(${o.scale ?? 1})`,
        opacity,
        transformOrigin: 'center center',
      }}
    >
      {body}
    </div>
  );
};

export const OverlayLayer: React.FC<{o: OverlayBase; theme: Theme}> = ({o, theme}) => {
  const {fps} = useVideoConfig();
  const from = Math.round(o.s * fps);
  const dur = Math.max(1, Math.round((o.e - o.s) * fps));
  return (
    <Sequence from={from} durationInFrames={dur} layout="none" name={`${o.type} ${o.s.toFixed(2)}s`}>
      <OverlayBody o={o} theme={theme} />
    </Sequence>
  );
};
