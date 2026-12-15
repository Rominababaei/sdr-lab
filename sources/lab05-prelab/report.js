(() => {
  const links = [...document.querySelectorAll('#section-links a')];
  const sections = links.map(link => document.getElementById(link.hash.slice(1)));
  function updateOutline() {
    const bottom = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2;
    const index = bottom ? links.length - 1 : sections.findLastIndex(s => s.getBoundingClientRect().top <= 120);
    links.forEach((link, i) => {
      if (index === i) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    });
  }
  document.getElementById('print-task').addEventListener('click', () => window.print());
  window.addEventListener('scroll', updateOutline, { passive: true });
  window.addEventListener('resize', updateOutline);
  updateOutline();
})();
