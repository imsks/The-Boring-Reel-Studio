export type Theme = {
  accent: string;
  accentInk: string;
  ink: string;
  card: string;
  cardSolid: string;
  line: string;
  text: string;
  muted: string;
  danger: string;
  ok: string;
  alt: string; // secondary accent: dates, mono kickers, "other" data
  paper: string;
  display: string;
  body: string;
  mono: string;
  hand: string;
  serif: string;
  shadow: string;
};

const base: Theme = {
  accent: '#C8F73E',
  accentInk: '#0E0E0E',
  ink: '#0E0E0E',
  card: 'rgba(16,16,16,0.94)',
  cardSolid: '#141414',
  line: 'rgba(255,255,255,0.12)',
  text: '#FFFFFF',
  muted: 'rgba(255,255,255,0.62)',
  danger: '#FF4D4F',
  ok: '#2BD576',
  alt: '#A68AFA',
  paper: '#F3EEE2',
  display: 'Montserrat',
  body: 'Inter',
  mono: 'JetBrains Mono',
  hand: 'Caveat',
  serif: 'Playfair Display',
  shadow: '0 22px 60px rgba(0,0,0,0.38), 0 6px 16px rgba(0,0,0,0.28)',
};

export const THEMES: Record<string, Theme> = {
  // neutral look for a new studio: white text, warm yellow highlight; studio.json "brand" restyles it
  default: {...base, accent: '#FFD84D', accentInk: '#141414'},
  tech: base,
  aipm: base,
  minimal: {...base, accent: '#FFFFFF', accentInk: '#0E0E0E'},
  explainer: {...base, accent: '#22A2A5', accentInk: '#031314'},
  // light cards on paper: every card component renders as a white print with ink text and a crimson accent
  paper: {
    ...base,
    accent: '#D7263D',
    accentInk: '#FFFFFF',
    card: '#FFFFFF',
    cardSolid: '#FFFFFF',
    line: 'rgba(20,20,20,0.10)',
    text: '#141414',
    muted: 'rgba(20,20,20,0.55)',
    shadow: '0 18px 44px rgba(60,48,36,0.20), 0 4px 12px rgba(60,48,36,0.14)',
  },
  // cinematic 3D documentary: near-black space, gold numbers, red failures, violet mono dates, extended titles
  cinema: {
    ...base,
    accent: '#F4C45F',
    accentInk: '#140E02',
    ink: '#020306',
    card: 'rgba(10,13,20,0.82)',
    cardSolid: '#0A0D14',
    line: 'rgba(255,255,255,0.14)',
    text: '#F3F4F6',
    muted: 'rgba(214,222,235,0.58)',
    danger: '#FF3B30',
    ok: '#3DDC97',
    alt: '#9D8CFF',
    display: 'Archivo Expanded',
    shadow: '0 30px 80px rgba(0,0,0,0.6), 0 8px 20px rgba(0,0,0,0.4)',
  },
};

// a theme by name, then the creator's brand tokens (edit.json "brand", from studio.json) on top
export const themeOf = (name?: string, brand?: Partial<Theme>): Theme => ({...(THEMES[name ?? 'default'] ?? base), ...brand});
