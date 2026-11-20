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
  paper: '#F3EEE2',
  display: 'Montserrat',
  body: 'Inter',
  mono: 'JetBrains Mono',
  hand: 'Caveat',
  serif: 'Playfair Display',
  shadow: '0 22px 60px rgba(0,0,0,0.38), 0 6px 16px rgba(0,0,0,0.28)',
};

export const THEMES: Record<string, Theme> = {
  tech: base,
  aipm: base,
  minimal: {...base, accent: '#FFFFFF', accentInk: '#0E0E0E'},
  explainer: {...base, accent: '#22A2A5', accentInk: '#031314'},
};

export const themeOf = (name?: string): Theme => THEMES[name ?? 'tech'] ?? base;
