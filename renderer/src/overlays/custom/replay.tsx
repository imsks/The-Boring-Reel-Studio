// Long-form "Interview Replay" components (16:9, camera column on the left, analysis panel on the right).
// hud (chapter + running grades) · qcard (the interviewer's question) · notes (live ✓/⚠/💡 margin notes) ·
// grade (letter stamp) · pause (pause-and-answer countdown) · breakdown (what I said / what he tested / stronger
// answer / lesson) · chapter (chapter title card) · dim (darkens everything under it, full frame).
import React from 'react';
import {useVideoConfig} from 'remotion';
import {backOut, clamp, easeOut, lerp, prog} from '../../anim';
import {Rich} from '../../primitives';
import type {Theme} from '../../theme';
import type {OverlayProps} from '../types';

const S = (v: unknown, d = '') => (typeof v === 'string' ? v : d);
const N = (v: unknown, d: number) => (typeof v === 'number' ? v : d);
type Obj = Record<string, unknown>;
const A = (v: unknown) => (Array.isArray(v) ? (v as Obj[]) : []);

export const GRADE_COLORS: Record<string, string> = {A: '#2BD576', B: '#C8F73E', C: '#FFB547', D: '#FF7A45', F: '#FF4D4F'};
const gradeColor = (g: string) => GRADE_COLORS[g.trim().charAt(0).toUpperCase()] ?? '#FFFFFF';

const Kick: React.FC<{theme: Theme; text: string; color?: string; size?: number}> = ({theme, text, color, size = 22}) => (
  <div style={{display: 'flex', alignItems: 'center', gap: 12, fontFamily: theme.mono, fontWeight: 700, fontSize: size,
    letterSpacing: size * 0.16, textTransform: 'uppercase', color: color ?? theme.accent}}>
    <div style={{width: size * 0.42, height: size * 0.42, borderRadius: 99, background: color ?? theme.accent}} />
    {text}
  </div>
);

const panel = (theme: Theme, w: number, extra?: React.CSSProperties): React.CSSProperties => ({
  width: w,
  boxSizing: 'border-box',
  background: 'rgba(20,21,24,0.92)',
  border: `1.5px solid ${theme.line}`,
  borderRadius: 26,
  boxShadow: theme.shadow,
  ...extra,
});

// chapter kicker on the left, grade slots on the right; grades[{label, g, at}] fill in at `at`
export const Hud: React.FC<OverlayProps> = ({o, T, theme}) => {
  const w = N(o.w, 1140);
  const slots = N(o.slots, A(o.grades).length);
  const grades = A(o.grades);
  return (
    <div style={{width: w, display: 'flex', alignItems: 'center', justifyContent: 'space-between'}}>
      <div style={{display: 'flex', flexDirection: 'column', gap: 8}}>
        <Kick theme={theme} text={S(o.chapter)} size={20} />
        <div style={{fontFamily: theme.body, fontWeight: 800, fontSize: 30, color: theme.text}}>{S(o.title)}</div>
      </div>
      <div style={{display: 'flex', gap: 10}}>
        {Array.from({length: slots}).map((_, i) => {
          const g = grades[i];
          const k = g ? backOut(prog(T, N(g.at, 0), 0.45)) : 0;
          const shown = g && T >= N(g.at, 0);
          const c = shown ? gradeColor(S(g.g)) : 'rgba(255,255,255,0.18)';
          return (
            <div key={i} style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 6}}>
              <div style={{width: 58, height: 58, borderRadius: 14, border: `2px ${shown ? 'solid' : 'dashed'} ${c}`,
                background: shown ? `${c}22` : 'transparent', display: 'flex', alignItems: 'center', justifyContent: 'center',
                fontFamily: theme.display, fontWeight: 900, fontSize: 26, color: c, transform: `scale(${shown ? lerp(0.4, 1, k) : 1})`}}>
                {shown ? S(g.g) : ''}
              </div>
              <div style={{fontFamily: theme.mono, fontSize: 12, letterSpacing: 1.5, color: theme.muted, textTransform: 'uppercase'}}>
                {g ? S(g.label) : `Q${i + 1}`}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

// the interviewer's question, always visible while Sachin answers; *phrase* gets a marker sweep at `markAt`
export const QCard: React.FC<OverlayProps> = ({o, T, theme}) => {
  const w = N(o.w, 1140);
  const size = N(o.size, 42);
  const mk = easeOut(prog(T, N(o.markAt, 1e9), 0.5));
  const marker = S(o.markColor, 'rgba(200,247,62,0.38)');
  return (
    <div style={panel(theme, w, {padding: '30px 40px 34px', borderLeft: `6px solid ${S(o.color, '#8FB4FF')}`})}>
      <Kick theme={theme} text={S(o.label, 'Interviewer asks')} color={S(o.color, '#8FB4FF')} size={20} />
      <div style={{marginTop: 16, fontFamily: theme.body, fontWeight: 700, fontSize: size, lineHeight: 1.28, color: theme.text}}>
        <Rich text={S(o.text)} accent={theme.accent} accentStyle={{color: 'inherit', backgroundImage: `linear-gradient(${marker}, ${marker})`,
          backgroundRepeat: 'no-repeat', backgroundSize: `${mk * 100}% 100%`, padding: '0 4px', borderRadius: 6}} />
      </div>
      {o.tag && T >= N(o.markAt, 1e9) ? (
        <div style={{marginTop: 18, display: 'inline-flex', padding: '8px 16px', borderRadius: 10, background: theme.accent,
          color: theme.accentInk, fontFamily: theme.mono, fontWeight: 800, fontSize: 20, letterSpacing: 2,
          opacity: clamp(prog(T, N(o.markAt, 0) + 0.3, 0.3))}}>
          {S(o.tag)}
        </div>
      ) : null}
    </div>
  );
};

const NOTE_KIND: Record<string, {icon: string; color: string}> = {
  good: {icon: '✓', color: '#2BD576'},
  bad: {icon: '!', color: '#FFB547'},
  idea: {icon: '★', color: '#C8F73E'},
  info: {icon: 'i', color: '#8FB4FF'},
};

// live margin notes, each popping on its word: items[{text, kind: good|bad|idea|info, at}]
export const Notes: React.FC<OverlayProps> = ({o, T, theme}) => {
  const w = N(o.w, 1140);
  const size = N(o.size, 34);
  return (
    <div style={{width: w, height: N(o.h, 440), display: 'flex', flexDirection: 'column', justifyContent: 'flex-start', gap: 18}}>
      {o.title ? <Kick theme={theme} text={S(o.title)} color={theme.muted} size={18} /> : null}
      {A(o.items).map((it, i) => {
        const at = N(it.at, 0);
        if (T < at) return null;
        const k = easeOut(prog(T, at, 0.35));
        const kind = NOTE_KIND[S(it.kind, 'info')] ?? NOTE_KIND.info;
        return (
          <div key={i} style={{display: 'flex', alignItems: 'flex-start', gap: 18, opacity: k, transform: `translateX(${(1 - k) * 40}px)`}}>
            <div style={{flex: 'none', width: size * 1.25, height: size * 1.25, borderRadius: 99, background: `${kind.color}26`,
              border: `2px solid ${kind.color}`, color: kind.color, display: 'flex', alignItems: 'center', justifyContent: 'center',
              fontFamily: theme.display, fontWeight: 900, fontSize: size * 0.7}}>
              {kind.icon}
            </div>
            <div style={{fontFamily: theme.body, fontWeight: 600, fontSize: size, lineHeight: 1.3, color: theme.text, paddingTop: size * 0.08}}>
              <Rich text={S(it.text)} accent={kind.color} />
            </div>
          </div>
        );
      })}
    </div>
  );
};

// letter-grade stamp: grade "C+", label, note
export const Grade: React.FC<OverlayProps> = ({o, t, theme}) => {
  const g = S(o.grade, 'B');
  const c = gradeColor(g);
  const k = backOut(prog(t, 0.05, 0.5));
  const size = N(o.size, 220);
  return (
    <div style={{display: 'flex', alignItems: 'center', gap: 44}}>
      <div style={{width: size * 1.25, height: size * 1.25, borderRadius: 40, border: `8px solid ${c}`, background: `${c}1F`,
        display: 'flex', alignItems: 'center', justifyContent: 'center', transform: `rotate(${lerp(-24, -6, k)}deg) scale(${lerp(1.8, 1, k)})`,
        opacity: clamp(k * 2), boxShadow: `0 0 80px ${c}55`}}>
        <div style={{fontFamily: theme.display, fontWeight: 900, fontSize: size, color: c, lineHeight: 1}}>{g}</div>
      </div>
      {o.label || o.note ? (
        <div style={{maxWidth: N(o.w, 620), opacity: clamp(prog(t, 0.35, 0.35))}}>
          <Kick theme={theme} text={S(o.label)} color={c} size={22} />
          <div style={{marginTop: 14, fontFamily: theme.body, fontWeight: 700, fontSize: N(o.noteSize, 44), lineHeight: 1.25, color: theme.text}}>
            <Rich text={S(o.note)} accent={c} />
          </div>
        </div>
      ) : null}
    </div>
  );
};

// pause-and-answer moment: big pause sign + question + countdown ring over `secs`
export const Pause: React.FC<OverlayProps> = ({o, t, dur, theme}) => {
  const secs = N(o.secs, Math.max(1, Math.round(dur - 0.6)));
  const left = Math.max(0, Math.ceil(secs - t));
  const r = 92;
  const circ = 2 * Math.PI * r;
  const k = clamp(t / secs);
  return (
    <div style={{width: N(o.w, 1140), display: 'flex', alignItems: 'center', gap: 56}}>
      <div style={{position: 'relative', width: 2 * r + 30, height: 2 * r + 30, flex: 'none'}}>
        <svg width={2 * r + 30} height={2 * r + 30} style={{position: 'absolute', inset: 0}}>
          <circle cx={r + 15} cy={r + 15} r={r} fill="none" stroke="rgba(255,255,255,0.12)" strokeWidth={12} />
          <circle cx={r + 15} cy={r + 15} r={r} fill="none" stroke={theme.accent} strokeWidth={12} strokeLinecap="round"
            strokeDasharray={circ} strokeDashoffset={circ * k} transform={`rotate(-90 ${r + 15} ${r + 15})`} />
        </svg>
        <div style={{position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center',
          fontFamily: theme.display, fontWeight: 900, fontSize: 96, color: theme.text}}>
          {left || '▶'}
        </div>
      </div>
      <div>
        <Kick theme={theme} text={S(o.kicker, '⏸ Pause the video')} size={24} />
        <div style={{marginTop: 18, fontFamily: theme.display, fontWeight: 900, fontSize: N(o.size, 64), lineHeight: 1.08,
          color: theme.text, textTransform: 'uppercase'}}>
          <Rich text={S(o.text, 'How would *you* answer?')} accent={theme.accent} />
        </div>
        {o.sub ? <div style={{marginTop: 18, fontFamily: theme.body, fontWeight: 500, fontSize: 30, color: theme.muted}}>{S(o.sub)}</div> : null}
      </div>
    </div>
  );
};

// the coach's breakdown: blocks[{kicker, text | steps[], at, tone}], grade{value, at}, lesson{text, at}
export const Breakdown: React.FC<OverlayProps> = ({o, T, theme}) => {
  const w = N(o.w, 1140);
  const grade = (o.grade ?? null) as Obj | null;
  const lesson = (o.lesson ?? null) as Obj | null;
  const gk = grade ? backOut(prog(T, N(grade.at, 0), 0.5)) : 0;
  const gc = grade ? gradeColor(S(grade.value)) : theme.text;
  return (
    <div style={{width: w, display: 'flex', flexDirection: 'column', gap: 22}}>
      <div style={{display: 'flex', alignItems: 'flex-end', justifyContent: 'space-between'}}>
        <div>
          <Kick theme={theme} text={S(o.kicker, 'Breakdown')} size={22} />
          <div style={{marginTop: 12, fontFamily: theme.display, fontWeight: 900, fontSize: 54, color: theme.text, textTransform: 'uppercase', lineHeight: 1}}>
            {S(o.title)}
          </div>
        </div>
        {grade && T >= N(grade.at, 0) ? (
          <div style={{width: 130, height: 130, borderRadius: 26, border: `6px solid ${gc}`, background: `${gc}1F`, display: 'flex',
            alignItems: 'center', justifyContent: 'center', fontFamily: theme.display, fontWeight: 900, fontSize: 76, color: gc,
            transform: `rotate(${lerp(-20, -6, gk)}deg) scale(${lerp(1.7, 1, gk)})`, opacity: clamp(gk * 2)}}>
            {S(grade.value)}
          </div>
        ) : null}
      </div>
      {A(o.blocks).map((b, i) => {
        const at = N(b.at, 0);
        if (T < at) return null;
        const k = easeOut(prog(T, at, 0.4));
        const tone = S(b.tone, 'info');
        const c = tone === 'good' ? '#2BD576' : tone === 'bad' ? '#FFB547' : tone === 'better' ? theme.accent : '#8FB4FF';
        const steps = A(b.steps);
        return (
          <div key={i} style={panel(theme, w, {padding: '22px 30px', borderLeft: `6px solid ${c}`, opacity: k,
            transform: `translateY(${(1 - k) * 30}px)`})}>
            <Kick theme={theme} text={S(b.kicker)} color={c} size={18} />
            {b.text ? (
              <div style={{marginTop: 10, fontFamily: theme.body, fontWeight: 600, fontSize: N(b.size, 32), lineHeight: 1.3, color: theme.text}}>
                <Rich text={S(b.text)} accent={c} />
              </div>
            ) : null}
            {steps.length ? (
              <div style={{marginTop: 14, display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap'}}>
                {steps.map((st, j) => {
                  const sk = easeOut(prog(T, N(st.at, at + 0.25 * (j + 1)), 0.3));
                  return (
                    <React.Fragment key={j}>
                      {j ? <div style={{color: theme.muted, fontSize: 30, opacity: sk}}>→</div> : null}
                      <div style={{padding: '12px 20px', borderRadius: 14, background: `${c}1F`, border: `2px solid ${c}`, opacity: sk,
                        transform: `scale(${lerp(0.8, 1, sk)})`, fontFamily: theme.body, fontWeight: 800, fontSize: 28, color: theme.text}}>
                        {S(st.text)}
                        {st.sub ? <div style={{fontWeight: 500, fontSize: 20, color: theme.muted, marginTop: 4}}>{S(st.sub)}</div> : null}
                      </div>
                    </React.Fragment>
                  );
                })}
              </div>
            ) : null}
          </div>
        );
      })}
      {lesson && T >= N(lesson.at, 0) ? (
        <div style={{display: 'flex', alignItems: 'center', gap: 18, padding: '20px 28px', borderRadius: 18, background: theme.accent,
          color: theme.accentInk, opacity: easeOut(prog(T, N(lesson.at, 0), 0.35)), fontFamily: theme.display, fontWeight: 900,
          fontSize: 34, textTransform: 'uppercase', lineHeight: 1.15}}>
          <span style={{fontSize: 40}}>★</span>
          {S(lesson.text)}
        </div>
      ) : null}
    </div>
  );
};

// chapter title card: kicker "CHAPTER 03", title, sub
export const Chapter: React.FC<OverlayProps> = ({o, t, theme}) => {
  const k = easeOut(prog(t, 0, 0.5));
  return (
    <div style={{width: N(o.w, 1140)}}>
      <Kick theme={theme} text={S(o.kicker)} size={26} />
      <div style={{marginTop: 18, fontFamily: theme.display, fontWeight: 900, fontSize: N(o.size, 96), lineHeight: 0.98,
        textTransform: 'uppercase', color: theme.text, whiteSpace: 'pre-line', clipPath: `inset(0 ${(1 - k) * 100}% 0 0)`}}>
        <Rich text={S(o.title)} accent={theme.accent} />
      </div>
      {o.sub ? <div style={{marginTop: 22, fontFamily: theme.body, fontWeight: 500, fontSize: 34, color: theme.muted,
        opacity: clamp(prog(t, 0.4, 0.4))}}>{S(o.sub)}</div> : null}
    </div>
  );
};

// darkens the whole frame under the overlays drawn after it (freeze frames, title moments)
export const Dim: React.FC<OverlayProps> = ({o, t, dur}) => {
  const {width, height} = useVideoConfig();
  const k = Math.min(easeOut(prog(t, 0, 0.35)), 1 - clamp((t - (dur - 0.3)) / 0.3));
  // w: only the left w px (e.g. the camera column); default the whole frame
  return <div style={{width: N(o.w, width), height, background: S(o.color, '#07080A'), opacity: N(o.strength, 0.82) * k}} />;
};

export const replayOverlays = {hud: Hud, qcard: QCard, notes: Notes, grade: Grade, pause: Pause, breakdown: Breakdown, chapter: Chapter, dim: Dim};
