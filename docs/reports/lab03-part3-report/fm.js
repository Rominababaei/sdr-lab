(() => {
  const $ = id => document.getElementById(id);
  const links = Array.from(document.querySelectorAll('.outline-card a'));
  const sections = links.map(a => $(a.hash.slice(1)));
  const outline = document.querySelector('.outline');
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
  const figures = [...document.querySelectorAll('.figure-media')];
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

