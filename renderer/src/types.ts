// edit.json schema. Times are seconds on the output timeline. Paths are relative to the video-editing root
// (served through renderer/public symlinks: assets/ and work/).

export type Word = {w: string; s: number; e: number; hl?: boolean};
export type CaptionChunk = {s: number; e: number; words: Word[]};

export type CaptionsData = {
  style?: 'bold-caps' | 'minimal' | 'boxed';
  y?: number; // vertical centre of the caption block, 0..1 of frame height
  size?: number; // font px (default by style)
  active?: 'bump' | 'karaoke' | 'none'; // how the spoken word is emphasised
  font?: string; // theme role (display | body | serif | hand) or a loaded family name; default by style
  upper?: boolean; // force / disable ALL CAPS (default by style)
  weight?: number;
  color?: string; // text colour (keywords keep the theme accent)
  bg?: string; // boxed style: pill background
  chunks: CaptionChunk[];
};

export type Zoom = {s: number; e: number; scale: number; mode?: 'cut' | 'smooth' | 'push'};

export type Sfx = {t: number; name: string; gain?: number};

export type Enter = 'pop' | 'slide-up' | 'slide-down' | 'slide-left' | 'slide-right' | 'drop' | 'fade' | 'none';
export type Exit = 'fade' | 'pop' | 'slide-up' | 'slide-down' | 'none';

export type OverlayBase = {
  type: string;
  s: number;
  e: number;
  x?: number; // centre, 0..1 of frame width
  y?: number; // centre, 0..1 of frame height
  scale?: number;
  rotate?: number;
  enter?: Enter;
  exit?: Exit;
  z?: number; // >= 100 renders above captions
  sfx?: string | null; // resolved into the sfx list by tools/build_edit.py
  [k: string]: unknown;
};

export type Edit = {
  meta?: {title?: string; handle?: string; notes?: string};
  fps: number;
  width: number;
  height: number;
  duration: number;
  theme?: 'tech' | 'aipm' | 'minimal' | 'explainer';
  // split (0..1): camera only below this line, `panel` (paper | dark | CSS) above it - split-screen explainer layout
  // fit 'panel': split-screen camera video is fitted to the bottom panel (square face crops) instead of a full frame
  source?: {video: string; anchorY?: number; split?: number; panel?: string; fit?: 'panel'};
  background?: 'dark' | 'grid' | 'none';
  // circular talking-head bubble (e.g. lip-synced clone), synced to t = 0; centre x/y (0..1), size px
  face?: {video: string; x?: number; y?: number; size?: number; ring?: string; hide?: {s: number; e: number}[]};
  voice?: string; // voice/voiceover wav used for studio preview (final mix is done by tools/mix_audio.py)
  zooms?: Zoom[];
  captions?: CaptionsData;
  overlays?: OverlayBase[];
  sfx?: Sfx[];
  progressBar?: boolean;
  scrim?: {s: number; e: number; strength?: number}[]; // top gradient for legibility over bright walls
};
