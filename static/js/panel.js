'use strict';

// Loaded only by the demo preview. Embedded browsers may block both cookies and popups.
// Keep the short-lived panel grant in this document only, never in URLs or web storage.
(() => {
  if (window.self === window.top) return;
  const {start, login} = document.currentScript.dataset;
  const options = {mode: 'same-origin', credentials: 'omit', cache: 'no-store', redirect: 'error'};
  let access = null;
  let busy = false;

  function local(path) {
    const url = new URL(path, window.location.href);
    if (url.origin !== window.location.origin || !['http:', 'https:'].includes(url.protocol)) {
      throw new Error('Tujuan tidak valid.');
    }
    return url;
  }

  function configureLogin() {
    const remember = document.querySelector('#login-form-panel .check');
    if (remember) {
      const hint = document.createElement('span');
      hint.className = 'small muted';
      hint.textContent = 'Sesi demo sementara';
      remember.replaceWith(hint);
    }
  }

  function notify(message) {
    const box = document.createElement('div');
    box.className = 'toasts';
    const alert = document.createElement('div');
    alert.className = 'toast error';
    alert.setAttribute('role', 'alert');
    alert.textContent = message;
    box.append(alert);
    document.body.prepend(box);
    setTimeout(() => box.remove(), 5000);
  }

  async function renderPage(html, url, replace) {
    const page = new DOMParser().parseFromString(html, 'text/html');
    if (!page.querySelector('main')) throw new Error('Halaman tidak lengkap.');
    // Reuse the original scripts. Only install stylesheets for the newly rendered view.
    page.querySelectorAll('script').forEach(script => script.remove());
    const styles = [...document.querySelectorAll('link[rel=stylesheet]')];
    const needed = [...page.querySelectorAll('link[rel=stylesheet]')].map(link => link.href);
    await Promise.all(needed.filter(href => !styles.some(link => link.href === href)).map(href =>
      new Promise((resolve, reject) => {
        const link = document.createElement('link');
        link.rel = 'stylesheet';
        link.onload = resolve;
        link.onerror = reject;
        link.href = local(href).href;
        document.head.append(link);
      })
    ));
    styles.filter(link => !needed.includes(link.href)).forEach(link => link.remove());
    if (replace || url.href === window.location.href) history.replaceState(null, '', url);
    else history.pushState(null, '', url);
    document.title = page.title;
    document.body.replaceWith(page.body);
    configureLogin();
    document.dispatchEvent(new Event('siakad:render'));
    document.querySelector('#content')?.focus({preventScroll: true});
    window.scrollTo(0, 0);
    if (url.hash) document.getElementById(url.hash.slice(1))?.scrollIntoView();
  }

  async function download(response) {
    const blob = URL.createObjectURL(await response.blob());
    const link = document.createElement('a');
    const name = response.headers.get('Content-Disposition')?.match(/Rapor-\d+-\d+\.pdf/);
    link.href = blob;
    link.download = name?.[0] || 'Rapor.pdf';
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(blob), 30000);
  }

  async function navigate(url, body = null, replace = false) {
    if (busy) return;
    busy = true;
    try {
      if (!access) {
        if (!body) return window.location.replace(login);
        const init = await fetch(start, options);
        if (!init.ok) throw new Error('Sesi tidak tersedia.');
        const grant = await init.json();
        access = grant.access;
        body.set('csrfmiddlewaretoken', grant.csrf);
        replace = true;
      }
      for (let n = 0; n < 5; n++) {
        const response = await fetch(url, {
          ...options, method: body ? 'POST' : 'GET', body,
          headers: {'X-Siakad-Panel': access},
        });
        if (response.status === 401) return window.location.replace(login);
        const type = response.headers.get('Content-Type') || '';
        if (type.includes('application/json')) {
          const result = await response.json();
          if ('access' in result) access = result.access;
          if (!access) return window.location.replace(login);
          if (!result.redirect) throw new Error('Tujuan tidak tersedia.');
          url = local(result.redirect);
          body = null;
          continue;
        }
        if (type.includes('application/pdf')) return await download(response);
        if (!type.includes('text/html')) throw new Error('Respons tidak valid.');
        return await renderPage(await response.text(), url, replace);
      }
      throw new Error('Terlalu banyak pengalihan.');
    } catch {
      if (document.getElementById('login-form-panel')) access = null;
      notify('Halaman belum dapat dimuat. Coba lagi di panel ini.');
    } finally {
      busy = false;
      document.querySelectorAll('form[aria-busy]').forEach(form => form.removeAttribute('aria-busy'));
      document.querySelectorAll('.loading').forEach(button => button.classList.remove('loading'));
    }
  }

  document.addEventListener('submit', event => {
    if (event.defaultPrevented) return;
    event.preventDefault();
    const form = event.target;
    // The profile forms have an input named "action", which shadows form.action.
    const url = local(form.getAttribute('action') || window.location.href);
    const data = new URLSearchParams(new FormData(form));
    const button = event.submitter;
    if (button?.name) data.append(button.name, button.value);
    if (form.method === 'post') navigate(url, data);
    else {
      url.search = data.toString();
      navigate(url);
    }
  });
  document.addEventListener('click', event => {
    const link = event.target.closest('a[href]');
    if (!link || event.defaultPrevented || link.hasAttribute('download') || link.hasAttribute('data-reload')) return;
    if (link.getAttribute('href').startsWith('#') || link.origin !== window.location.origin) return;
    event.preventDefault();
    navigate(local(link.href));
  });
  window.addEventListener('popstate', () => navigate(local(location.href), null, true));
  configureLogin();
})();
