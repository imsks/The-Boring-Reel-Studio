import React from 'react';
import {AbsoluteFill, Audio, Freeze, OffthreadVideo, Sequence, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {clamp, easeInOut, prog} from './anim';
import {Captions} from './Captions';
import {loadAllFonts} from './fonts';
import {OverlayLayer} from './overlays';
import {Backdrop} from './primitives';
import {themeOf} from './theme';
import type {Edit, Zoom} from './types';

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
  const theme = themeOf(edit.theme);
  const overlays = edit.overlays ?? [];
  const under = overlays.filter((o) => (o.z ?? 0) < 100);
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
      {edit.background && edit.background !== 'none' ? <Background kind={edit.background} ink={theme.ink} /> : null}
      {edit.source ? (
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
