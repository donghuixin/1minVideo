"""End-to-end unit tests for circuit-video using only synthetic PCB and synthesized drum audio."""
import json, os, shutil, subprocess, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import beats, demo, pcb_events, render, stage

FF = render.find_ffmpeg()
HAVE_FFMPEG = bool(shutil.which(FF) or os.path.exists(FF))


def write_text(path, text):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def write_json(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False)


class CircuitVideoTests(unittest.TestCase):
    def test_board_events_follow_engineering_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            pcb = os.path.join(tmp, 'demo.kicad_pcb')
            write_text(pcb, demo.board_text(seed=7))
            board = pcb_events.load(pcb)
            self.assertEqual(board['copper'], ['F.Cu', 'In1.Cu', 'In2.Cu', 'B.Cu'])
            self.assertEqual(pcb_events.plane_layers(board), ['In1.Cu'])

            res = pcb_events.build_events(board, batch=16)
            self.assertEqual(res['main'], 'U1')
            self.assertEqual(res['signal'], ['F.Cu', 'In2.Cu', 'B.Cu'])
            self.assertEqual(res['planes'], ['In1.Cu'])

            kinds = [e['kind'] for e in res['events']]
            # 工程顺序：摆件 → 扇出 → 逐层走线 → 过孔 → 整面铜 → 规则检查
            order = {'place': 0, 'fanout': 1, 'route': 2, 'via': 3, 'plane': 4, 'pour': 5, 'drc': 6}
            ranks = [order[k] for k in kinds]
            self.assertEqual(ranks, sorted(ranks))
            self.assertEqual(res['events'][0]['weight'], 'heavy')
            self.assertIn('U1', res['events'][0]['label'])
            # 同一信号层内，离主芯片近的走线先出
            u1 = next(f for f in board['footprints'] if f['ref'] == 'U1')
            in2 = [e for e in res['events'] if e['kind'] == 'route' and e['layer'] == 'In2.Cu']
            self.assertGreaterEqual(len(in2), 2)
            def min_dist(ev):
                ds = []
                for it in ev['items']:
                    sg = board['segments'][int(it.split(':')[1])]
                    ds.append(min(((p[0] - u1['x']) ** 2 + (p[1] - u1['y']) ** 2) ** 0.5 for p in (sg['a'], sg['b'])))
                return sum(ds) / len(ds)
            self.assertLessEqual(min_dist(in2[0]), min_dist(in2[-1]))

    def test_beat_detection_and_heavy_beat_planning(self):
        x, sr = demo.drum(seconds=24.0, bpm=120.0)
        bt = beats.detect(x, sr)
        self.assertAlmostEqual(bt['bpm'], 120.0, delta=0.5)
        self.assertAlmostEqual(bt['beats'][0], 0.5, delta=0.03)
        self.assertAlmostEqual(bt['beats'][4] - bt['beats'][0], 2.0, delta=0.03)

        with tempfile.TemporaryDirectory() as tmp:
            pcb = os.path.join(tmp, 'demo.kicad_pcb')
            write_text(pcb, demo.board_text(seed=7))
            ev = pcb_events.build_events(pcb_events.load(pcb), batch=12)
            tl = beats.plan(bt, ev, lead_beats=4, rest_every=3, progress=(20, 97), thresholds=(50, 80))
            # 重事件必须全部落在重拍上，进度单调涨到 97%，并标出两次跨色
            for e in tl['events']:
                if e['weight'] == 'heavy':
                    self.assertTrue(e['heavy_beat'], e['label'])
            self.assertAlmostEqual(tl['events'][0]['progress_from'], 20.0, places=1)
            self.assertAlmostEqual(tl['events'][-1]['progress_to'], 97.0, places=1)
            self.assertEqual(sum(1 for e in tl['events'] if e['color_change']), 2)
            md = beats.table(tl)
            self.assertIn('（变色）', md)

    def test_merge_when_beats_are_tight(self):
        bt = dict(bpm=120.0, meter=4, beats=[round(0.5 * i, 3) for i in range(20)],
                  downbeats=[0.0, 2.0, 4.0, 6.0, 8.0], strength=[1.0] * 20, accents=[])
        ev = dict(main='U1', signal=['F.Cu'], events=[
            dict(id=0, kind='place', label='主芯片', layer=None, weight='heavy', work=10, items=['fp:0']),
        ] + [
            dict(id=k, kind='route', label=f'F.Cu 第 {k} 批（2 根）', layer='F.Cu', weight='light', work=2, items=[f'seg:{k}'])
            for k in range(1, 22)
        ])
        tl = beats.plan(bt, ev, lead_beats=2, rest_every=3)
        self.assertGreater(tl['merged'], 0)
        self.assertLess(len(tl['events']), 22)

    def test_render_deterministic_sheet_gif_and_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            pcb = os.path.join(tmp, 'demo.kicad_pcb')
            wav = os.path.join(tmp, 'beat.wav')
            tl_path = os.path.join(tmp, 'timeline.json')
            write_text(pcb, demo.board_text(seed=7))
            x, sr = demo.drum(seconds=24.0, bpm=120.0)
            beats.write_wav(wav, x, sr)
            bt = beats.detect(x, sr)
            ev = pcb_events.build_events(pcb_events.load(pcb), batch=20)
            tl = beats.plan(bt, ev)
            write_json(tl_path, tl)

            board = pcb_events.load(pcb)
            scene = render.make_scene(board, tl)
            # 纯时间函数：同一时刻两次绘制完全一致；开场、中段、结尾画面不同；竖屏也能画
            f_early = render.draw_frame(scene, 0.2, size=(480, 270))
            f_early_2 = render.draw_frame(scene, 0.2, size=(480, 270))
            f_mid = render.draw_frame(scene, tl['events'][len(tl['events']) // 2]['t'] + 0.2, size=(480, 270))
            f_end = render.draw_frame(scene, tl['end'] - 0.1, size=(480, 270))
            f_vert = render.draw_frame(scene, 5.0, size=(270, 480))
            self.assertEqual(f_early.tobytes(), f_early_2.tobytes())
            self.assertNotEqual(f_early.tobytes(), f_mid.tobytes())
            self.assertNotEqual(f_mid.tobytes(), f_end.tobytes())
            self.assertEqual(f_vert.size, (270, 480))

            sheet = os.path.join(tmp, 'sheet.jpg')
            picks = render.render_sheet(pcb, tl_path, sheet, beat_ids=[0, 4, 16], cols=3, size=(320, 180))
            self.assertEqual(picks, [0, 4, 16])
            self.assertGreater(os.path.getsize(sheet), 2000)

            gif = os.path.join(tmp, 'demo.gif')
            n_gif = render.render_gif(pcb, tl_path, gif, fps=4, size=(320, 180), start=2.0, end=4.0)
            self.assertEqual(n_gif, 8)
            self.assertGreater(os.path.getsize(gif), 2000)

            if HAVE_FFMPEG:
                mp4 = os.path.join(tmp, 'demo.mp4')
                tl_short = dict(tl, end=3.5)
                short_path = os.path.join(tmp, 'short.json')
                write_json(short_path, tl_short)
                n_vid = render.render_video(pcb, short_path, mp4, audio=wav, fps=12, size=(320, 180))
                self.assertEqual(n_vid, 42)
                self.assertGreater(os.path.getsize(mp4), 2000)
                r = subprocess.run([FF, '-v', 'error', '-i', mp4, '-map', '0:a', '-f', 'null', '-'], capture_output=True)
                self.assertEqual(r.returncode, 0)

            stage_dir = os.path.join(tmp, 'stage')
            cues_path = os.path.join(tmp, 'cues.json')
            cues = stage.build_stage(pcb, tl_path, stage_dir, audio=wav, cues_out=cues_path)
            for name in ('index.html', 'fx.js', 'stage.js', 'data.js', 'beat.wav'):
                self.assertTrue(os.path.exists(os.path.join(stage_dir, name)), name)
            sounds = {c['sound'] for c in cues['cues']}
            self.assertTrue({'boom', 'whoosh', 'shatter', 'bell'}.issubset(sounds))


if __name__ == '__main__':
    unittest.main()
