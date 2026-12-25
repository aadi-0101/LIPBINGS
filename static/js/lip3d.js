(() => {
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // Product cards lean towards the pointer.
  if (!calm && matchMedia('(hover: hover)').matches) {
    document.querySelectorAll('.tilt').forEach(card => {
      card.addEventListener('pointermove', e => {
        const r = card.getBoundingClientRect();
        const x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5;
        card.style.transform = `perspective(700px) rotateY(${x * 10}deg) rotateX(${-y * 10}deg)`;
      });
      card.addEventListener('pointerleave', () => card.style.transform = '');
    });
  }

  // Every click presses the control in 3D.
  document.addEventListener('click', e => {
    const el = e.target.closest('a, button, summary');
    if (!el || calm) return;
    el.classList.remove('pressed');
    void el.offsetWidth;
    el.classList.add('pressed');
  });

  // Cards and images unfold as they scroll into view.
  if (!calm) {
    const seen = new IntersectionObserver(items => items.forEach(i => {
      if (!i.isIntersecting) return;
      i.target.classList.remove('reveal-wait');
      seen.unobserve(i.target);
    }));
    document.querySelectorAll('.tilt, .reveal').forEach(el => {
      el.classList.add('reveal', 'reveal-wait');
      seen.observe(el);
    });
  }

  // Wishlist, stored on this device.
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem('wish')) || {}; } catch {}
  document.querySelectorAll('[data-wish]').forEach(btn => {
    btn.setAttribute('aria-pressed', btn.dataset.url in saved);
    btn.addEventListener('click', () => {
      const url = btn.dataset.url;
      url in saved ? delete saved[url] : saved[url] = btn.dataset.wish;
      btn.setAttribute('aria-pressed', url in saved);
      try { localStorage.setItem('wish', JSON.stringify(saved)); } catch {}
    });
  });
  const list = document.getElementById('wishlist');
  if (list) Object.entries(saved).forEach(([url, name]) => {
    const a = Object.assign(document.createElement('a'), { href: url, textContent: name, className: 'underline' });
    list.appendChild(document.createElement('li')).appendChild(a);
  });

  // Hero slider: each slide swings in.
  const slides = document.querySelectorAll('.slide');
  if (!slides.length) return;
  let current = 0;
  const go = step => {
    slides[current].classList.remove('on');
    slides[current].classList.add('off');
    current = (current + step + slides.length) % slides.length;
    slides[current].classList.remove('off');
    slides[current].classList.add('on');
  };
  document.querySelectorAll('[data-step]').forEach(b => b.addEventListener('click', () => go(Number(b.dataset.step))));
  if (!calm) setInterval(() => go(1), 5000);
})();

document.addEventListener('submit', e => {
  const form = e.target;
  if (form.dataset.confirm && !window.confirm(form.dataset.confirm)) return e.preventDefault();
  if ('once' in form.dataset) form.querySelector('[type=submit]').disabled = true;
});
document.addEventListener('click', e => {
  const thumb = e.target.closest('[data-thumb]');
  if (thumb) document.getElementById('main-img').src = thumb.dataset.src;
});

// Eye button on every password field.
document.querySelectorAll('input[type=password]').forEach(input => {
  const wrap = document.createElement('span');
  wrap.className = 'pw-wrap';
  input.before(wrap);
  const eye = document.createElement('button');
  eye.type = 'button';
  eye.className = 'pw-eye';
  eye.textContent = '👁';
  eye.setAttribute('aria-label', 'Show password');
  eye.addEventListener('click', () => {
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    eye.textContent = show ? '🙈' : '👁';
    eye.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
  });
  wrap.append(input, eye);
});
