import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import manifest, voice

try:
    import numpy as np
    from PIL import Image
    import process
except ImportError:
    process = None
try:
    import sound
except ImportError:
    sound = None


class Manifest(unittest.TestCase):
    def test_license_verdicts(self):
        self.assertTrue(manifest.verdict('PD')[0])
        self.assertEqual(manifest.verdict('CC-BY-3.0'), (True, '须署名'))
        for bad in ('CC-BY-SA-4.0', 'CC-BY-NC-4.0', 'CC BY-ND 4.0', 'unknown', ''):
            self.assertFalse(manifest.verdict(bad)[0], bad)

    def test_check_flags_unknown_mirror_and_changed_file(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ('a.txt', 'b.txt', 'c.txt'):
                open(os.path.join(d, n), 'w').write(n)
            manifest.add(d, 'a.txt', title='甲', license='PD', source='https://example.org/a')
            manifest.add(d, 'b.txt', title='乙', license='unknown', source='https://example.org/b')
            manifest.add(d, 'c.txt', title='丙', license='CC-BY-3.0', author='某人', source='https://example.org/c', via='https://mirror.example/c')
            problems = '\n'.join(manifest.check(d))
            self.assertNotIn('a.txt', problems)
            self.assertIn('b.txt：许可未知', problems)
            self.assertIn('c.txt：从镜像下载', problems)
            open(os.path.join(d, 'a.txt'), 'w').write('changed')
            self.assertIn('a.txt：文件和登记时不一样', '\n'.join(manifest.check(d)))
            self.assertIn('- 丙：某人，CC-BY-3.0。', manifest.credits(d))


class Voice(unittest.TestCase):
    def test_spans_from_silence_events(self):
        spans = voice.spans_from_events([('start', '1.0'), ('end', '1.5'), ('start', '3.0'), ('end', '3.05'), ('start', '3.1'), ('end', '4.0')], 6.0)
        self.assertEqual(spans, [(0.0, 1.0), (1.5, 3.0), (4.0, 6.0)])

    def test_group_merges_fragments_by_sentence_length(self):
        # 三句话：长句被停顿切成两段，短句各一段
        spans = [(0.0, 2.0), (2.3, 4.0), (4.6, 5.6), (6.2, 8.2)]
        got = voice.group(spans, [voice.count_chars('一二三四五六七八九十一二三四五六七八'), voice.count_chars('一二三四五'), voice.count_chars('一二三四五六七八九十')])
        self.assertEqual(got, [(0.0, 4.0), (4.6, 5.6), (6.2, 8.2)])
        with self.assertRaises(ValueError):
            voice.group(spans[:2], [1, 1, 1])

    def test_build_anchors_follow_speed_and_lead(self):
        cues = [{'text': '第一句', 'design': 0.6}, {'text': '第二句', 'design': 5.0}]
        anchors, caps = voice.build(cues, [(0.0, 4.0), (6.0, 9.0)], speed=1.25, lead=0.8, tail=2.0, narration_end=9.0)
        self.assertEqual(anchors, [[0.0, 0.0], [0.8, 0.6], [5.6, 5.0], [8.0, 9.0], [10.0, 11.0]])
        self.assertEqual(caps[1][:2], [5.6, 8.15])
        self.assertIn('00:00:05,600 --> 00:00:08,150', voice.srt(caps))
        with self.assertRaises(ValueError):
            voice.build([{'text': 'a', 'design': 5.0}, {'text': 'b', 'design': 1.0}], [(0.0, 1.0), (2.0, 3.0)])

    def test_count_chars_treats_latin_words_as_units(self):
        self.assertEqual(voice.count_chars('AI，也许用不了十年。'), 1.5 + 7)


@unittest.skipUnless(process, '需要 numpy 和 Pillow')
class Process(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); d = self.dir.name
        y, x = np.mgrid[0:120, 0:160]
        Image.fromarray((np.clip(255 - np.hypot(x - 80, y - 60) * 4, 0, 255)).astype(np.uint8)).save(os.path.join(d, 'photo.png'))
        disc = np.zeros((120, 160, 4), np.uint8); disc[np.hypot(x - 80, y - 60) < 40] = (255, 255, 255, 255)
        Image.fromarray(disc).save(os.path.join(d, 'disc.png'))
        self.p = lambda n: os.path.join(d, n)

    def tearDown(self):
        self.dir.cleanup()

    def test_engrave_is_transparent_lines_brightest_where_photo_is_bright(self):
        self.assertEqual(process.engrave(self.p('photo.png'), self.p('eng.png')), (160, 120))
        a = np.asarray(Image.open(self.p('eng.png')))
        self.assertEqual(a.shape[2], 4)
        self.assertGreater(a[40:80, 60:100, 3].mean(), a[:20, :20, 3].mean() + 40)
        self.assertEqual(int(a[0, 0, 3]), 0)

    def test_points_fall_inside_shape(self):
        self.assertEqual(process.points(self.p('disc.png'), self.p('pts.json'), n=500), 500)
        with open(self.p('pts.json')) as f:
            data = json.load(f)
        self.assertEqual((data['ox'], data['oy']), (41, 21))
        for x, y, _ in data['pts']:
            self.assertLess(((x + data['ox'] - 80) ** 2 + (y + data['oy'] - 60) ** 2) ** 0.5, 42)

    def test_dots_grid(self):
        Image.open(self.p('disc.png')).getchannel('A').save(self.p('mask.png'))
        n = process.dots(self.p('mask.png'), self.p('dots.json'), step=8)
        self.assertTrue(60 < n < 100, n)


@unittest.skipUnless(sound, '需要 numpy、scipy')
class Sound(unittest.TestCase):
    def test_every_sound_renders_finite_audio(self):
        for name, fn in sound.SOUNDS.items():
            x = fn()
            self.assertTrue(np.isfinite(x).all() and np.abs(x).max() > 0.1, name)

    def test_mix_places_cue_and_ducks_under_voice(self):
        sr = sound.SR
        voice_track = np.zeros(4 * sr); voice_track[sr:2 * sr] = 0.5 * np.sin(2 * np.pi * 220 * np.arange(sr) / sr)
        sheet = {'duration': 4.0, 'cues': [{'at': 0, 'sound': 'pad', 'bus': 'music', 'gain': -6, 'reverb': 0, 'args': {'d': 4.0, 'a': 0.05, 'r': 0.05}},
                                           {'at': 3.0, 'sound': 'tick', 'gain': -3, 'reverb': 0}]}
        mix, vo, bed = sound.render(sheet, voice_track)
        self.assertEqual(mix.shape, (4 * sr, 2))
        self.assertLessEqual(np.abs(mix).max(), 0.99)
        rms = lambda x: float(np.sqrt(np.mean(x ** 2)))
        self.assertLess(rms(bed[int(1.2 * sr):int(1.8 * sr)]), rms(bed[int(2.3 * sr):int(2.9 * sr)]) * 0.8)   # 人声出现时配乐被压低
        self.assertEqual(sound.to_voice_time([[0, 0], [10, 5]], 2.5), 5.0)


if __name__ == '__main__':
    unittest.main()
