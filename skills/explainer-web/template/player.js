/* player.js —— 把 FX.film 接到网页上：滚动推进、有声播放、字幕、幕次导航、录制接口。
 * Player.mount({ film, canvas, captions:[[起,止,文字]...]（配音时间）, acts:[[设计时间,名称]...], audio:'audio/mix.m4a' | null, fonts:[...] }) */
(function () {
  const $ = (id) => document.getElementById(id);
  function mount(cfg) {
    const film = cfg.film.mount(cfg.canvas), D = () => film.duration - 0.02;
    const track = $('track'), line = $('line'), actEl = $('act'), rail = $('rail'), bar = $('bar'), intro = $('intro'), btn = $('play'), mute = $('mute');
    const audio = cfg.audio ? new Audio() : null, INTRO = 0.025;
    const acts = (cfg.acts || []).map(([o, name]) => [film.toVoice(o), name]);
    let ready = false, cur = 0, last = -1, playing = false, clock = 0;

    // 录制接口：scripts/record.py 逐帧调用 frameAt(秒) 取图。?record 时不需要滚动与声音
    window.frameAt = (n, q) => { film.frame(Math.min(n, D())); return cfg.canvas.toDataURL('image/jpeg', q || 0.93); };
    window.FILM_DURATION = film.duration;

    if (rail) rail.innerHTML = acts.map(([t, n]) => `<button type="button" data-t="${t}"><span>${n}</span><i></i></button>`).join('');
    const span = () => track.offsetHeight - innerHeight;
    const tFromScroll = () => Math.max(0, (Math.min(1, scrollY / Math.max(1, span())) - INTRO) / (1 - INTRO)) * D();
    const scrollForT = (t) => (INTRO + t / D() * (1 - INTRO)) * span();
    const label = () => { if (btn) btn.textContent = playing ? '❚❚ 暂停' : (audio ? '▶ 有声播放' : '▶ 自动播放'); };
    function stop() { if (!playing) return; playing = false; if (audio) audio.pause(); label(); }
    async function start() {
      let t = tFromScroll(); if (t >= D() - 0.1) { t = 0; scrollTo(0, scrollForT(0)); }
      if (audio) try {
        if (audio.readyState < 1) await new Promise(r => { audio.addEventListener('loadedmetadata', r, { once: true }); setTimeout(r, 4000); });
        audio.currentTime = t; await audio.play(); if (Math.abs(audio.currentTime - t) > 0.5) audio.currentTime = t;
      } catch (e) { /* 声音放不出来时，画面仍按时钟播放 */ }
      playing = true; clock = performance.now() - t * 1000; label();
    }
    if (audio) {       // 整段读成 blob 再播：静态托管不一定支持分段请求，直接给 src 会导致无法从中间开始
      fetch(cfg.audio).then(r => r.blob()).then(b => { audio.src = URL.createObjectURL(b); }).catch(() => { audio.src = cfg.audio; });
      audio.addEventListener('ended', stop);
      if (mute) mute.onclick = () => { audio.muted = !audio.muted; mute.textContent = audio.muted ? '🔇 静音' : '🔊 声音'; mute.setAttribute('aria-pressed', audio.muted); };
    } else if (mute) mute.remove();
    if (btn) btn.onclick = () => playing ? stop() : start();
    if (rail) rail.addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; const was = playing; stop(); scrollTo({ top: scrollForT(+b.dataset.t + 0.05), behavior: was ? 'auto' : 'smooth' }); if (was) setTimeout(start, 50); });
    addEventListener('wheel', stop, { passive: true }); addEventListener('touchmove', stop, { passive: true });
    addEventListener('keydown', e => { if (e.code === 'Space' && e.target === document.body) { e.preventDefault(); playing ? stop() : start(); } });

    function tick(now) {
      if (playing) {
        let t = (audio && !audio.paused && audio.currentTime > 0) ? audio.currentTime : (now - clock) / 1000;
        if (t >= D()) { t = D(); stop(); }
        scrollTo(0, scrollForT(t)); cur = t;
      } else { const target = tFromScroll(); cur += (target - cur) * 0.14; if (Math.abs(target - cur) < 0.002) cur = target; }
      const p = scrollY / Math.max(1, span());
      if (intro) { intro.style.opacity = Math.max(0, 1 - p / INTRO * 1.4); intro.style.pointerEvents = p > INTRO * 0.5 ? 'none' : 'auto'; }
      if (bar) bar.style.width = (p * 100).toFixed(2) + '%';
      if (ready && Math.abs(cur - last) > 0.0005) {
        try { film.frame(cur); } catch (err) { console.error(err); }
        last = cur;
        const s = (cfg.captions || []).find(([a, b]) => cur >= a && cur < b), txt = s ? s[2] : ' ';
        if (line && line.textContent !== txt) line.textContent = txt;       // 字幕用 textContent，不拼 HTML
        const a = acts.filter(x => cur >= x[0]).pop();
        if (a && actEl) actEl.textContent = a[1];
        if (rail) [...rail.children].forEach((b, i) => b.classList.toggle('on', acts[i] === a));
      }
      requestAnimationFrame(tick);
    }
    label();
    Promise.all((cfg.fonts || []).map(f => document.fonts.load(f[0], f[1]))).catch(() => {}).then(() => Promise.resolve(cfg.ready)).then(() => {
      ready = true; window.READY = true; const l = $('loading'); if (l) l.remove();
    });
    requestAnimationFrame(tick);
    return { film, start, stop };
  }
  window.Player = { mount };
})();
