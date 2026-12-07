// 구독 카드의 '✨ 추천' 버튼 → 그 구독에 맞춘 이번 주 추천 팝업
(function () {
  var dialog = document.getElementById('rec-dialog');
  if (!dialog) return;
  var body = document.getElementById('rec-body');
  var nameEl = document.getElementById('rec-name');
  var metaEl = document.getElementById('rec-meta');
  var cache = {};          // 구독 id → 응답 (같은 주에는 내용이 같으니 한 번만 불러옴)
  var opener = null, currentSid = null;

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;   // textContent → HTML이 섞여도 안전
    return e;
  }

  function showMessage(text, retry, loading) {
    body.innerHTML = '';
    var box = el('div', 'rec-msg' + (loading ? ' loading' : ''), text);
    if (retry) {
      var b = el('button', 'sm', '다시 시도');
      b.type = 'button';
      b.addEventListener('click', function () { load(currentSid); });
      box.appendChild(b);
    }
    body.appendChild(box);
  }

  function fallbackCopy(text) {   // http(로컬 IP 등)에서도 복사되게
    var ta = el('textarea'); ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); } catch (e) {}
    ta.remove();
  }
  function copyButton(text) {
    var b = el('button', 'sm', '프롬프트 복사');
    b.type = 'button';
    b.addEventListener('click', function () {
      var done = function () { b.textContent = '복사됨 ✓'; setTimeout(function () { b.textContent = '프롬프트 복사'; }, 1500); };
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(done, function () { fallbackCopy(text); done(); });
      } else { fallbackCopy(text); done(); }
    });
    return b;
  }

  // 포스터: 이미지가 있으면 2:3 썸네일, 없거나 깨지면 제목 첫 글자 타일
  // shape: 'poster'(영상 2:3) | 'photo'(배달 4:3) | 'thumb'(AI 1:1) — 크기는 CSS에서 고정
  var SIZES = { poster: [60, 90], photo: [320, 240], thumb: [88, 88] };
  var ALT = { poster: ' 포스터', photo: ' 사진', thumb: ' 예시 이미지' };
  function imgFallback(it, shape) {
    var f = el('span', 'rec-img rec-' + shape + ' rec-img-empty', (it.title || '?').charAt(0));
    f.setAttribute('aria-hidden', 'true');
    return f;
  }
  function picture(it, shape) {
    if (!it.image) return imgFallback(it, shape);
    var img = el('img', 'rec-img rec-' + shape);
    img.src = it.image; img.alt = it.title + ALT[shape];
    img.width = SIZES[shape][0]; img.height = SIZES[shape][1]; img.loading = 'lazy';
    img.addEventListener('error', function () { img.replaceWith(imgFallback(it, shape)); });
    return img;
  }

  function render(g) {
    nameEl.textContent = '✨ ' + g.name + ' 추천';
    metaEl.textContent = g.category + ' · ' + g.week;
    body.innerHTML = '';
    if (g.error) { showMessage('추천을 불러오지 못했어요. ' + g.error, true); return; }
    body.appendChild(el('h3', 'rec-sub', g.title));
    var list;
    if (g.display === 'grid') {          // 배달: 사진 카드 2열
      list = el('ul', 'rec-grid');
      g.items.forEach(function (it) {
        var li = el('li', 'rec-tile');
        li.appendChild(picture(it, 'photo'));
        li.appendChild(el('b', null, it.title));
        list.appendChild(li);
      });
    } else if (g.display === 'chip') {
      list = el('div', 'rec-chips');
      g.items.forEach(function (it) { list.appendChild(el('span', 'rec-chip', '#' + it.title)); });
    } else {
      list = el('ol', 'rec-list list-' + g.display);   // .tip 등 다른 클래스와 겹치지 않게 접두어
      g.items.forEach(function (it) {
        var li = el('li');
        if (g.display === 'rank') {
          li.appendChild(el('span', 'rec-rank', it.rank));
          li.appendChild(picture(it, 'poster'));
        }
        if (g.display === 'check') li.appendChild(el('span', 'rec-check', '☐'));
        if (g.display === 'prompt' && 'image' in it) li.appendChild(picture(it, 'thumb'));
        var txt = el('div', 'rec-text');
        txt.appendChild(el('b', null, it.title));
        if (it.desc) txt.appendChild(el('small', null, it.desc));
        if (it.prompt) {
          txt.appendChild(el('p', 'rec-prompt', it.prompt));
          txt.appendChild(copyButton(it.prompt));
        }
        li.appendChild(txt);
        list.appendChild(li);
      });
    }
    body.appendChild(list);
  }

  function load(sid) {
    if (cache[sid]) { render(cache[sid]); return; }
    showMessage('추천을 불러오는 중이에요…', false, true);
    fetch('/api/subscriptions/' + sid + '/recommendations',
          { headers: { Accept: 'application/json' }, credentials: 'same-origin' })
      .then(function (r) {
        if (r.status === 401) throw new Error('로그인이 필요해요. 다시 로그인해 주세요.');
        if (r.status === 404) throw new Error('구독을 찾을 수 없어요. 새로고침해 주세요.');
        if (!r.ok) throw new Error('서버 오류가 났어요. (' + r.status + ')');
        return r.json();
      })
      .then(function (g) {
        if (sid !== currentSid) return;          // 그사이 다른 구독을 열었으면 무시
        if (!g.error) cache[sid] = g;
        render(g);
      })
      .catch(function (e) { if (sid === currentSid) showMessage(e.message || '추천을 불러오지 못했어요.', true); });
  }

  document.querySelectorAll('.rec-card-btn').forEach(function (btn) {
    btn.addEventListener('click', function () {
      opener = btn;
      currentSid = btn.dataset.sid;
      nameEl.textContent = '✨ ' + btn.dataset.name + ' 추천';
      metaEl.textContent = '';
      dialog.showModal();
      load(currentSid);
    });
  });
  document.getElementById('rec-close').addEventListener('click', function () { dialog.close(); });
  // 바깥(어두운 배경)을 누르면 닫기. Esc 는 <dialog> 가 기본으로 처리
  dialog.addEventListener('click', function (e) { if (e.target === dialog) dialog.close(); });
  dialog.addEventListener('close', function () { if (opener) opener.focus(); });
})();
