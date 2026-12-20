(() => {
  const part = document.querySelector('.part-1');
  const $ = id => document.getElementById(id.startsWith('p1-') ? id : 'p1-'+id);
  const links = Array.from(part.querySelectorAll('.outline-card a'));
  const sections = links.map(a => $(a.hash.slice(1)));
  const outline = part.querySelector('.outline');
  let active;
  function showSection() {
    const bottom = window.scrollY + innerHeight >= document.documentElement.scrollHeight - 3;
    const i = bottom ? links.length - 1 : sections.reduce((i, s, j) => s.getBoundingClientRect().top <= 114 ? j : i, -1);
    if (active === links[i]) return;
    active?.removeAttribute('aria-current');
    active = links[i];
    if (!active) return;
    active.setAttribute('aria-current', 'location');
    const box = outline.getBoundingClientRect(), item = active.getBoundingClientRect();
    if (item.top < box.top) outline.scrollTop += item.top - box.top - 8;
    if (item.bottom > box.bottom) outline.scrollTop += item.bottom - box.bottom + 8;
  }
  ['scroll','resize','pageshow'].forEach(event => window.addEventListener(event,showSection,{passive:true}));
  showSection();

  const slider = $('noise');
  function estimate() {
    const delta = Number(slider.value);
    const signalAndNoise = -69.928299, noise = -74.663551 + delta;
    const cnr = 10 * Math.log10(10 ** ((signalAndNoise-noise)/10) - 1);
    $('delta').value = (delta > 0 ? '+' : '') + delta.toFixed(1) + ' dB';
    $('result').value = cnr.toFixed(2) + ' dB';
    slider.setAttribute('aria-valuetext', $('delta').value);
  }
  slider.oninput = estimate;
  $('reset').onclick = () => { slider.value = 0; estimate(); };
  estimate();
  slider.closest('.sim').hidden = false;

  const dialog = $('viewer'), photo = $('v-photo'), holder = photo.parentElement;
  const figures = [...part.querySelectorAll('.figure-media')];
  let index = 0;
  if (!dialog.showModal) return;
  function zoom(full) {
    dialog.classList.toggle('actual', full);
    $('v-zoom').textContent = full ? 'متناسب با صفحه' : 'اندازهٔ اصلی';
    holder.scrollTo(0,0);
  }
  function view(n) {
    index = (n + figures.length) % figures.length;
    const figure = figures[index], img = figure.querySelector('img');
    photo.alt = img.alt;
    photo.src = img.src;
    $('v-save').href = img.src;
    $('v-title').textContent = 'شکل ' + (index + 1).toLocaleString('fa-IR');
    $('v-cap').replaceChildren(figure.nextElementSibling.cloneNode(true));
    $('v-cap').querySelector('strong').remove();
    zoom(false);
    if (!dialog.open) dialog.showModal();
  }
  figures.forEach((f,i) => f.addEventListener('click', e => {
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    view(i);
  }));
  $('v-next').onclick = () => view(index+1);
  $('v-prev').onclick = () => view(index-1);
  $('v-close').onclick = () => dialog.close();
  $('v-zoom').onclick = () => zoom(!dialog.classList.contains('actual'));
  dialog.onkeydown = e => {
    if (dialog.classList.contains('actual')) return;
    if (e.key === 'ArrowLeft') view(index+1);
    if (e.key === 'ArrowRight') view(index-1);
  };
  dialog.onclick = e => { if (e.target === dialog) dialog.close(); };
})();

// Break long calculations at equality signs on narrow screens.
(() => {
  const equations = [...document.querySelectorAll('.part-1 .equation math')];
  const saved = equations.map(eq => eq.cloneNode(true));
  const namespace = 'http://www.w3.org/1998/Math/MathML';
  const make = tag => document.createElementNS(namespace, tag);
  function stackTerms() {
    equations.forEach((eq, i) => {
      const clone = saved[i].cloneNode(true);
      eq.replaceWith(clone);
      equations[i] = clone;
      const frame = clone.parentElement;
      const width = frame.clientWidth - 10;
      if (clone.getBoundingClientRect().width <= width) return;
      const rows = [...clone.querySelectorAll('mtr')];
      if (i <= 1) {
        for (const row of rows) {
          const rhs = row.lastElementChild;
          const items = [...rhs.children];
          const split = items.findIndex((e,j) => j>0 && ['=','≃'].includes(e.textContent));
          if (split < 1) continue;
          const next = make('mtr'), right = make('mtd');
          right.style.textAlign = 'left';
          right.append(...items.slice(split));
          next.append(make('mtd'),right);
          row.after(next);
        }
      } else {
        const container = clone.querySelector('semantics');
        const table = make('mtable');
        function line(elements) {
          const tr=make('mtr'),cell=make('mtd');
          cell.append(...elements);
          tr.append(cell);
          table.append(tr);
        }
        if (rows.length) {
          for (const row of rows) for (const side of [...row.children]) line([...side.children]);
        } else {
          const items = [...container.firstElementChild.children];
          const split = items.findIndex(c=>c.localName==='mspace' && parseFloat(c.getAttribute('width'))>=1);
          if (split<=0) return;
          line(items.slice(0,split));
          line(items.slice(split+1));
        }
        container.firstElementChild.replaceWith(table);
      }
      const used = clone.getBoundingClientRect().width;
      if (used > width) clone.style.fontSize = Math.max(.85,width/used-.01)+'em';
    });
  }
  document.fonts.ready.then(stackTerms);
  window.addEventListener('resize',stackTerms);
})();

(() => {
  const part = document.querySelector('.part-2');
  const $ = id => document.getElementById(id.startsWith('p2-') ? id : 'p2-'+id);
  const links = Array.from(part.querySelectorAll('.outline-card a'));
  const sections = links.map(a => $(a.hash.slice(1)));
  const outline = part.querySelector('.outline');
  let active;
  function showSection() {
    const bottom = window.scrollY + innerHeight >= document.documentElement.scrollHeight - 3;
    const i = bottom ? links.length - 1 : sections.reduce((i, s, j) => s.getBoundingClientRect().top <= 114 ? j : i, -1);
    if (active === links[i]) return;
    active?.removeAttribute('aria-current');
    active = links[i];
    if (!active) return;
    active.setAttribute('aria-current', 'location');
    const box = outline.getBoundingClientRect(), item = active.getBoundingClientRect();
    if (item.top < box.top) outline.scrollTop += item.top - box.top - 8;
    if (item.bottom > box.bottom) outline.scrollTop += item.bottom - box.bottom + 8;
  }
  ['scroll','resize','pageshow'].forEach(event => window.addEventListener(event,showSection,{passive:true}));
  showSection();

  const slider = $('noise');
  function estimate() {
    const delta = Number(slider.value);
    const signalAndNoise = -69.928299, noise = -74.663551 + delta;
    const cnr = 10 * Math.log10(10 ** ((signalAndNoise-noise)/10) - 1);
    $('delta').value = (delta > 0 ? '+' : '') + delta.toFixed(1) + ' dB';
    $('result').value = cnr.toFixed(2) + ' dB';
    slider.setAttribute('aria-valuetext', $('delta').value);
  }
  if (slider) {
  slider.oninput = estimate;
  $('reset').onclick = () => { slider.value = 0; estimate(); };
  estimate();
  slider.closest('.sim').hidden = false;
  }

  const dialog = $('viewer'), photo = $('v-photo'), holder = photo.parentElement;
  const figures = [...part.querySelectorAll('.figure-media')];
  let index = 0;
  if (!dialog.showModal) return;
  function zoom(full) {
    dialog.classList.toggle('actual', full);
    $('v-zoom').textContent = full ? 'متناسب با صفحه' : 'اندازهٔ اصلی';
    holder.scrollTo(0,0);
  }
  function view(n) {
    index = (n + figures.length) % figures.length;
    const figure = figures[index], img = figure.querySelector('img');
    photo.alt = img.alt;
    photo.src = img.src;
    $('v-save').href = img.src;
    $('v-title').textContent = 'شکل ' + (index + 1).toLocaleString('fa-IR');
    $('v-cap').replaceChildren(figure.nextElementSibling.cloneNode(true));
    $('v-cap').querySelector('strong').remove();
    zoom(false);
    if (!dialog.open) dialog.showModal();
  }
  figures.forEach((f,i) => f.addEventListener('click', e => {
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    view(i);
  }));
  $('v-next').onclick = () => view(index+1);
  $('v-prev').onclick = () => view(index-1);
  $('v-close').onclick = () => dialog.close();
  $('v-zoom').onclick = () => zoom(!dialog.classList.contains('actual'));
  dialog.onkeydown = e => {
    if (dialog.classList.contains('actual')) return;
    if (e.key === 'ArrowLeft') view(index+1);
    if (e.key === 'ArrowRight') view(index-1);
  };
  dialog.onclick = e => { if (e.target === dialog) dialog.close(); };
})();


(() => {
  const part = document.querySelector('.part-3');
  const $ = id => document.getElementById(id.startsWith('p3-') ? id : 'p3-'+id);
  const links = Array.from(part.querySelectorAll('.outline-card a'));
  const sections = links.map(a => $(a.hash.slice(1)));
  const outline = part.querySelector('.outline');
  let active;
  function showSection() {
    const bottom = window.scrollY + innerHeight >= document.documentElement.scrollHeight - 3;
    const i = bottom ? links.length - 1 : sections.reduce((i, s, j) => s.getBoundingClientRect().top <= 114 ? j : i, -1);
    if (active === links[i]) return;
    active?.removeAttribute('aria-current');
    active = links[i];
    if (!active) return;
    active.setAttribute('aria-current', 'location');
    const box = outline.getBoundingClientRect(), item = active.getBoundingClientRect();
    if (item.top < box.top) outline.scrollTop += item.top - box.top - 8;
    if (item.bottom > box.bottom) outline.scrollTop += item.bottom - box.bottom + 8;
  }
  ['scroll','resize','pageshow'].forEach(event => window.addEventListener(event,showSection,{passive:true}));
  showSection();

  const slider = $('noise');
  function estimate() {
    const delta = Number(slider.value);
    const signalAndNoise = -69.928299, noise = -74.663551 + delta;
    const cnr = 10 * Math.log10(10 ** ((signalAndNoise-noise)/10) - 1);
    $('delta').value = (delta > 0 ? '+' : '') + delta.toFixed(1) + ' dB';
    $('result').value = cnr.toFixed(2) + ' dB';
    slider.setAttribute('aria-valuetext', $('delta').value);
  }
  if (slider) {
  slider.oninput = estimate;
  $('reset').onclick = () => { slider.value = 0; estimate(); };
  estimate();
  slider.closest('.sim').hidden = false;
  }

  const dialog = $('viewer'), photo = $('v-photo'), holder = photo.parentElement;
  const figures = [...part.querySelectorAll('.figure-media')];
  let index = 0;
  if (!dialog.showModal) return;
  function zoom(full) {
    dialog.classList.toggle('actual', full);
    $('v-zoom').textContent = full ? 'متناسب با صفحه' : 'اندازهٔ اصلی';
    holder.scrollTo(0,0);
  }
  function view(n) {
    index = (n + figures.length) % figures.length;
    const figure = figures[index], img = figure.querySelector('img');
    photo.alt = img.alt;
    photo.src = img.src;
    $('v-save').href = img.src;
    $('v-title').textContent = 'شکل ' + (index + 1).toLocaleString('fa-IR');
    $('v-cap').replaceChildren(figure.nextElementSibling.cloneNode(true));
    $('v-cap').querySelector('strong').remove();
    zoom(false);
    if (!dialog.open) dialog.showModal();
  }
  figures.forEach((f,i) => f.addEventListener('click', e => {
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    view(i);
  }));
  $('v-next').onclick = () => view(index+1);
  $('v-prev').onclick = () => view(index-1);
  $('v-close').onclick = () => dialog.close();
  $('v-zoom').onclick = () => zoom(!dialog.classList.contains('actual'));
  dialog.onkeydown = e => {
    if (dialog.classList.contains('actual')) return;
    if (e.key === 'ArrowLeft') view(index+1);
    if (e.key === 'ArrowRight') view(index-1);
  };
  dialog.onclick = e => { if (e.target === dialog) dialog.close(); };
})();


(() => {
  const part = document.querySelector('.supplementary');
  const $ = id => document.getElementById(id.startsWith('supp-') ? id : 'supp-'+id);
  const links = Array.from(part.querySelectorAll('.outline-card a'));
  const sections = links.map(a => $(a.hash.slice(1)));
  const outline = part.querySelector('.outline');
  let active;
  function showSection() {
    const bottom = window.scrollY + innerHeight >= document.documentElement.scrollHeight - 3;
    const i = bottom ? links.length - 1 : sections.reduce((i, s, j) => s.getBoundingClientRect().top <= 114 ? j : i, -1);
    if (active === links[i]) return;
    active?.removeAttribute('aria-current');
    active = links[i];
    if (!active) return;
    active.setAttribute('aria-current', 'location');
    const box = outline.getBoundingClientRect(), item = active.getBoundingClientRect();
    if (item.top < box.top) outline.scrollTop += item.top - box.top - 8;
    if (item.bottom > box.bottom) outline.scrollTop += item.bottom - box.bottom + 8;
  }
  ['scroll','resize','pageshow'].forEach(event => window.addEventListener(event,showSection,{passive:true}));
  showSection();

  const slider = $('noise');
  function estimate() {
    const delta = Number(slider.value);
    const signalAndNoise = -69.928299, noise = -74.663551 + delta;
    const cnr = 10 * Math.log10(10 ** ((signalAndNoise-noise)/10) - 1);
    $('delta').value = (delta > 0 ? '+' : '') + delta.toFixed(1) + ' dB';
    $('result').value = cnr.toFixed(2) + ' dB';
    slider.setAttribute('aria-valuetext', $('delta').value);
  }
  if (slider) {
  slider.oninput = estimate;
  $('reset').onclick = () => { slider.value = 0; estimate(); };
  estimate();
  slider.closest('.sim').hidden = false;
  }

  const dialog = $('viewer'), photo = $('v-photo'), holder = photo.parentElement;
  const figures = [...part.querySelectorAll('.figure-media')];
  let index = 0;
  if (!dialog.showModal) return;
  function zoom(full) {
    dialog.classList.toggle('actual', full);
    $('v-zoom').textContent = full ? 'متناسب با صفحه' : 'اندازهٔ اصلی';
    holder.scrollTo(0,0);
  }
  function view(n) {
    index = (n + figures.length) % figures.length;
    const figure = figures[index], img = figure.querySelector('img');
    photo.alt = img.alt;
    photo.src = img.src;
    $('v-save').href = img.src;
    $('v-title').textContent = 'شکل ' + (index + 1).toLocaleString('fa-IR');
    $('v-cap').replaceChildren(figure.nextElementSibling.cloneNode(true));
    $('v-cap').querySelector('strong').remove();
    zoom(false);
    if (!dialog.open) dialog.showModal();
  }
  figures.forEach((f,i) => f.addEventListener('click', e => {
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    view(i);
  }));
  $('v-next').onclick = () => view(index+1);
  $('v-prev').onclick = () => view(index-1);
  $('v-close').onclick = () => dialog.close();
  $('v-zoom').onclick = () => zoom(!dialog.classList.contains('actual'));
  dialog.onkeydown = e => {
    if (dialog.classList.contains('actual')) return;
    if (e.key === 'ArrowLeft') view(index+1);
    if (e.key === 'ArrowRight') view(index-1);
  };
  dialog.onclick = e => { if (e.target === dialog) dialog.close(); };
})();

