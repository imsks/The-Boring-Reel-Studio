// Your own overlay components. Add a file next to this one (see ../text.tsx for examples: props arrive as `o`,
// local time `t`, absolute time `T`), register it below, and describe it in ./catalog.json (position, entrance,
// sound, docs). Then use it in plan.json as {"type": "<name>", "s": ..., "e": ...}.
import type React from 'react';
import type {OverlayProps} from '../types';
import {replayOverlays} from './replay';

export const customOverlays: Record<string, React.FC<OverlayProps>> = {...replayOverlays};
