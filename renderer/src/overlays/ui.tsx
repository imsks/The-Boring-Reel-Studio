import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {clamp, countUp, easeOut, pop, prog} from '../anim';
import {Card, Emoji, Icon, Kicker, Logo, Marked, Rich, logoTitle} from '../primitives';
import type {OverlayProps} from './types';

const S = (v: unknown, d = '') => (typeof v === 'string' ? v : d);
const N = (v: unknown, d: number) => (typeof v === 'number' ? v : d);

type Item = {text: string; at?: number; state?: 'check' | 'cross' | 'none'; emoji?: string; mark?: string};
const withAt = (items: Item[], s: number, step = 0.35) => items.map((it, i) => ({...it, at: it.at ?? s + 0.2 + i * step}));

export const Checklist: React.FC<OverlayProps> = ({o, T, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const items = withAt((o.items as Item[]) ?? [], o.s);
  return (
    <Card theme={theme} pad="30px 40px 34px" style={{width: N(o.w, 820), boxSizing: 'border-box'}}>
      {o.title ? (
        <div style={{marginBottom: 22}}>
          <Kicker theme={theme} text={S(o.title)} size={26} />
        </div>
      ) : null}
      <div style={{display: 'flex', flexDirection: 'column', gap: 20}}>
        {items.map((it, i) => {
          const at = it.at as number;
          const k = easeOut(clamp((T - at) / 0.3));
          const tick = pop(frame, fps, at - o.s + 0.15, 240, 12);
          const st = it.state ?? 'check';
          const col = st === 'cross' ? theme.danger : theme.accent;
          return (
            <div key={i} style={{display: 'flex', alignItems: 'center', gap: 22, opacity: k, transform: `translateX(${(1 - k) * 40}px)`}}>
              <div
                style={{
                  width: 54,
                  height: 54,
                  borderRadius: 16,
                  border: `3px solid ${T >= at ? col : 'rgba(255,255,255,0.3)'}`,
                  background: T >= at + 0.15 && st !== 'none' ? col : 'transparent',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  flexShrink: 0,
                }}
              >
                {st !== 'none' ? (
                  <div style={{transform: `scale(${T >= at + 0.15 ? tick : 0})`}}>
                    <Icon name={st === 'cross' ? 'x' : 'check'} size={36} color={theme.accentInk} stroke={3.6} />
                  </div>
                ) : null}
              </div>
              {it.emoji ? <Emoji name={it.emoji} size={56} /> : null}
              <div style={{fontFamily: theme.body, fontWeight: 700, fontSize: N(o.size, 38), color: theme.text, lineHeight: 1.15}}>
                <Rich text={it.text} accent={theme.accent} />
              </div>
            </div>
          );
        })}
      </div>
    </Card>
  );
};

type Line = {text: string; at?: number; kind?: 'cmd' | 'out' | 'ok' | 'dim'};

export const Terminal: React.FC<OverlayProps> = ({o, T, theme}) => {
  const lines = ((o.lines as Line[]) ?? []).map((l, i) => ({...l, at: l.at ?? o.s + 0.3 + i * 0.9}));
  const cps = N(o.cps, 30);
  const w = N(o.w, 880);
  const visible = lines.filter((l) => T >= (l.at as number));
  const last = visible[visible.length - 1];
  return (
    <div style={{width: w, borderRadius: 26, overflow: 'hidden', boxShadow: theme.shadow, border: '1.5px solid rgba(255,255,255,0.14)'}}>
      <div style={{height: 64, background: '#1E2127', display: 'flex', alignItems: 'center', padding: '0 24px', gap: 12, position: 'relative'}}>
        {['#FF5F57', '#FEBC2E', '#28C840'].map((c) => (
          <div key={c} style={{width: 20, height: 20, borderRadius: 99, background: c}} />
        ))}
        <div style={{position: 'absolute', left: 0, right: 0, textAlign: 'center', fontFamily: theme.body, fontWeight: 600, fontSize: 24, color: 'rgba(255,255,255,0.55)'}}>
          {S(o.title, 'zsh')}
        </div>
      </div>
      <div style={{background: '#0F1115', padding: '26px 30px 30px', minHeight: N(o.h, 260), boxSizing: 'border-box'}}>
        {visible.map((l, i) => {
          const isCmd = (l.kind ?? 'cmd') === 'cmd';
          const n = isCmd ? Math.floor((T - (l.at as number)) * cps) : l.text.length;
          const shown = l.text.slice(0, n);
          const typing = isCmd && n < l.text.length;
          const color = l.kind === 'ok' ? theme.accent : l.kind === 'dim' || l.kind === 'out' ? 'rgba(255,255,255,0.62)' : '#F2F2F2';
          return (
            <div key={i} style={{fontFamily: theme.mono, fontSize: N(o.size, 31), lineHeight: 1.55, color, whiteSpace: 'pre-wrap'}}>
              {isCmd ? <span style={{color: theme.accent}}>❯ </span> : l.kind === 'ok' ? '✓ ' : ''}
              {shown}
              {(typing || l === last) && Math.floor(T * 2.2) % 2 === 0 ? (
                <span style={{display: 'inline-block', width: 16, height: 32, background: theme.accent, verticalAlign: 'middle', marginLeft: 4}} />
              ) : null}
            </div>
          );
        })}
      </div>
    </div>
  );
};

// LinkedIn / X post mock with live reaction counter
export const SocialPost: React.FC<OverlayProps> = ({o, t, theme}) => {
  const platform = S(o.platform, 'linkedin');
  const dark = platform === 'x';
  const likes = countUp(S(o.likes, '1,248'), prog(t, 0.4, N(o.countDur, 1.6)));
  const fg = dark ? '#E7E9EA' : '#191919';
  const sub = dark ? '#71767B' : '#666666';
  const text = S(o.text);
  return (
    <div
      style={{
        width: N(o.w, 860),
        background: dark ? '#000000' : '#FFFFFF',
        borderRadius: 28,
        padding: '30px 34px 24px',
        boxShadow: theme.shadow,
        border: dark ? '1.5px solid #2F3336' : 'none',
        boxSizing: 'border-box',
        position: 'relative',
      }}
    >
      <div style={{position: 'absolute', right: 30, top: 30}}>
        <Logo name={platform === 'x' ? 'x' : 'linkedin'} size={48} mono={dark ? '#FFFFFF' : undefined} />
      </div>
      <div style={{display: 'flex', alignItems: 'center', gap: 18}}>
        <div
          style={{
            width: 84,
            height: 84,
            borderRadius: 99,
            background: theme.accent,
            color: theme.accentInk,
            fontFamily: theme.display,
            fontWeight: 900,
            fontSize: 34,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          {S(o.initials, 'YOU')}
        </div>
        <div>
          <div style={{fontFamily: theme.body, fontWeight: 700, fontSize: 32, color: fg}}>{S(o.name, 'You')}</div>
          <div style={{fontFamily: theme.body, fontWeight: 500, fontSize: 24, color: sub}}>{S(o.headline, 'Building in public')}</div>
          <div style={{fontFamily: theme.body, fontWeight: 500, fontSize: 21, color: sub}}>{S(o.time, '1d')} · 🌐</div>
        </div>
      </div>
      <div style={{fontFamily: theme.body, fontWeight: 500, fontSize: 31, lineHeight: 1.38, color: fg, marginTop: 22, whiteSpace: 'pre-wrap'}}>
        {text.split(/(#[\w]+)/g).map((p, i) =>
          p.startsWith('#') ? (
            <span key={i} style={{color: dark ? '#1D9BF0' : '#0A66C2', fontWeight: 600}}>
              {p}
            </span>
          ) : (
            <span key={i}>{p}</span>
          ),
        )}
      </div>
      <div style={{display: 'flex', alignItems: 'center', gap: 12, marginTop: 22, paddingTop: 18, borderTop: `1.5px solid ${dark ? '#2F3336' : '#E8E8E8'}`}}>
        <div style={{display: 'flex'}}>
          {['thumbs_up', 'red_heart', 'clapping_hands'].map((e, i) => (
            <div key={e} style={{marginLeft: i ? -10 : 0, background: dark ? '#000' : '#fff', borderRadius: 99, padding: 2}}>
              <Emoji name={e} size={40} />
            </div>
          ))}
        </div>
        <div style={{fontFamily: theme.body, fontWeight: 600, fontSize: 26, color: sub, fontVariantNumeric: 'tabular-nums'}}>
          {likes} · {S(o.comments, '86 comments')}
        </div>
      </div>
    </div>
  );
};

type Opt = {name?: string; emoji?: string; label?: string};

// "WANT AI?  [JavaScript ✗] → [Python ✓]"
export const Choice: React.FC<OverlayProps> = ({o, T, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const no = (o.no as Opt) ?? {};
  const yes = (o.yes as Opt) ?? {};
  const at = N(o.at, o.s + 0.6);
  const k = clamp((T - at) / 0.35);
  const badge = pop(frame, fps, at - o.s + 0.1, 240, 11);
  const tile = (opt: Opt, kind: 'no' | 'yes') => {
    const isNo = kind === 'no';
    return (
      <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 12, opacity: isNo ? 1 - 0.55 * k : 1, position: 'relative'}}>
        <div
          style={{
            width: 170,
            height: 170,
            borderRadius: 36,
            background: '#FFFFFF',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            border: `6px solid ${!isNo && T >= at ? theme.accent : 'transparent'}`,
            boxSizing: 'border-box',
            position: 'relative',
          }}
        >
          {opt.name ? <Logo name={opt.name} size={92} /> : opt.emoji ? <Emoji name={opt.emoji} size={110} /> : null}
          {isNo ? (
            <div style={{position: 'absolute', left: -10, right: -10, top: '50%', height: 10, borderRadius: 8, background: theme.danger, transform: `rotate(-24deg) scaleX(${k})`}} />
          ) : null}
        </div>
        <div style={{fontFamily: theme.display, fontWeight: 800, fontSize: 32, color: theme.text, whiteSpace: 'nowrap', textDecoration: isNo && k > 0.5 ? 'line-through' : 'none'}}>
          {opt.label ?? (opt.name ? logoTitle(opt.name) : '')}
        </div>
        {T >= at ? (
          <div
            style={{
              position: 'absolute',
              right: -16,
              top: -16,
              width: 58,
              height: 58,
              borderRadius: 99,
              background: isNo ? theme.danger : theme.accent,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              transform: `scale(${badge})`,
              boxShadow: '0 6px 14px rgba(0,0,0,0.35)',
            }}
          >
            <Icon name={isNo ? 'x' : 'check'} size={36} color={isNo ? '#fff' : theme.accentInk} stroke={3.6} />
          </div>
        ) : null}
      </div>
    );
  };
  return (
    <Card theme={theme} pad="28px 46px 32px" style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 24}}>
      {o.title ? (
        <div style={{display: 'flex', alignItems: 'center', gap: 14}}>
          {o.titleEmoji ? <Emoji name={S(o.titleEmoji)} size={54} /> : null}
          <div style={{fontFamily: theme.display, fontWeight: 900, fontSize: 40, textTransform: 'uppercase', color: theme.text}}>
            <Rich text={S(o.title)} accent={theme.accent} />
          </div>
        </div>
      ) : null}
      <div style={{display: 'flex', alignItems: 'center', gap: 30}}>
        {tile(no, 'no')}
        <Icon name="arrow-right" size={60} color={theme.accent} stroke={3} />
        {tile(yes, 'yes')}
      </div>
    </Card>
  );
};

type Branch = {label: string; emoji?: string; at?: number};

// Decision: question pill, then YES / NO branches appearing at their cue times
export const Fork: React.FC<OverlayProps> = ({o, T, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const yes = (o.yes as Branch) ?? {label: ''};
  const no = (o.no as Branch) ?? {label: ''};
  const branch = (b: Branch, good: boolean, side: number) => {
    const at = b.at ?? o.s + (good ? 0.5 : 1.0);
    const k = pop(frame, fps, at - o.s, 200, 13);
    const lineK = easeOut(clamp((T - at + 0.15) / 0.3));
    const col = good ? theme.accent : theme.danger;
    return (
      <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', width: 390}}>
        <svg width={390} height={70} style={{overflow: 'visible'}}>
          <path
            d={side < 0 ? 'M390 0 C 300 0, 195 10, 195 70' : 'M0 0 C 90 0, 195 10, 195 70'}
            stroke={col}
            strokeWidth={6}
            fill="none"
            strokeLinecap="round"
            strokeDasharray={300}
            strokeDashoffset={300 * (1 - lineK)}
          />
        </svg>
        <div
          style={{
            transform: `scale(${T >= at ? k : 0})`,
            background: theme.card,
            border: `3px solid ${col}`,
            borderRadius: 30,
            padding: '20px 24px',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            gap: 8,
            width: 360,
            boxSizing: 'border-box',
            boxShadow: theme.shadow,
          }}
        >
          <div style={{display: 'flex', alignItems: 'center', gap: 10}}>
            <Icon name={good ? 'check' : 'x'} size={40} color={col} stroke={3.4} />
            <div style={{fontFamily: theme.display, fontWeight: 900, fontSize: 36, color: col}}>{good ? S(o.yesWord, 'YES') : S(o.noWord, 'NO')}</div>
          </div>
          {b.emoji ? <Emoji name={b.emoji} size={92} /> : null}
          <div style={{fontFamily: theme.display, fontWeight: 800, fontSize: 32, color: theme.text, textAlign: 'center', textTransform: 'uppercase', lineHeight: 1.12}}>
            {b.label}
          </div>
        </div>
      </div>
    );
  };
  return (
    <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center'}}>
      <div
        style={{
          background: theme.accent,
          color: theme.accentInk,
          borderRadius: 60,
          padding: '20px 40px',
          fontFamily: theme.display,
          fontWeight: 900,
          fontSize: 42,
          textTransform: 'uppercase',
          whiteSpace: 'nowrap',
          boxShadow: theme.shadow,
        }}
      >
        {S(o.question)}
      </div>
      <div style={{display: 'flex', gap: 30}}>
        {branch(yes, true, -1)}
        {branch(no, false, 1)}
      </div>
    </div>
  );
};

// Resume sheet: bullets appear at cues, `mark` substrings get a highlighter sweep, optional stamp
export const Resume: React.FC<OverlayProps> = ({o, T, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const items = withAt((o.items as Item[]) ?? [], o.s, 0.6);
  const stamp = o.stamp as {text: string; at?: number} | undefined;
  const stampAt = stamp?.at ?? o.e - 1.2;
  const sk = pop(frame, fps, stampAt - o.s, 260, 15);
  return (
    <div style={{position: 'relative', filter: 'drop-shadow(0 26px 44px rgba(0,0,0,0.42))'}}>
      <div style={{width: N(o.w, 800), background: '#FFFFFF', borderRadius: 18, padding: '40px 48px 44px', boxSizing: 'border-box', color: '#111'}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 22}}>
          <div style={{width: 92, height: 92, borderRadius: 99, background: '#E9E9E9'}} />
          <div style={{flex: 1}}>
            <div style={{fontFamily: theme.display, fontWeight: 900, fontSize: 40}}>{S(o.name, 'YOUR NAME')}</div>
            <div style={{fontFamily: theme.body, fontWeight: 500, fontSize: 26, color: '#666'}}>{S(o.role, 'Software Engineer')}</div>
          </div>
        </div>
        <div style={{display: 'flex', alignItems: 'center', gap: 14, margin: '30px 0 18px'}}>
          <div style={{fontFamily: theme.display, fontWeight: 900, fontSize: 28, letterSpacing: 4, color: '#111'}}>{S(o.section, 'PROJECTS')}</div>
          <div style={{flex: 1, height: 4, background: theme.accent, borderRadius: 4}} />
        </div>
        {o.project ? <div style={{fontFamily: theme.body, fontWeight: 800, fontSize: 32, marginBottom: 12}}>{S(o.project)}</div> : null}
        <div style={{display: 'flex', flexDirection: 'column', gap: 14}}>
          {items.map((it, i) => {
            const at = it.at as number;
            const k = easeOut(clamp((T - at) / 0.3));
            const mk = easeOut(clamp((T - at - 0.25) / 0.45));
            return (
              <div key={i} style={{display: 'flex', gap: 14, fontFamily: theme.body, fontWeight: 600, fontSize: N(o.size, 31), lineHeight: 1.3, opacity: k, transform: `translateY(${(1 - k) * 16}px)`}}>
                <span style={{color: '#111'}}>•</span>
                <Marked text={it.text} mark={it.mark} k={mk} color="rgba(200,247,62,0.95)" />
              </div>
            );
          })}
        </div>
      </div>
      {stamp && T >= stampAt ? (
        <div
          style={{
            position: 'absolute',
            right: -30,
            bottom: -40,
            transform: `rotate(-12deg) scale(${2.2 - 1.2 * sk})`,
            opacity: clamp(sk * 1.5),
            border: `7px solid ${theme.ok}`,
            color: theme.ok,
            borderRadius: 16,
            padding: '10px 26px',
            fontFamily: theme.display,
            fontWeight: 900,
            fontSize: 46,
            letterSpacing: 3,
            background: 'rgba(255,255,255,0.92)',
            whiteSpace: 'nowrap',
          }}
        >
          {stamp.text}
        </div>
      ) : null}
    </div>
  );
};

// 7-day tracker that fills across the overlay duration
export const Week: React.FC<OverlayProps> = ({o, t, dur, theme}) => {
  const days = (o.days as string[]) ?? ['M', 'T', 'W', 'T', 'F', 'S', 'S'];
  const fillDur = N(o.fillDur, Math.min(dur - 0.4, 2.4));
  return (
    <Card theme={theme} pad="28px 36px 32px" style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 22}}>
      <div style={{display: 'flex', alignItems: 'center', gap: 16}}>
        {o.emoji ? <Emoji name={S(o.emoji)} size={60} /> : null}
        <div style={{fontFamily: theme.display, fontWeight: 900, fontSize: 44, textTransform: 'uppercase', color: theme.text}}>
          <Rich text={S(o.title, '1 *WEEK* TEST')} accent={theme.accent} />
        </div>
      </div>
      <div style={{display: 'flex', gap: 14}}>
        {days.map((d, i) => {
          const on = t >= 0.3 + (i / days.length) * fillDur;
          return (
            <div
              key={i}
              style={{
                width: 92,
                height: 104,
                borderRadius: 20,
                background: on ? theme.accent : 'rgba(255,255,255,0.08)',
                border: `2px solid ${on ? theme.accent : 'rgba(255,255,255,0.18)'}`,
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                justifyContent: 'center',
                gap: 2,
                color: on ? theme.accentInk : theme.muted,
                fontFamily: theme.display,
                fontWeight: 900,
                fontSize: 34,
              }}
            >
              {d}
              {on ? <Icon name="check" size={30} color={theme.accentInk} stroke={3.6} /> : <div style={{height: 30}} />}
            </div>
          );
        })}
      </div>
      {o.sub ? <div style={{fontFamily: theme.body, fontWeight: 600, fontSize: 30, color: theme.muted}}>{S(o.sub)}</div> : null}
    </Card>
  );
};

type Step = {label?: string; icon?: string; logo?: string; emoji?: string; at?: number};

// Icon tiles joined by arrows (calls -> interview -> offer -> negotiate): each tile pops in on its word, the newest
// one is outlined in the accent. join: arrow | plus | none. Paper theme = line art on white prints.
export const Flow: React.FC<OverlayProps> = ({o, T, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const items = withAt((o.items as Item[]) ?? [], o.s, 0.4) as (Step & {at: number})[];
  const tile = N(o.tile, 128);
  const join = S(o.join, 'arrow');
  const live = items.reduce((m, it, i) => (T >= it.at ? i : m), -1);
  return (
    <div style={{display: 'flex', alignItems: 'flex-start', gap: 8}}>
      {items.map((it, i) => {
        const k = pop(frame, fps, it.at - o.s, 220, 13);
        const on = i === live;
        return (
          <React.Fragment key={i}>
            {i > 0 && join !== 'none' ? (
              <div style={{height: tile, display: 'flex', alignItems: 'center', opacity: clamp(k * 2)}}>
                <Icon name={join === 'plus' ? 'plus' : 'arrow-right'} size={tile * 0.3} color={theme.muted} stroke={2.6} />
              </div>
            ) : null}
            <div
              style={{
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: 14,
                width: tile + 44,
                opacity: clamp(k * 2),
                transform: `scale(${0.6 + 0.4 * k})`,
              }}
            >
              <div
                style={{
                  width: tile,
                  height: tile,
                  boxSizing: 'border-box',
                  borderRadius: tile * 0.26,
                  background: theme.card,
                  border: `${on ? 4 : 2}px solid ${on ? theme.accent : theme.line}`,
                  boxShadow: theme.shadow,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                {it.logo ? (
                  <Logo name={it.logo} size={tile * 0.5} />
                ) : it.emoji ? (
                  <Emoji name={it.emoji} size={tile * 0.6} />
                ) : (
                  <Icon name={it.icon ?? 'circle'} size={tile * 0.46} color={on ? theme.accent : theme.text} stroke={2.2} />
                )}
              </div>
              {it.label ? (
                <div style={{fontFamily: theme.body, fontWeight: 700, fontSize: N(o.size, 28), color: theme.text, textAlign: 'center', lineHeight: 1.1}}>
                  {it.label}
                </div>
              ) : null}
            </div>
          </React.Fragment>
        );
      })}
    </div>
  );
};

// Comment-to-DM call to action: a comment bar types `text` ("LINK") from `at`, then `reply` {text, at} pops under it
export const CommentCta: React.FC<OverlayProps> = ({o, T, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const text = S(o.text, 'LINK');
  const at = N(o.at, o.s + 0.3);
  const cps = N(o.cps, 8);
  const n = clamp(Math.floor((T - at) * cps), 0, text.length);
  const done = n >= text.length;
  const reply = o.reply as {text?: string; at?: number} | undefined;
  const rk = reply ? pop(frame, fps, N(reply.at, at + 1.2) - o.s, 220, 13) : 0;
  const caret = !done && Math.floor(T * 3) % 2 === 0;
  return (
    <div style={{display: 'flex', flexDirection: 'column', alignItems: 'stretch', gap: 22, width: N(o.w, 780)}}>
      <Card theme={theme} pad="20px 34px 20px 20px" style={{display: 'flex', alignItems: 'center', gap: 24, borderRadius: 999}}>
        <div
          style={{
            width: 76,
            height: 76,
            borderRadius: 99,
            flexShrink: 0,
            background: 'linear-gradient(135deg, #F9CE34, #EE2A7B 55%, #6228D7)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <Icon name="user" size={40} color="#FFFFFF" stroke={2.4} />
        </div>
        <div
          style={{
            flex: 1,
            fontFamily: theme.body,
            fontWeight: n ? 800 : 500,
            fontSize: n ? 50 : 36,
            letterSpacing: n ? 3 : 0,
            color: n ? theme.text : theme.muted,
            whiteSpace: 'nowrap',
          }}
        >
          {n ? text.slice(0, n) : S(o.placeholder, 'Add a comment…')}
          <span style={{opacity: caret ? 1 : 0, color: theme.accent, fontWeight: 400}}>|</span>
        </div>
        <div style={{fontFamily: theme.body, fontWeight: 800, fontSize: 34, color: done ? '#3897F0' : theme.muted}}>{S(o.button, 'Post')}</div>
      </Card>
      {reply?.text ? (
        <div style={{alignSelf: 'center', transform: `scale(${0.6 + 0.4 * rk})`, opacity: clamp(rk * 2)}}>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 16,
              background: theme.accent,
              color: theme.accentInk,
              borderRadius: 999,
              padding: '18px 36px',
              fontFamily: theme.body,
              fontWeight: 800,
              fontSize: 36,
              boxShadow: theme.shadow,
              whiteSpace: 'nowrap',
            }}
          >
            <Icon name="send" size={36} color={theme.accentInk} stroke={2.4} />
            {reply.text}
          </div>
        </div>
      ) : null}
    </div>
  );
};

export const uiOverlays = {
  checklist: Checklist,
  terminal: Terminal,
  post: SocialPost,
  choice: Choice,
  fork: Fork,
  resume: Resume,
  week: Week,
  flow: Flow,
  comment: CommentCta,
};
