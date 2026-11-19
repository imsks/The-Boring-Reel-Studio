import type {Theme} from '../theme';
import type {OverlayBase} from '../types';

export type OverlayProps = {
  o: OverlayBase;
  t: number; // seconds since the overlay started
  T: number; // absolute seconds on the edit timeline (use for `at` cues)
  dur: number;
  theme: Theme;
};
