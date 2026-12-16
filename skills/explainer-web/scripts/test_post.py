import json, os, shutil, subprocess, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asr_align, post, timeline

HAVE_FFMPEG = shutil.which(post.FFMPEG) is not None


class Timeline(unittest.TestCase):
    LINES = [['S1', 'A1', '三张原理图都画完了。'], ['S1', 'A2', 'GPT 用了 11 分半。'], ['S2', 'B1', '第一题，板子做多大。']]

    def test_section_gap_and_keys(self):
        tl = timeline.build(self.LINES, lead=1.0, gap=0.5, section_gap=1.0, tail=2.0)
        a1, a2, b1 = tl['lines']
        self.assertEqual(a1['t0'], 1.0)
        self.assertAlmostEqual(a2['t0'], a1['t1'] + 0.5, places=2)
        self.assertAlmostEqual(b1['t0'], a2['t1'] + 1.5, places=2)        # 换小节多停 1 秒
        self.assertEqual(tl['SS']['S1'], 0.0); self.assertAlmostEqual(tl['SS']['S2'], b1['t0'] - 0.4, places=2)
        self.assertAlmostEqual(tl['total'], b1['t1'] + 0.5 + 2.0, places=2)

    def test_measured_durations_override_estimate(self):
        tl = timeline.build(self.LINES, dur={'A2': 3.0})
        a2 = tl['lines'][1]
        self.assertAlmostEqual(a2['t1'] - a2['t0'], 3.0, places=2)

    def test_durations_from_alignment(self):
        aligned = [dict(i=5, t0=10.0, t1=12.0), dict(i=6, t0=None, t1=None), dict(i=7, t0=15.0, t1=16.5)]
        dur, clips = timeline.durations(aligned, self.LINES, first=5, silent={'A2': 1.2})
        self.assertEqual(dur, {'A1': 2.17, 'A2': 1.2, 'B1': 1.67})
        self.assertEqual([c[0] for c in clips], ['A1', 'B1'])

    def test_srt_skips_silent_lines(self):
        lines = [dict(t0=0, t1=1, text='甲'), dict(t0=1, t1=2, text=''), dict(t0=2, t1=3.5, text='乙')]
        self.assertEqual(timeline.srt(lines).count('-->'), 2)


class Match(unittest.TestCase):
    SEGS = [dict(a=0.0, b=2.0, text='这一年ai做硬件的消息一条接一条'), dict(a=2.5, b=4.0, text='首先是原理图绘制'),
            dict(a=4.6, b=5.2, text='cloud'), dict(a=5.4, b=8.0, text='第二个完成四十五分二十六秒'), dict(a=8.6, b=10.0, text='我们下期见')]
    LINES = ['这一年，AI 做硬件的消息一条接一条。', 'Claude 第二个完成，45 分 26 秒。', '欢迎点赞投币收藏。', '我们下期见。']

    def test_lines_found_missing_and_extra(self):
        res = asr_align.match(self.SEGS, self.LINES)
        self.assertEqual((res[0]['t0'], res[0]['t1']), (0.0, 2.0))
        self.assertEqual(res[1]['t0'], 5.4)                # 名字被识别成别的词，单独一段，起点要人看
        self.assertIsNone(res[2]['t0'])                    # 漏读
        self.assertEqual(res[3]['t0'], 8.6)
        notes = '\n'.join(asr_align.report(self.SEGS, res))
        self.assertIn('漏读  第 2 句', notes)
        self.assertIn('首先是原理图绘制', notes)           # 多读：稿子里没有
        self.assertIn('英文开头 第 1 句', notes)


class Plans(unittest.TestCase):
    def test_atempo_chain_stays_in_range(self):
        for k in (0.3, 0.6, 1.0, 1.9, 3.5, 5.0):
            parts = [float(p.split('=')[1]) for p in post.atempo(k).split(',')]
            self.assertTrue(all(0.5 <= p <= 2.0 for p in parts), k)
            prod = 1.0
            for p in parts:
                prod *= p
            self.assertAlmostEqual(prod, k, places=4)

    def test_warp_waits_for_long_lines_and_compresses_short_ones(self):
        mp, starts = post.plan_warp([0, 6.72, 15.66, 21.31], 24.7, [8.6, 4.9, 4.9, 4.6])
        outs = [o for _, o in mp]
        self.assertTrue(all(b > a for a, b in zip(outs, outs[1:])))
        for k in range(1, 4):                              # 每句都在上一句说完之后、对应事件之后才开始
            self.assertGreaterEqual(starts[k], starts[k - 1] + [8.6, 4.9, 4.9][k - 1])
            self.assertAlmostEqual(starts[k], outs[k] + 0.25, places=2)
        for (i0, o0), (i1, o1) in zip(mp, mp[1:]):          # 最多加快到 1/0.6 倍
            self.assertGreaterEqual((o1 - o0) / (i1 - i0), 0.59)

    def test_gap_plan(self):
        segs = post.plan_gaps([(10.0, 11.5), (20.0, 20.9), (30.0, 34.0)], 40.0)
        self.assertEqual(segs[0], (0.0, 10.3, 1.0))
        self.assertEqual(segs[1], (10.3, 11.2, 2.0))
        self.assertNotIn(20.3, [s[0] for s in segs])       # 太短的停顿不动
        self.assertIn((30.3, 33.7, 2.0), segs)
        self.assertEqual(segs[-1], (33.7, 40.0, 1.0))

    def test_parse_keep(self):
        self.assertEqual(post.parse_keep('0-5:2,7.5-9'), [(0.0, 5.0, 2.0), (7.5, 9.0, 1.0)])


@unittest.skipUnless(HAVE_FFMPEG, '需要 ffmpeg')
class Media(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.src = os.path.join(self.d, 'src.mp4')
        post.run(['-f', 'lavfi', '-i', 'testsrc2=s=320x180:r=30:d=6', '-f', 'lavfi', '-i', 'sine=f=440:d=6',
                  '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', self.src])

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_sections_cut_and_speed(self):
        out = os.path.join(self.d, 'cut.mp4')
        post.segments_to_file(self.src, post.parse_keep('0-2:2,4-6'), out)
        self.assertAlmostEqual(post.duration(out), 3.0, delta=0.15)

    def test_warp_hits_mapped_length(self):
        out = os.path.join(self.d, 'warp.mp4')
        post.warp(self.src, out, post.parse_map('0:0,3:4.5,6:7.5'))
        self.assertAlmostEqual(post.duration(out), 7.5, delta=0.15)

    def test_prepend_adds_hold(self):
        img = os.path.join(self.d, 'cover.png'); out = os.path.join(self.d, 'pre.mp4')
        post.run(['-f', 'lavfi', '-i', 'color=c=red:s=640x360', '-frames:v', '1', img])
        post.prepend(self.src, img, out, hold=1.5)
        self.assertAlmostEqual(post.duration(out), 7.5, delta=0.15)


if __name__ == '__main__':
    unittest.main()
