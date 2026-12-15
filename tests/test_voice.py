"""Transcription and voiceover, through fake engines (any object with the same methods works)."""
import json
import subprocess

import numpy as np
import soundfile as sf

from reelstudio import prepare, voice


class FakeTranscriber:
    name = 'fake'

    def __init__(self):
        self.calls = []

    def words(self, audio, language, prompt=None, temperature=None):
        self.calls.append((len(audio), language, prompt, temperature))
        return [{'word': ' hello', 'start': 0.1, 'end': 0.4, 'probability': 0.9},
                {'word': ' ', 'start': 0.4, 'end': 0.5, 'probability': 0.1}]


class FakeSpeech:
    name = 'fake-speech'

    def __init__(self):
        self.seeds = []

    def check(self):
        pass

    def register(self, reference):
        return 'voice-1'

    def generate(self, text, voice_id, language, seed, cfg, temperature=None):
        self.seeds.append(seed)
        if len(self.seeds) == 1:  # the engine sometimes returns an empty take
            return np.zeros(100, dtype=np.float32), 24000
        t = np.arange(24000) / 24000
        return (0.3 * np.sin(2 * np.pi * 200 * t)).astype(np.float32), 24000


def test_chunks_cut_in_the_middle_of_silences():
    assert prepare.plan_chunks(30, [(11.0, 12.0)], 12) == [(0.0, 11.5), (11.5, 23.5), (23.5, 30)]
    assert prepare.plan_chunks(8, [], 12) == [(0.0, 8)]


def test_transcribe_writes_words_on_the_file_timeline(tmp_path):
    sr = 16000
    tone = 0.3 * np.sin(2 * np.pi * 220 * np.arange(sr) / sr)
    sf.write(str(tmp_path / 'a.wav'), np.concatenate([tone, np.zeros(sr), tone]).astype(np.float32), sr)
    asr = FakeTranscriber()
    words = prepare.transcribe(tmp_path / 'a.wav', 'en', 'Vercel', chunk=1.6, engine=asr, log=lambda *_: None)
    assert all(c[1:] == ('en', 'Vercel', (0.0, 0.2, 0.4)) for c in asr.calls)
    assert [w['w'] for w in words] == ['hello'] * len(asr.calls)  # blank words dropped
    assert words[-1]['s'] > 1.0  # later chunks are offset to the file's timeline
    assert (tmp_path / 'words.txt').read_text().startswith('[0-0] 0.10-0.40 | hello(0)')
    assert json.loads((tmp_path / 'words.json').read_text())[0] == {'i': 0, 'w': 'hello', 's': 0.1, 'e': 0.4, 'p': 0.9}


def test_script_lines_and_sentences():
    assert voice.parse_script('# intro\nHello there. [pause=0.6]\n\nSecond line\n') == [('Hello there.', 0.6), ('Second line', None)]
    words = [{'w': w, 's': s, 'e': s + 0.4} for w, s in (('a', 0), ('b', 0.5), ('c.', 1.0), ('d', 1.6), ('e', 3.5))]
    assert [s['text'] for s in voice.sentences(words, pause=0.35, min_len=1.0)] == ['a b c.', 'd e']


def test_voiceover_retries_empty_takes_and_writes_segments(tmp_path, monkeypatch):
    (tmp_path / 'ref.wav').write_bytes(b'')
    monkeypatch.setattr(voice.VoiceProfile, 'dir', property(lambda self: tmp_path))
    speech = FakeSpeech()
    out = voice.make_voiceover([('Hello.', None), ('Bye.', 0.5)], tmp_path / 'vo.wav',
                               voice.VoiceProfile('me', {'default_reference': 'ref.wav', 'language': 'en'}),
                               language='en', speech=speech, align=False)
    segs = json.loads((tmp_path / 'vo.segments.json').read_text())
    assert [s['text'] for s in segs] == ['Hello.', 'Bye.'] and segs[1]['s'] > segs[0]['e']
    assert speech.seeds[:2] == [7, 1007]  # empty first take retried with a new seed
    dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(out)],
                               capture_output=True, text=True).stdout)
    assert 1.5 < dur < 2.6


def test_start_keeps_the_transcript_while_the_timeline_is_unchanged(tmp_path, monkeypatch):
    from reelstudio import media, studio

    monkeypatch.setattr(studio, 'WORK', tmp_path / 'work')
    asr = FakeTranscriber()
    monkeypatch.setattr(prepare, 'transcriber', lambda name='auto': asr)
    src = tmp_path / 'raw.mp4'
    media.ffmpeg('-f', 'lavfi', '-i', 'testsrc=size=360x640:rate=30:duration=2', '-f', 'lavfi', '-i', 'sine=duration=2',
                 '-shortest', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', src)
    profile = studio.Profile(studio.DEFAULTS)
    prepare.start(src, 'p', profile, sheet=False)
    first = len(asr.calls)
    prepare.start(src, 'p', profile, sheet=False)  # e.g. rebuilding the media on another machine
    assert len(asr.calls) == first > 0
    prepare.start(src, 'p', profile, sheet=False, prompt='Vercel')  # a new hint redoes it
    prepare.start(src, 'p', profile, sheet=False, end=1.0)  # so does a new timeline
    assert len(asr.calls) == 3 * first
