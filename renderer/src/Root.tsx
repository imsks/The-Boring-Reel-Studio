import React from 'react';
import {Composition} from 'remotion';
import demo from './demo-edit.json';
import {Reel} from './Reel';
import {Thumbnail, thumbnailDefaults} from './Thumbnail';
import type {Edit} from './types';

type Props = Edit & {sourceDuration?: number};

export const RemotionRoot: React.FC = () => (
  <>
    <Composition
      id="Reel"
      component={Reel as unknown as React.FC<Record<string, unknown>>}
      width={1080}
      height={1920}
      fps={30}
      durationInFrames={300}
      defaultProps={demo as unknown as Record<string, unknown>}
      calculateMetadata={({props}) => {
        const p = props as unknown as Props;
        const fps = p.fps ?? 30;
        return {
          fps,
          width: p.width ?? 1080,
          height: p.height ?? 1920,
          durationInFrames: Math.max(1, Math.round(p.duration * fps)),
        };
      }}
    />
    <Composition
      id="Thumbnail"
      component={Thumbnail as unknown as React.FC<Record<string, unknown>>}
      width={1280}
      height={720}
      fps={30}
      durationInFrames={1}
      defaultProps={thumbnailDefaults as unknown as Record<string, unknown>}
    />
  </>
);
