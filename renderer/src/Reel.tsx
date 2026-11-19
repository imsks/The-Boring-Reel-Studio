import React from 'react';
import {AbsoluteFill, Audio, Freeze, OffthreadVideo, Sequence, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {clamp, easeInOut, prog} from './anim';
import {Captions} from './Captions';
import {loadAllFonts} from './fonts';
import {OverlayLayer} from './overlays';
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

const Video: React.FC<{src: string; zooms?: Zoom[]; anchorY: number}> = ({src, zooms, anchorY}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const s = zoomAt(frame / fps, zooms);
  return (
    <AbsoluteFill style={{transform: `scale(${s})`, transformOrigin: `50% ${anchorY * 100}%`}}>
      <OffthreadVideo src={staticFile(src)} muted style={{width: '100%', height: '100%', objectFit: 'cover'}} />
    </AbsoluteFill>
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
  const {fps, durationInFrames} = useVideoConfig();
  const t = frame / fps;
  const theme = themeOf(edit.theme);
  const overlays = edit.overlays ?? [];
  const under = overlays.filter((o) => (o.z ?? 0) < 100);
  const over = overlays.filter((o) => (o.z ?? 0) >= 100);
  const srcFrames = edit.sourceDuration ? Math.floor(edit.sourceDuration * fps) - 1 : durationInFrames;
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
            <Video src={edit.source.video} zooms={edit.zooms} anchorY={edit.source.anchorY ?? 0.45} />
          </Sequence>
          {srcFrames < durationInFrames ? (
            <Sequence from={srcFrames} layout="none">
              <Freeze frame={srcFrames - 1}>
                <Video src={edit.source.video} zooms={edit.zooms} anchorY={edit.source.anchorY ?? 0.45} />
              </Freeze>
            </Sequence>
          ) : null}
        </>
      ) : null}
      {scrim > 0 ? (
        <AbsoluteFill style={{background: `linear-gradient(180deg, rgba(0,0,0,${scrim}) 0%, rgba(0,0,0,${scrim * 0.6}) 22%, rgba(0,0,0,0) 46%)`}} />
      ) : null}
      {under.map((o, i) => (
        <OverlayLayer key={`u${i}`} o={o} theme={theme} />
      ))}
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
