import React from 'react';
import {AbsoluteFill, Img} from 'remotion';
import {loadAllFonts} from './fonts';

loadAllFonts();

// YouTube thumbnail (1280x720): a photo (or a background-free cutout on the brand background) + <= 4 big words
// (*word* = accent) + an optional stamp, in one of a few layouts.
export type ThumbLayout = 'face-left' | 'face-right' | 'text-top' | 'stamp' | 'split';

export type ThumbnailProps = {
  image: string; // data: URI or URL of the photo / frame / cutout
  text: string;
  stamp?: string; // a number or a score, e.g. "C", "4/10", "$500", "≈550→20"
  layout?: ThumbLayout;
  cutout?: boolean; // the image is a transparent cutout: put it on the brand background with an outline + glow
  side?: 'left' | 'right'; // legacy: where the text sits when no layout is given
  accent?: string;
  ink?: string;
};

export const thumbnailDefaults: ThumbnailProps = {image: '', text: 'Graded *every* answer', stamp: 'C', layout: 'face-left'};

const W = 1280;
const H = 720;

type Box = {left: number; top: number; width: number; height: number};

// "*word*" or "*two words*" = accent
export const tokens = (text: string): {w: string; hot: boolean}[] => {
  const out: {w: string; hot: boolean}[] = [];
  text.split(/(\*[^*]+\*)/).forEach((seg) => {
    const hot = /^\*[^*]+\*$/.test(seg);
    for (const w of seg.replace(/\*/g, '').split(/\s+/).filter(Boolean)) out.push({w, hot});
  });
  return out;
};

const Words: React.FC<{text: string; accent: string; color: string; hot?: React.CSSProperties}> = ({text, accent, color, hot}) => (
  <>
    {tokens(text).map(({w, hot: on}, i) => (
      <span key={i} style={{color: on ? accent : color, display: 'inline-block', marginRight: '0.2em', ...(on ? hot : {})}}>{w}</span>
    ))}
  </>
);

// the biggest size at which the words, greedily wrapped, fit the box (Montserrat 900 caps: ~0.78 em per character)
const fontFor = (text: string, width: number, height: number, max: number) => {
  const words = text.replace(/\*/g, '').split(/\s+/).filter(Boolean);
  for (let size = max; size > 24; size -= 4) {
    const em = size * 0.78;
    const rows: string[][] = [[]];
    let line = 0;
    let fits = true;
    for (const w of words) {
      const ww = w.length * em;
      if (ww > width) { fits = false; break; }
      if (line && line + em * 0.5 + ww > width) { rows.push([w]); line = ww; } else { rows[rows.length - 1].push(w); line += (line ? em * 0.5 : 0) + ww; }
    }
    // a lone "I" / "A" / "IS" on its own line looks broken: go smaller instead
    const lonely = rows.length > 1 && rows.some((r) => r.length === 1 && r[0].length <= 2);
    if (fits && !lonely && rows.length * size * 0.98 <= height) return size;
  }
  return 24;
};

const Face: React.FC<{image: string; box: Box; cutout: boolean; accent: string; ink: string; fade?: 'left' | 'right' | 'none'}> = ({
  image, box, cutout, accent, ink, fade = 'none',
}) => {
  if (!image) return null;
  if (cutout) {
    const o = '#FFFFFF';
    return (
      <Img
        src={image}
        style={{
          position: 'absolute', ...box, objectFit: 'contain', objectPosition: 'center bottom',
          filter: `drop-shadow(4px 0 0 ${o}) drop-shadow(-4px 0 0 ${o}) drop-shadow(0 4px 0 ${o}) drop-shadow(0 -4px 0 ${o}) drop-shadow(0 0 48px ${accent}99)`,
        }}
      />
    );
  }
  const dir = fade === 'left' ? 90 : 270;
  return (
    <div style={{position: 'absolute', ...box, overflow: 'hidden'}}>
      <Img src={image} style={{width: '100%', height: '100%', objectFit: 'cover', objectPosition: 'center 30%'}} />
      {fade !== 'none' ? (
        <AbsoluteFill style={{background: `linear-gradient(${dir}deg, ${ink} 0%, ${ink}00 38%)`}} />
      ) : null}
    </div>
  );
};

const Stamp: React.FC<{stamp: string; accent: string; ink: string; style: React.CSSProperties; size?: number}> = ({stamp, accent, ink, style, size}) => (
  <div
    style={{
      position: 'absolute', height: size ?? 150, minWidth: size ?? 150, padding: '0 28px', borderRadius: 28, background: accent, color: ink,
      fontFamily: 'Montserrat', fontWeight: 900, fontSize: (size ?? 150) * (stamp.length <= 2 ? 0.7 : stamp.length <= 4 ? 0.5 : 0.36),
      display: 'flex', alignItems: 'center', justifyContent: 'center', transform: 'rotate(-6deg)',
      boxShadow: '0 12px 40px rgba(0,0,0,0.45)', textTransform: 'uppercase', whiteSpace: 'nowrap', ...style,
    }}
  >
    {stamp}
  </div>
);

const Title: React.FC<{text: string; box: Box; accent: string; color?: string; max: number; align?: 'left' | 'right'; hot?: React.CSSProperties; valign?: 'center' | 'start'}> = ({
  text, box, accent, color = '#FFFFFF', max, align = 'left', hot, valign = 'center',
}) => (
  <div style={{position: 'absolute', ...box, display: 'flex', alignItems: valign === 'center' ? 'center' : 'flex-start', justifyContent: align === 'left' ? 'flex-start' : 'flex-end', textAlign: align}}>
    <div style={{fontFamily: 'Montserrat', fontWeight: 900, fontSize: fontFor(text, box.width, box.height, max), lineHeight: 0.95, letterSpacing: -2, textTransform: 'uppercase', textShadow: color === '#FFFFFF' ? '0 6px 24px rgba(0,0,0,0.55)' : 'none'}}>
      <Words text={text} accent={accent} color={color} hot={hot} />
    </div>
  </div>
);

export const Thumbnail: React.FC<ThumbnailProps> = ({image, text, stamp, layout, cutout = false, side = 'left', accent = '#C8F73E', ink = '#0E0E0E'}) => {
  const lay: ThumbLayout = layout ?? (side === 'left' ? 'face-right' : 'face-left');
  const glow = (x: number, y: number) => (cutout ? <AbsoluteFill style={{background: `radial-gradient(48% 70% at ${x}% ${y}%, ${accent}38 0%, ${accent}00 70%)`}} /> : null);
  const bar = <div style={{position: 'absolute', left: 0, right: 0, bottom: 0, height: 14, background: accent}} />;
  let body: React.ReactNode;
  if (lay === 'face-left' || lay === 'face-right') {
    const left = lay === 'face-left';
    const face: Box = {left: left ? 0 : W - 660, top: cutout ? 40 : 0, width: 660, height: cutout ? H - 40 : H};
    body = (
      <>
        {glow(left ? 26 : 74, 55)}
        <Face image={image} box={face} cutout={cutout} accent={accent} ink={ink} fade={left ? 'right' : 'left'} />
        {!cutout ? <AbsoluteFill style={{background: `linear-gradient(${left ? 270 : 90}deg, ${ink} 0%, ${ink} 44%, ${ink}00 60%)`}} /> : null}
        <Title text={text} box={{left: left ? 640 : 56, top: 40, width: 584, height: H - 100}} accent={accent} max={150} align={left ? 'left' : 'left'} />
        {stamp ? <Stamp stamp={stamp} accent={accent} ink={ink} style={{top: 36, [left ? 'left' : 'right']: 36}} size={130} /> : null}
      </>
    );
  } else if (lay === 'text-top') {
    body = (
      <>
        {glow(78, 80)}
        <Face image={image} box={{left: W - 600, top: cutout ? 190 : 0, width: 600, height: cutout ? H - 190 : H}} cutout={cutout} accent={accent} ink={ink} fade="left" />
        {!cutout ? <AbsoluteFill style={{background: `linear-gradient(90deg, ${ink} 0%, ${ink} 40%, ${ink}00 62%)`}} /> : null}
        <Title text={text} box={{left: 56, top: 44, width: 780, height: stamp ? 420 : 600}} accent={accent} max={190} valign="start" />
        {stamp ? <Stamp stamp={stamp} accent={accent} ink={ink} style={{left: 56, bottom: 56}} size={140} /> : null}
      </>
    );
  } else if (lay === 'stamp') {
    const big = stamp || '';
    body = (
      <>
        {glow(76, 60)}
        <Face image={image} box={{left: W - 640, top: cutout ? 30 : 0, width: 640, height: cutout ? H - 30 : H}} cutout={cutout} accent={accent} ink={ink} fade="left" />
        {!cutout ? <AbsoluteFill style={{background: `linear-gradient(90deg, ${ink} 0%, ${ink} 46%, ${ink}00 64%)`}} /> : null}
        {big ? (
          <div style={{position: 'absolute', left: 48, top: 60, width: 660, fontFamily: 'Montserrat', fontWeight: 900, color: accent, whiteSpace: 'nowrap',
            fontSize: Math.min(260, 660 / (Math.max(2, big.length) * 0.72)), lineHeight: 1, letterSpacing: -4, textShadow: '0 8px 40px rgba(0,0,0,0.5)'}}>
            {big}
          </div>
        ) : null}
        <Title text={text} box={{left: 56, top: big ? 350 : 40, width: 640, height: big ? 300 : H - 100}} accent={accent} max={big ? 96 : 150} valign={big ? 'start' : 'center'} />
      </>
    );
  } else {
    // split contrast: an accent half with ink words, the ink half with the face overlapping the seam
    body = (
      <>
        <div style={{position: 'absolute', left: 0, top: 0, width: 560, height: H, background: accent}} />
        {glow(70, 55)}
        <Face image={image} box={cutout ? {left: 420, top: 30, width: 760, height: H - 30} : {left: 560, top: 0, width: W - 560, height: H}} cutout={cutout} accent={ink} ink={ink} />
        <Title text={text} box={{left: 44, top: 40, width: 480, height: H - 100}} accent={ink} color={ink} max={130}
          hot={{background: ink, color: accent, padding: '0 0.12em', borderRadius: 8}} />
        {stamp ? <Stamp stamp={stamp} accent={'#FFFFFF'} ink={ink} style={{top: 36, right: 36}} size={130} /> : null}
      </>
    );
  }
  return (
    <AbsoluteFill style={{background: ink, overflow: 'hidden'}}>
      {body}
      {lay !== 'split' ? bar : null}
    </AbsoluteFill>
  );
};
