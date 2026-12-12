'use strict';

// A full page load and an in-panel navigation use the same interactive controls.
let pageController;
function mountPage() {
  pageController?.abort();
  pageController = new AbortController();
  const listeners = {signal: pageController.signal};
  const all = (selector, root = document) => [...root.querySelectorAll(selector)];
  const one = (selector, root = document) => root.querySelector(selector);

  // Native dialogs keep keyboard focus inside the active question and restore it on close.
  all('[data-dialog]').forEach(button => button.addEventListener('click', () => {
    const dialog = document.getElementById(button.dataset.dialog);
    if (button.dataset.action) one('form', dialog).action = button.dataset.action;
    if (button.dataset.name) one('[data-object]', dialog).textContent = button.dataset.name;
    dialog.showModal();
  }));
  all('[data-close]').forEach(button => button.addEventListener('click', () => button.closest('dialog').close()));
  all('[data-dismiss]').forEach(button => button.addEventListener('click', () => button.closest('.toast').remove()));
  all('.toast.success').forEach(toast => setTimeout(() => toast.remove(), 5500));
  all('[data-password]').forEach(button => button.addEventListener('click', () => {
    const input = one('input', button.parentElement);
    const visible = input.type === 'password';
    input.type = visible ? 'text' : 'password';
    button.setAttribute('aria-pressed', visible);
    button.setAttribute('aria-label', visible ? 'Sembunyikan kata sandi' : 'Tampilkan kata sandi');
  }));
  all('form[data-loading]').forEach(form => form.addEventListener('submit', event => {
    if (event.defaultPrevented) return;
    if (form.getAttribute('aria-busy') === 'true') return event.preventDefault();
    form.setAttribute('aria-busy', 'true');
    event.submitter?.classList.add('loading');
  }));
  window.addEventListener('pageshow', () => {
    all('form[aria-busy]').forEach(form => form.removeAttribute('aria-busy'));
    all('button.loading').forEach(button => button.classList.remove('loading'));
  }, listeners);
  all('[data-auto]').forEach(input => input.addEventListener('change', () => input.form.requestSubmit()));
  all('[data-print]').forEach(button => button.addEventListener('click', () => window.print()));

  const sidebar = one('#sidebar');
  if (sidebar) {
    const toggle = one('#menu-toggle');
    const mobile = window.matchMedia('(max-width: 980px)');
    function showMenu(open) {
      document.body.classList.toggle('drawer-open', mobile.matches && open);
      document.body.classList.toggle('collapsed', !mobile.matches && !open);
      toggle.setAttribute('aria-expanded', open);
      sidebar.inert = !open;
      one('.workspace').inert = open && mobile.matches;
      if (open && mobile.matches) one('[data-dismiss-menu]', sidebar).focus();
    }
    showMenu(!mobile.matches);
    mobile.addEventListener('change', () => showMenu(!mobile.matches), listeners);
    toggle.addEventListener('click', () => showMenu(toggle.getAttribute('aria-expanded') !== 'true'));
    function closeMenu() { showMenu(false); toggle.focus(); }
    all('[data-dismiss-menu]').forEach(button => button.addEventListener('click', closeMenu));
    window.addEventListener('click', event => {
      all('details.popover[open]').forEach(item => { if (!item.contains(event.target)) item.open = false; });
    }, listeners);
    window.addEventListener('keydown', event => {
      if (event.key !== 'Escape') return;
      all('details.popover[open]').forEach(item => { item.open = false; one('summary', item).focus(); });
      if (document.body.classList.contains('drawer-open')) closeMenu();
    }, listeners);
  }

  const roleField = one('select[name=role]');
  if (roleField) {
    function updateRole() {
      for (const type of ['teacher', 'student']) {
        const row = one(`[data-field="${type}"]`);
        if (row) row.hidden = type !== roleField.value;
      }
    }
    roleField.addEventListener('change', updateRole);
    updateRole();
  }

  const markAll = one('[data-all-present]');
  if (markAll) {
    const register = markAll.form;
    const progress = () => { one('[data-complete]').textContent = all('input[type=radio]:checked', register).length; };
    register.addEventListener('change', progress);
    markAll.addEventListener('click', () => {
      all('input[value=H]', register).forEach(input => { input.checked = true; });
      progress();
    });
    progress();
    const dateInput = one('#when');
    const submit = one('[type=submit]', register);
    dateInput.addEventListener('input', () => {
      submit.disabled = dateInput.value !== dateInput.defaultValue;
      submit.title = submit.disabled ? 'Tampilkan tanggal pilihan sebelum menyimpan.' : '';
    });
  }
  const scores = one('form[data-scores][data-weights]');
  if (scores) {
    const weights = scores.dataset.weights.split(',').map(Number);
    const thresholds = scores.dataset.thresholds.split(',').map(Number);
    const number = new Intl.NumberFormat('id-ID', {maximumFractionDigits: 2});
    function updateResult(row) {
      const inputs = all('input', row);
      let grade = '—', mark = '—';
      if (inputs.every(field => field.value !== '' && field.validity.valid)) {
        // Integer hundredths mirror server Decimal rounding; submitted data never includes a total.
        const weighted = inputs.reduce((total, field, i) => total + Math.round(field.valueAsNumber * 100) * weights[i], 0);
        const value = Math.round(weighted / 100) / 100;
        grade = number.format(value);
        const band = thresholds.findIndex(t => value >= t);
        mark = band === -1 ? 'D' : 'ABC'[band];
      }
      one('[data-final]', row).textContent = grade;
      one('[data-mark]', row).textContent = mark;
    }
    all('[data-score-row]', scores).forEach(row => {
      updateResult(row);
      row.addEventListener('input', () => updateResult(row));
    });
  }
}

mountPage();
document.addEventListener('siakad:render', mountPage);
