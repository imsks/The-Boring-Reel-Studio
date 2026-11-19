import {spring} from 'remotion';

export const clamp = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const lerp = (a: number, b: number, k: number) => a + (b - a) * k;
export const prog = (t: number, start: number, dur: number) => clamp((t - start) / Math.max(dur, 1e-6));
export const easeOut = (k: number) => 1 - Math.pow(1 - clamp(k), 3);
export const easeIn = (k: number) => Math.pow(clamp(k), 3);
export const easeInOut = (k: number) => {
  const x = clamp(k);
  return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
};
export const backOut = (k: number) => {
  const c1 = 1.70158;
  const c3 = c1 + 1;
  const x = clamp(k);
  return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2);
};

// spring that starts `delay` seconds into the local timeline
export const pop = (frame: number, fps: number, delay = 0, stiff = 170, damping = 14) =>
  spring({frame: frame - Math.round(delay * fps), fps, config: {damping, stiffness: stiff, mass: 0.7}});

// deterministic pseudo-random in [0,1)
export const rand = (seed: number) => {
  const x = Math.sin(seed * 12.9898 + 78.233) * 43758.5453;
  return x - Math.floor(x);
};

// count-up for numbers like "30", "1,00,000", "99%", "4.9k": animates the numeric part, keeps formatting
export const countUp = (label: string, k: number) => {
  const m = label.match(/^([^\d]*)([\d,.]+)(.*)$/);
  if (!m) return label;
  const [, pre, num, post] = m;
  const clean = num.replace(/,/g, '');
  const target = parseFloat(clean);
  if (!isFinite(target)) return label;
  const decimals = clean.includes('.') ? clean.split('.')[1].length : 0;
  const v = target * easeOut(k);
  let s = v.toFixed(decimals);
  if (num.includes(',')) {
    const [int, dec] = s.split('.');
    const indian = num.match(/,\d\d,/) !== null; // 1,00,000 style
    const grouped = indian
      ? int.replace(/(\d)(?=(\d\d)+\d$)/g, '$1,')
      : int.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    s = dec ? `${grouped}.${dec}` : grouped;
  }
  return `${pre}${s}${post}`;
};

// Approximate rendered width (in em) of heavy uppercase display text (Montserrat 800-900).
// Deterministic (no DOM), slightly conservative; used to auto-shrink text so it never overflows.
const NARROW = new Set("I1.,:;!|'’`-()[]");
const MID = new Set('JLTFESZYPBKR0123456789?/&+=%');
const WIDE = new Set('MW@');
export const emWidth = (text: string) => {
  let w = 0;
  for (const ch of text.replace(/\*/g, '').toUpperCase()) {
    if (ch === ' ') w += 0.3;
    else if (NARROW.has(ch)) w += 0.34;
    else if (WIDE.has(ch)) w += 1.0;
    else if (MID.has(ch)) w += 0.68;
    else w += 0.78;
  }
  return w;
};
export const fitSize = (text: string, size: number, maxWidth: number) => Math.min(size, maxWidth / Math.max(0.5, emWidth(text)));
