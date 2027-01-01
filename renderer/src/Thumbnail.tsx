import React from 'react';
import {AbsoluteFill, Img} from 'remotion';
import {loadAllFonts} from './fonts';

loadAllFonts();

// YouTube thumbnail (1280x720): a face frame from the video + <= 4 big words (*word* = accent) + an optional stamp.
export type ThumbnailProps = {
  image: string; // data: URI or URL of the face frame
  text: string;
  stamp?: string; // grade or number, e.g. "C" or "7/10"
  side?: 'left' | 'right'; // where the text sits (the face should be on the other side)
  accent?: string;
  ink?: string;
};

export const thumbnailDefaults: ThumbnailProps = {image: '', text: 'Graded *every* answer', stamp: 'C', side: 'left'};

const words = (text: string, accent: string) =>
  text.split(/\s+/).filter(Boolean).map((w, i) => {
    const hot = /^\*.*\*$/.test(w);
    return (
      <span key={i} style={{color: hot ? accent : '#FFFFFF', display: 'inline-block', marginRight: '0.22em'}}>
        {hot ? w.slice(1, -1) : w}
      </span>
    );
  });

export const Thumbnail: React.FC<ThumbnailProps> = ({image, text, stamp, side = 'left', accent = '#C8F73E', ink = '#0E0E0E'}) => {
  const left = side === 'left';
  const n = text.split(/\s+/).filter(Boolean).length;
  const size = n <= 2 ? 150 : n === 3 ? 128 : 112;
  return (
    <AbsoluteFill style={{background: ink, overflow: 'hidden'}}>
      {image ? (
        <Img
          src={image}
          style={{position: 'absolute', top: 0, height: '100%', width: '72%', objectFit: 'cover', objectPosition: 'center 30%', [left ? 'right' : 'left']: 0}}
        />
      ) : null}
      <AbsoluteFill
        style={{
          background: `linear-gradient(${left ? 90 : 270}deg, ${ink} 0%, ${ink} 38%, ${ink}D9 52%, ${ink}00 72%)`,
        }}
      />
      <div
        style={{
          position: 'absolute',
          top: 0,
          bottom: 0,
          [left ? 'left' : 'right']: 56,
          width: '52%',
          display: 'flex',
          alignItems: 'center',
          justifyContent: left ? 'flex-start' : 'flex-end',
          textAlign: left ? 'left' : 'right',
        }}
      >
        <div
          style={{
            fontFamily: 'Montserrat',
            fontWeight: 900,
            fontSize: size,
            lineHeight: 0.95,
            letterSpacing: -2,
            textTransform: 'uppercase',
            textShadow: '0 6px 24px rgba(0,0,0,0.55)',
          }}
        >
          {words(text, accent)}
        </div>
      </div>
      {stamp ? (
        <div
          style={{
            position: 'absolute',
            top: 40,
            [left ? 'right' : 'left']: 40,
            minWidth: 150,
            height: 150,
            padding: '0 28px',
            borderRadius: 28,
            background: accent,
            color: ink,
            fontFamily: 'Montserrat',
            fontWeight: 900,
            fontSize: stamp.length <= 2 ? 104 : 64,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            transform: 'rotate(-6deg)',
            boxShadow: '0 12px 40px rgba(0,0,0,0.45)',
            textTransform: 'uppercase',
          }}
        >
          {stamp}
        </div>
      ) : null}
      <div style={{position: 'absolute', left: 0, right: 0, bottom: 0, height: 14, background: accent}} />
    </AbsoluteFill>
  );
};
