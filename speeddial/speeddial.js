async function loadFavorites() {
  const grid = document.getElementById('grid');
  const count = document.getElementById('count');
  try {
    const res = await fetch('/api/favorites');
    const data = await res.json();
    const items = Array.isArray(data.items) ? data.items : [];
    count.textContent = `${items.length} items`;
    if (!items.length) {
      grid.innerHTML = '<div class="empty">No favorites yet. Add favorites in the browser, then open Speed Dial.</div>';
      return;
    }
    grid.innerHTML = '';
    for (const item of items) {
      const url = item.url || '';
      const title = item.title || url;
      let favicon = '';
      try { favicon = 'https://www.google.com/s2/favicons?domain=' + encodeURIComponent(new URL(url).hostname) + '&sz=64'; } catch {}
      const thumb = item.thumb || '';
      const a = document.createElement('a');
      a.className = 'card';
      a.href = url;
      a.dataset.url = url;
      a.innerHTML = `
        <div class="thumb">
          ${thumb ? `<img class="shot" src="${thumb}" alt="" onerror="this.style.display='none'; this.nextElementSibling.style.display='flex';">` : ``}
          <img class="icon" src="${favicon}" alt="" style="${thumb ? 'display:none' : 'display:block'}" onerror="this.style.display='none'">
        </div>
        <div class="info">
          <div class="title"></div>
          <div class="url"></div>
        </div>`;
      a.querySelector('.title').textContent = title;
      a.querySelector('.url').textContent = url;
      grid.appendChild(a);
    }
  } catch (e) {
    grid.innerHTML = '<div class="empty">Failed to load favorites.</div>';
    count.textContent = '0 items';
  }
}

function pollGamepad() {
  const pads = navigator.getGamepads ? navigator.getGamepads() : [];
  for (const gp of pads) {
    if (!gp) continue;
    if (gp.buttons?.[6]?.pressed) window.scrollBy({ top: -20, behavior: 'auto' }); // L2
    if (gp.buttons?.[7]?.pressed) window.scrollBy({ top: 20, behavior: 'auto' });  // R2
    if (gp.buttons?.[4]?.pressed) window.scrollBy({ top: -20, behavior: 'auto' }); // L1
    if (gp.buttons?.[5]?.pressed) window.scrollBy({ top: 20, behavior: 'auto' });  // R1
  }
  requestAnimationFrame(pollGamepad);
}

window.addEventListener('keydown', (e) => {
  if (e.key === 'PageUp') { e.preventDefault(); window.scrollBy({ top: -300, behavior: 'smooth' }); }
  if (e.key === 'PageDown') { e.preventDefault(); window.scrollBy({ top: 300, behavior: 'smooth' }); }
});

const menu = document.createElement('div');
menu.className = 'ctx-menu';
menu.innerHTML = '<button class="ctx-item" id="ctx-refresh">Grab new screenshot</button>';
document.body.appendChild(menu);
let menuUrl = null;
let menuCard = null;

function hideMenu() { menu.style.display = 'none'; menuUrl = null; menuCard = null; }
document.addEventListener('click', hideMenu);
document.addEventListener('scroll', hideMenu, true);

document.getElementById('grid').addEventListener('contextmenu', (e) => {
  const card = e.target.closest('.card');
  if (!card) return;
  e.preventDefault();
  menuUrl = card.dataset.url;
  menuCard = card;
  menu.style.left = e.pageX + 'px';
  menu.style.top = e.pageY + 'px';
  menu.style.display = 'block';
});

document.getElementById('ctx-refresh').addEventListener('click', async (e) => {
  e.stopPropagation();
  const url = menuUrl;
  const card = menuCard;
  hideMenu();
  if (!url || !card) return;
  const thumbEl = card.querySelector('.thumb');
  thumbEl.style.opacity = '0.5';
  try {
    const res = await fetch('/api/refresh_thumbnail?url=' + encodeURIComponent(url));
    const data = await res.json();
    if (data && data.success && data.thumb) {
      let shot = card.querySelector('.shot');
      const icon = card.querySelector('.icon');
      if (!shot) {
        shot = document.createElement('img');
        shot.className = 'shot';
        shot.alt = '';
        thumbEl.prepend(shot);
      }
      shot.style.display = 'block';
      if (icon) icon.style.display = 'none';
      shot.src = data.thumb + '?t=' + Date.now();
    } else {
      alert('Screenshot failed: ' + ((data && data.error) || 'unknown error'));
    }
  } catch (err) {
    alert('Screenshot failed');
  } finally {
    thumbEl.style.opacity = '';
  }
});

loadFavorites();
requestAnimationFrame(pollGamepad);
