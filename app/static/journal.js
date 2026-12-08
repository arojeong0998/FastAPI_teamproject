// 구독 일지 '새 기록 쓰기' 팝업: 드롭다운으로 타입을 고르면 같은 팝업 안에서 양식이 바뀐다.
(function () {
  var dialog = document.getElementById('write-dialog');
  if (!dialog || !dialog.showModal) return;
  var form = dialog.querySelector('form');
  var select = document.getElementById('write-type');
  var service = document.getElementById('write-service');
  var kindEl = document.getElementById('write-kind');
  var editing = dialog.dataset.edit === '1';
  var opener = null;
  var listId = service.getAttribute('list');
  var combo = makeCombo();

  // 고른 타입의 양식만 보이고 제출되게 (나머지 fieldset 은 hidden + disabled)
  // reset: 타입이 바뀌면 서비스 칸을 비운다 (이전 타입의 서비스가 남지 않게). 수정·오류 화면의 첫 표시는 값 유지.
  function showType(type, reset) {
    var opt = select.querySelector('option[value="' + type + '"]') || select.options[0];
    if (reset && 'svc-' + opt.value !== listId) service.value = '';
    select.value = opt.value;
    dialog.querySelectorAll('.kind-fields').forEach(function (fs) {
      var on = fs.dataset.kind === opt.dataset.kind;
      fs.hidden = !on; fs.disabled = !on;
    });
    kindEl.textContent = opt.dataset.label;
    listId = 'svc-' + opt.value;   // 서비스 추천 목록도 타입에 맞게
    combo.close();
  }

  function open(type, from) {
    opener = from || null;
    if (type && !editing) showType(type, true);
    dialog.showModal();
    service.focus();
  }

  function close() { dialog.close(); }

  // ---------- 서비스 콤보박스 ----------
  // 브라우저 기본 datalist 는 칸에 값이 있으면 그 값으로 목록을 걸러서, 한 번 고른 뒤엔 다른 서비스를 다시 고를 수 없다.
  // 그래서 datalist 는 데이터로만 쓰고 목록은 직접 그린다: ▾ 버튼·↓ 키는 항상 전체 목록, 글자를 치면 그 글자가 든 것만.
  function makeCombo() {
    var toggle = document.getElementById('svc-toggle');
    var box = document.getElementById('svc-listbox');
    var active = -1;
    service.removeAttribute('list');
    toggle.hidden = false;

    function names() {
      var dl = document.getElementById(listId);
      return dl ? Array.prototype.map.call(dl.options, function (o) { return o.value; }) : [];
    }
    function isOpen() { return !box.hidden; }
    function items() { return box.querySelectorAll('li[role=option]'); }
    function setActive(i) {
      var li = items();
      if (!li.length) return;
      active = (i + li.length) % li.length;
      li.forEach(function (x, k) { x.classList.toggle('on', k === active); });
      service.setAttribute('aria-activedescendant', li[active].id);
      li[active].scrollIntoView({ block: 'nearest' });
    }
    function show(filter) {
      var q = (filter || '').trim().toLowerCase();
      var all = names();
      var list = q ? all.filter(function (n) { return n.toLowerCase().indexOf(q) !== -1; }) : all;
      box.innerHTML = '';
      list.forEach(function (n, k) {
        var li = document.createElement('li');
        li.id = 'svc-opt-' + k; li.setAttribute('role', 'option'); li.textContent = n;
        li.setAttribute('aria-selected', n === service.value ? 'true' : 'false');
        li.addEventListener('mousedown', function (e) { e.preventDefault(); pick(n); });   // 칸의 포커스를 잃지 않게
        box.appendChild(li);
      });
      if (!list.length) {
        var empty = document.createElement('li');
        empty.className = 'combo-empty'; empty.textContent = q ? '목록에 없어요. 입력한 이름 그대로 저장돼요.' : '추천 목록이 없어요. 직접 입력해 주세요.';
        box.appendChild(empty);
      }
      active = -1; service.removeAttribute('aria-activedescendant');
      box.hidden = false; service.setAttribute('aria-expanded', 'true'); toggle.setAttribute('aria-pressed', 'true');
      var sel = list.indexOf(service.value);
      if (sel !== -1) setActive(sel);
    }
    function close() {
      box.hidden = true; active = -1;
      service.setAttribute('aria-expanded', 'false'); toggle.setAttribute('aria-pressed', 'false');
      service.removeAttribute('aria-activedescendant');
    }
    function pick(n) { service.value = n; close(); service.focus(); }

    toggle.addEventListener('mousedown', function (e) { e.preventDefault(); });
    toggle.addEventListener('click', function () {
      if (isOpen()) close(); else show('');   // 값이 있어도 전체 목록
      service.focus();
    });
    service.addEventListener('input', function () { show(service.value); });
    service.addEventListener('blur', close);
    service.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (!isOpen()) { show(''); return; }
        setActive(active + (e.key === 'ArrowDown' ? 1 : -1));
      } else if (e.key === 'Enter' && isOpen() && active !== -1) {
        e.preventDefault(); pick(items()[active].textContent);
      } else if (e.key === 'Escape' && isOpen()) {
        e.preventDefault(); e.stopPropagation(); close();   // 목록만 닫고 팝업은 그대로
      }
    });
    return { close: close };
  }

  // listId 는 아직 바꾸기 전 타입이라, 다른 타입을 고르면 서비스 칸이 비워진다
  select.addEventListener('change', function () { showType(select.value, true); });

  // 새 기록 쓰기 버튼, 빈 탭의 '○○ 기록 쓰기' 링크 → 팝업 (지금 탭이 기본 타입)
  document.getElementById('write-open').addEventListener('click', function (e) {
    open(select.dataset.default, e.currentTarget);
  });
  document.querySelectorAll('[data-write]').forEach(function (a) {
    a.addEventListener('click', function (e) { e.preventDefault(); open(a.dataset.write, a); });
  });

  // 닫기: ✕·취소 버튼, Esc(dialog 기본 동작), 바깥(배경) 클릭
  dialog.querySelectorAll('[data-close]').forEach(function (b) { b.addEventListener('click', close); });
  dialog.addEventListener('click', function (e) { if (e.target === dialog) close(); });
  dialog.addEventListener('close', function () {
    if (editing || dialog.dataset.open === '1') {
      // 수정·오류 화면은 주소가 /journal/{id}/edit 등이라, 닫으면 보던 탭 목록으로 돌아간다
      location.replace(dialog.dataset.back);
      return;
    }
    if (opener && opener.focus) opener.focus();
  });

  // 서버가 열린 상태로 그린 경우(입력 오류 400, 수정, ?write=타입)
  if (dialog.dataset.open === '1') open(null);
})();
