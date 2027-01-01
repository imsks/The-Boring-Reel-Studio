import React from 'react';
import {AbsoluteFill, Audio, Freeze, OffthreadVideo, Sequence, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {clamp, easeInOut, lerp, prog} from './anim';
import {Captions} from './Captions';
import {loadAllFonts} from './fonts';
import {OverlayLayer} from './overlays';
import {Space, SpaceTop} from './overlays/cinema';
import {Backdrop} from './primitives';
import {themeOf} from './theme';
import type {CameraFrame, Edit, FrameKey, Zoom} from './types';

loadAllFonts();

export const zoomAt = (t: number, zooms: Zoom[] = []) => {
  for (const z of zooms) {
    if (t < z.s || t >= z.e) continue;
    const m = z.mode ?? 'cut';
    if (m === 'cut') return z.scale;
    if (m === 'push') return 1 + (z.scale - 1) * easeInOut(prog(t, z.s, z.e - z.s));
    const kin = easeInOut(prog(t, z.s, 0.45));
    const kout = easeInOut(prog(t, z.e - 0.45, 0.45));
    return 1 + (z.scale - 1) * kin * (1 - kout);
  }
  return 1;
};

// split > 0: the camera fills the bottom (1 - split) of the frame with the eye line (anchorY) at 42% of that part
const Video: React.FC<{src: string; zooms?: Zoom[]; anchorY: number; split: number; fit?: string}> = ({src, zooms, anchorY, split, fit}) => {
  const frame = useCurrentFrame();
  const {fps, height} = useVideoConfig();
  const s = zoomAt(frame / fps, zooms);
  const h = (1 - split) * height;
  const panel = split > 0 && fit === 'panel';
  const shift = split && !panel ? Math.min(Math.max(anchorY * height - 0.42 * h, 0), height - h) : 0;
  return (
    <div style={{position: 'absolute', left: 0, right: 0, top: split * height, height: h, overflow: 'hidden'}}>
      <div style={{position: 'absolute', left: 0, right: 0, top: -shift, height: panel ? h : height, transform: `scale(${s})`, transformOrigin: `50% ${panel ? 42 : anchorY * 100}%`}}>
        <OffthreadVideo src={staticFile(src)} muted style={{width: '100%', height: '100%', objectFit: 'cover'}} />
      </div>
    </div>
  );
};

type Layout = Required<Omit<FrameKey, 'ease'>> & {ease: number};
const mix = (a: Layout, b: Layout, k: number): Layout => ({
  ...b,
  x: lerp(a.x, b.x, k),
  y: lerp(a.y, b.y, k),
  w: lerp(a.w, b.w, k),
  h: lerp(a.h, b.h, k),
  rot: lerp(a.rot, b.rot, k),
  zoom: lerp(a.zoom, b.zoom, k),
});

// card layout at time t: each key eases in from wherever the card was when it started (moves may overlap)
export const frameAt = (t: number, keys: FrameKey[]): Layout => {
  const full: Layout[] = [];
  for (const k of keys) {
    const prev = full[full.length - 1] ?? {t: 0, x: 0.5, y: 0.5, w: 900, h: 1100, rot: 0, zoom: 1, ease: 0.6};
    full.push({...prev, ease: 0.6, ...k} as Layout);
  }
  full.sort((a, b) => a.t - b.t);
  let from = full[0];
  let to = full[0];
  for (const k of full.slice(1)) {
    if (k.t > t) break;
    from = mix(from, to, easeInOut(prog(k.t, to.t, to.ease)));
    to = k;
  }
  return mix(from, to, to === full[0] ? 1 : easeInOut(prog(t, to.t, to.ease)));
};

const FramedCamera: React.FC<{src: string; frame: CameraFrame; zooms?: Zoom[]; anchorY: number; srcFrames: number; size?: [number, number]}> = ({
  src,
  frame,
  size,
  zooms,
  anchorY,
  srcFrames,
}) => {
  const cur = useCurrentFrame();
  const {fps, width, height, durationInFrames} = useVideoConfig();
  const t = cur / fps;
  const f = frameAt(t, frame.keys);
  const b = frame.border ?? 12;
  const r = frame.radius ?? 30;
  const iw = f.w - 2 * b;
  const ih = f.h - 2 * b;
  // cover the card (camera video = composition size unless source.size says otherwise), eye line at `eye` of the card
  const [sw, sh] = size ?? [width, height];
  const s = Math.max(iw / sw, ih / sh) * f.zoom * zoomAt(t, zooms);
  const vw = sw * s;
  const vh = sh * s;
  const left = clamp(iw / 2 - vw / 2, iw - vw, 0);
  const top = clamp((frame.eye ?? 0.42) * ih - anchorY * vh, ih - vh, 0);
  const video = <OffthreadVideo src={staticFile(src)} muted style={{position: 'absolute', left, top, width: vw, height: vh}} />;
  const tape = (side: 'left' | 'right') => (
    <div
      style={{
        position: 'absolute',
        top: -20,
        [side]: Math.min(70, f.w * 0.09),
        width: Math.min(170, f.w * 0.24),
        height: 46,
        background: 'rgba(238,230,208,0.78)',
        boxShadow: '0 2px 6px rgba(0,0,0,0.12)',
        transform: `rotate(${side === 'left' ? -9 : 8}deg)`,
      }}
    />
  );
  return (
    <div
      style={{
        position: 'absolute',
        left: f.x * width - f.w / 2,
        top: f.y * height - f.h / 2,
        width: f.w,
        height: f.h,
        padding: b,
        boxSizing: 'border-box',
        background: frame.color ?? '#FFFFFF',
        borderRadius: r,
        boxShadow: '0 34px 70px rgba(48,38,28,0.30), 0 10px 22px rgba(48,38,28,0.18)',
        transform: `rotate(${f.rot}deg)`,
      }}
    >
      <div style={{position: 'relative', width: iw, height: ih, overflow: 'hidden', borderRadius: Math.max(0, r - b * 0.7), background: '#111'}}>
        <Sequence durationInFrames={Math.min(srcFrames, durationInFrames)} layout="none">
          {video}
        </Sequence>
        {srcFrames < durationInFrames ? (
          <Sequence from={srcFrames} layout="none">
            <Freeze frame={srcFrames - 1}>{video}</Freeze>
          </Sequence>
        ) : null}
      </div>
      {frame.tape ? (
        <>
          {tape('left')}
          {tape('right')}
        </>
      ) : null}
    </div>
  );
};

const FaceBubble: React.FC<{face: NonNullable<Edit['face']>}> = ({face}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const t = frame / fps;
  const size = face.size ?? 300;
  const k = (face.hide ?? []).reduce((m, {s, e}) => Math.min(m, 1 - Math.min(prog(t, s, 0.25), 1 - prog(t, e - 0.25, 0.25))), 1);
  const vis = clamp(Math.min(prog(t, 0, 0.3), k));
  return (
    <div
      style={{
        position: 'absolute',
        left: (face.x ?? 0.5) * width - size / 2,
        top: (face.y ?? 0.73) * height - size / 2,
        width: size,
        height: size,
        borderRadius: '50%',
        overflow: 'hidden',
        border: `6px solid ${face.ring ?? '#FFFFFF'}`,
        boxShadow: '0 18px 40px rgba(0,0,0,0.28)',
        opacity: vis,
        transform: `scale(${0.85 + 0.15 * vis})`,
      }}
    >
      <OffthreadVideo src={staticFile(face.video)} muted style={{width: '100%', height: '100%', objectFit: 'cover'}} />
    </div>
  );
};

const Background: React.FC<{kind: string; ink: string}> = ({kind, ink}) => (
  <AbsoluteFill
    style={{
      background: ink,
      backgroundImage:
        kind === 'grid'
          ? 'radial-gradient(rgba(255,255,255,0.07) 1.6px, transparent 1.6px), radial-gradient(ellipse at 50% 35%, rgba(200,247,62,0.07), transparent 65%)'
          : 'radial-gradient(ellipse at 50% 35%, rgba(255,255,255,0.05), transparent 70%)',
      backgroundSize: kind === 'grid' ? '36px 36px, 100% 100%' : '100% 100%',
    }}
  />
);

export const Reel: React.FC<Edit & {sourceDuration?: number}> = (edit) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames, height} = useVideoConfig();
  const t = frame / fps;
  const theme = themeOf(edit.theme, edit.brand);
  const overlays = edit.overlays ?? [];
  const framed = edit.source?.frame;
  // framed camera: scenes are the page behind the card, every other overlay goes on top of it
  const under = overlays.filter((o) => (o.z ?? 0) < 100 && !(framed && o.type === 'scene'));
  const pages = framed ? overlays.filter((o) => (o.z ?? 0) < 100 && o.type === 'scene') : [];
  const over = overlays.filter((o) => (o.z ?? 0) >= 100);
  const srcFrames = edit.sourceDuration ? Math.floor(edit.sourceDuration * fps) - 1 : durationInFrames;
  const split = edit.source?.split ?? 0;
  const anchorY = edit.source?.anchorY ?? 0.45;
  const scrim = (edit.scrim ?? []).reduce((m, s) => {
    const k = Math.min(prog(t, s.s, 0.3), 1 - prog(t, s.e - 0.3, 0.3));
    return Math.max(m, clamp(k) * (s.strength ?? 0.55));
  }, 0);

  return (
    <AbsoluteFill style={{backgroundColor: theme.ink}}>
      {edit.background === 'space' ? <Space /> : edit.background && edit.background !== 'none' ? <Background kind={edit.background} ink={theme.ink} /> : null}
      {edit.source && framed ? (
        <>
          <Backdrop kind={edit.source.panel ?? 'linen'} />
          {pages.map((o, i) => (
            <OverlayLayer key={`p${i}`} o={o} theme={theme} />
          ))}
          <FramedCamera src={edit.source.video} frame={framed} zooms={edit.zooms} anchorY={anchorY} srcFrames={srcFrames} size={edit.source.size} />
        </>
      ) : edit.source ? (
        <>
          <Sequence durationInFrames={Math.min(srcFrames, durationInFrames)} layout="none">
            <Video src={edit.source.video} zooms={edit.zooms} anchorY={anchorY} split={split} fit={edit.source.fit} />
          </Sequence>
          {srcFrames < durationInFrames ? (
            <Sequence from={srcFrames} layout="none">
              <Freeze frame={srcFrames - 1}>
                <Video src={edit.source.video} zooms={edit.zooms} anchorY={anchorY} split={split} fit={edit.source.fit} />
              </Freeze>
            </Sequence>
          ) : null}
        </>
      ) : null}
      {split ? (
        <>
          <div style={{position: 'absolute', left: 0, right: 0, top: 0, height: split * height, overflow: 'hidden'}}>
            <Backdrop kind={edit.source?.panel ?? 'paper'} />
          </div>
          <div style={{position: 'absolute', left: 0, right: 0, top: split * height - 2, height: 4, background: 'rgba(14,14,14,0.85)', boxShadow: '0 5px 16px rgba(0,0,0,0.35)'}} />
        </>
      ) : null}
      {scrim > 0 ? (
        <AbsoluteFill style={{background: `linear-gradient(180deg, rgba(0,0,0,${scrim}) 0%, rgba(0,0,0,${scrim * 0.6}) 22%, rgba(0,0,0,0) 46%)`}} />
      ) : null}
      {under.map((o, i) => (
        <OverlayLayer key={`u${i}`} o={o} theme={theme} />
      ))}
      {edit.face ? <FaceBubble face={edit.face} /> : null}
      {edit.captions ? <Captions cap={edit.captions} theme={theme} /> : null}
      {over.map((o, i) => (
        <OverlayLayer key={`o${i}`} o={o} theme={theme} />
      ))}
      {edit.background === 'space' ? <SpaceTop /> : null}
      {edit.progressBar ? (
        <div style={{position: 'absolute', left: 0, top: 0, height: 7, width: `${(frame / Math.max(1, durationInFrames - 1)) * 100}%`, background: theme.accent}} />
      ) : null}
      {edit.voice ? <Audio src={staticFile(edit.voice)} /> : null}
      {(edit.sfx ?? []).map((s, i) => (
        <Sequence key={`s${i}`} from={Math.max(0, Math.round(s.t * fps))} durationInFrames={Math.round(4 * fps)} layout="none">
          <Audio src={staticFile(`assets/sfx/${s.name}.wav`)} volume={s.gain ?? 0.5} />
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};
