(() => {
  const links = [...document.querySelectorAll('.outline-card a')];
  const sections = links.map(link => document.getElementById(link.hash.slice(1)));
  const outline = document.querySelector('.outline');
  let active = -1;
  function updateOutline() {
    const bottom = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2;
    const index = bottom ? links.length - 1 : sections.findLastIndex(s => s.getBoundingClientRect().top <= 120);
    if (index === active) return;
    links[active]?.removeAttribute('aria-current');
    active = index;
    const link = links[active];
    if (!link) return;
    link.setAttribute('aria-current', 'location');
    if (outline.scrollHeight > outline.clientHeight) {
      const rect = link.getBoundingClientRect();
      const bounds = outline.getBoundingClientRect();
      if (rect.bottom > bounds.bottom) outline.scrollTop += rect.bottom - bounds.bottom + 6;
      if (rect.top < bounds.top) outline.scrollTop += rect.top - bounds.top - 6;
    }
  }
  for (const button of document.querySelectorAll('[data-print-task]')) {
    button.addEventListener('click', () => {
      document.body.dataset.printTask = button.dataset.printTask;
      window.print();
    });
  }
  window.addEventListener('afterprint', () => { delete document.body.dataset.printTask; });
  window.addEventListener('scroll', updateOutline, { passive: true });
  window.addEventListener('resize', updateOutline);
  window.addEventListener('pageshow', updateOutline);
  updateOutline();
})();
