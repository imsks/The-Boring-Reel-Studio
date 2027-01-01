import type {Theme} from './theme';
// edit.json schema. Times are seconds on the output timeline. Paths are relative to the studio root
// (served through renderer/public symlinks: assets/ and work/).

export type Word = {w: string; s: number; e: number; hl?: boolean};
export type CaptionChunk = {s: number; e: number; words: Word[]; speaker?: string};

export type CaptionsData = {
  style?: 'bold-caps' | 'minimal' | 'boxed' | 'cine';
  y?: number; // vertical centre of the caption block, 0..1 of frame height
  size?: number; // font px (default by style)
  active?: 'bump' | 'karaoke' | 'none'; // how the spoken word is emphasised
  font?: string; // theme role (display | body | serif | hand) or a loaded family name; default by style
  upper?: boolean; // force / disable ALL CAPS (default by style)
  weight?: number;
  italic?: boolean;
  x?: number; // horizontal centre of the caption block, 0..1 (default 0.5)
  w?: number; // caption block width px (default: frame width - 180)
  align?: 'center' | 'left';
  speakers?: Record<string, {label?: string; color?: string}>; // "[I] text" chunks in captions.txt -> label + colour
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
  sfx?: string | null; // resolved into the sfx list by the plan compiler (reelstudio/plan.py)
  [k: string]: unknown;
};

// One camera-card layout: centre x/y (0..1), outer size w/h (px), tilt (deg), zoom (>= 1 crops tighter on the face).
// From `t` the card eases into this layout over `ease` s; unset fields keep the previous key's values.
export type FrameKey = {t?: number; x?: number; y?: number; w?: number; h?: number; rot?: number; zoom?: number; ease?: number};
// Framed camera: the video sits in a photo-print card on a full-frame `panel` backdrop (scene overlays swap that
// backdrop behind the card). border/color = print margin, eye = eye-line height inside the card, tape = corner strips.
export type CameraFrame = {keys: FrameKey[]; border?: number; radius?: number; color?: string; eye?: number; tape?: boolean};

export type Edit = {
  meta?: {title?: string; handle?: string; notes?: string};
  fps: number;
  width: number;
  height: number;
  duration: number;
  theme?: 'default' | 'tech' | 'aipm' | 'minimal' | 'explainer' | 'paper' | 'cinema';
  brand?: Partial<Theme>; // the creator's theme tokens from studio.json (accent, fonts ...), applied over `theme`
  // split (0..1): camera only below this line, `panel` (paper | dark | CSS) above it - split-screen explainer layout
  // fit 'panel': split-screen camera video is fitted to the bottom panel (square face crops) instead of a full frame
  // frame: the camera in a card on a full-frame `panel` (default linen) instead of filling the frame
  // size: the camera video's own [w, h] when it differs from the composition (vertical camera in a 16:9 long-form)
  source?: {video: string; anchorY?: number; split?: number; panel?: string; fit?: 'panel'; frame?: CameraFrame; size?: [number, number]};
  background?: 'dark' | 'grid' | 'space' | 'none'; // space: starfield + nebula, with film grain + vignette over the frame
  // circular talking-head bubble (e.g. lip-synced clone), synced to t = 0; centre x/y (0..1), size px
  face?: {video: string; x?: number; y?: number; size?: number; ring?: string; hide?: {s: number; e: number}[]};
  voice?: string; // voice/voiceover wav used for studio preview (the final mix is done by reel render)
  zooms?: Zoom[];
  captions?: CaptionsData;
  overlays?: OverlayBase[];
  sfx?: Sfx[];
  progressBar?: boolean;
  scrim?: {s: number; e: number; strength?: number}[]; // top gradient for legibility over bright walls
};
