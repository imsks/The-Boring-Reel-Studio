import {loadFont} from '@remotion/fonts';
import {staticFile} from 'remotion';

const FONTS: {family: string; file: string; weight?: string; style?: string; stretch?: string}[] = [
  {family: 'Montserrat', file: 'Montserrat.ttf', weight: '100 900'},
  {family: 'Montserrat', file: 'Montserrat-Italic.ttf', weight: '100 900', style: 'italic'},
  {family: 'Inter', file: 'Inter.ttf', weight: '100 900'},
  {family: 'Anton', file: 'Anton.ttf'},
  {family: 'Bebas Neue', file: 'BebasNeue.ttf'},
  {family: 'Archivo Black', file: 'ArchivoBlack.ttf'},
  {family: 'Barlow Condensed', file: 'BarlowCondensed-SemiBold.ttf', weight: '600'},
  {family: 'Barlow Condensed', file: 'BarlowCondensed-ExtraBold.ttf', weight: '800'},
  {family: 'Playfair Display', file: 'PlayfairDisplay.ttf', weight: '400 900'},
  {family: 'Playfair Display', file: 'PlayfairDisplay-Italic.ttf', weight: '400 900', style: 'italic'},
  {family: 'Old Standard TT', file: 'OldStandardTT-Regular.ttf', weight: '400'},
  {family: 'Old Standard TT', file: 'OldStandardTT-Bold.ttf', weight: '700'},
  {family: 'Old Standard TT', file: 'OldStandardTT-Italic.ttf', weight: '400', style: 'italic'},
  {family: 'UnifrakturMaguntia', file: 'UnifrakturMaguntia.ttf'},
  {family: 'Instrument Serif', file: 'InstrumentSerif.ttf'},
  {family: 'Instrument Serif', file: 'InstrumentSerif-Italic.ttf', style: 'italic'},
  {family: 'Caveat', file: 'Caveat.ttf', weight: '400 700'},
  {family: 'Permanent Marker', file: 'PermanentMarker.ttf'},
  {family: 'JetBrains Mono', file: 'JetBrainsMono.ttf', weight: '100 800'},
  {family: 'Noto Sans Devanagari', file: 'NotoSansDevanagari.ttf', weight: '100 900'},
  {family: 'Space Grotesk', file: 'SpaceGrotesk.ttf', weight: '300 700'},
  {family: 'Archivo', file: 'Archivo.ttf', weight: '100 900', stretch: '62% 125%'},
  // same variable file pinned to its widest cut: the cinematic look's extended documentary titles
  {family: 'Archivo Expanded', file: 'Archivo.ttf', weight: '100 900', stretch: '125%'},
];

let started = false;

// @remotion/fonts delays rendering until each face is ready
export const loadAllFonts = () => {
  if (started) return;
  started = true;
  for (const f of FONTS) {
    loadFont({
      family: f.family,
      url: staticFile(`assets/fonts/${f.file}`),
      weight: f.weight ?? '400',
      style: f.style ?? 'normal',
      ...(f.stretch ? {stretch: f.stretch} : {}),
    }).catch(
      (e) => console.error(`font ${f.file} failed`, e),
    );
  }
};
