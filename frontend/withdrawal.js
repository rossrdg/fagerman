// Онлайн отказ от договор: попълване -> преглед -> „Потвърждавам отказа“.
(function () {
  const $ = (id) => document.getElementById(id);
  const form = $('wdForm'), review = $('wdReview'), done = $('wdDone'), confirmBtn = $('wdConfirm');
  const FIELDS = ['name', 'contract', 'email', 'items'];
  const LABELS = { name: 'Имена', contract: 'Договор (заявка)', email: 'Имейл за потвърждението', items: 'Артикули' };

  const values = () => Object.fromEntries(FIELDS.map((f) => [f, $('wd-' + f).value.trim()]));

  function show(section) {
    [form, review, done].forEach((s) => { s.hidden = s !== section; });
    if (section !== form) { section.focus({ preventScroll: true }); section.scrollIntoView(); }
  }

  function showErrors(errors) {
    FIELDS.forEach((f) => {
      $('e-' + f).textContent = errors[f] || '';
      $('wd-' + f).closest('.of-field').classList.toggle('has-error', Boolean(errors[f]));
    });
    const first = FIELDS.find((f) => errors[f]);
    if (first) $('wd-' + first).focus();
  }

  function fill(list, data) {
    list.textContent = '';
    FIELDS.forEach((f) => {
      const dt = document.createElement('dt'), dd = document.createElement('dd');
      dt.textContent = LABELS[f];
      dd.textContent = data[f] || 'цялата поръчка';
      list.append(dt, dd);
    });
  }

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const data = values(), errors = {};
    if (data.name.length < 2) errors.name = 'Въведете име.';
    if (data.contract.length < 3) errors.contract = 'Въведете номер на заявката или опишете поръчката.';
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(data.email)) errors.email = 'Въведете валиден имейл адрес.';
    showErrors(errors);
    if (Object.keys(errors).length) return;
    $('wdError').textContent = '';
    fill($('wdSummary'), data);
    show(review);
  });

  $('wdBack').addEventListener('click', () => { show(form); $('wd-name').focus(); });
  $('wdPrint').addEventListener('click', () => window.print());

  confirmBtn.addEventListener('click', async () => {
    const data = values();
    confirmBtn.disabled = true;
    $('wdError').textContent = '';
    try {
      const res = await fetch('/api/shop/withdrawals', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...data, website: $('wd-website').value })
      });
      const out = await res.json().catch(() => ({}));
      if (res.ok && out.ok) {
        $('wdTime').textContent = out.submitted || '';
        fill($('wdDoneSummary'), data);
        $('wdMail').textContent = out.emailed
          ? 'Изпратихме потвърждение на посочения имейл. Проверете и папка „Спам“.'
          : 'Отказът е записан, но имейлът с потвърждението още не е изпратен. Ще го изпратим допълнително. Разпечатайте или снимайте тази страница.';
        show(done);
        return;
      }
      if (out.errors) { show(form); showErrors(out.errors); return; }
      $('wdError').textContent = out.error || 'Отказът не беше изпратен. Опитайте пак или пишете на info@fa-german.eu.';
    } catch (err) {
      $('wdError').textContent = 'Няма връзка със сървъра. Опитайте пак или пишете на info@fa-german.eu.';
    } finally {
      confirmBtn.disabled = false;
    }
  });
})();
