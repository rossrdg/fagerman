const box = document.querySelector('#children');
const el = Parent.el;

function fmtDate(iso) {
  if (!iso) return '';
  const [y, m, d] = iso.split('-');
  return `${d}.${m}.${y}`;
}

function childCard(c) {
  const card = el('section', 'parent-card child-card');
  card.setAttribute('aria-label', c.child_name);
  card.append(el('h2', '', c.child_name));
  const meta = el('div', 'child-meta');
  const add = (label, value) => {
    if (!value) return;
    const item = el('span');
    item.append(el('span', 'muted', label + ' '), el('strong', '', value));
    meta.append(item);
  };
  add('Отбор:', c.team_label || 'ще бъде определен');
  add('Набор:', c.team_cohort);
  add('Статус:', c.status_label);
  add('От:', fmtDate(c.start_date));
  card.append(meta);

  if (c.docs) {
    const d = c.docs;
    const line = el('p', 'child-docs');
    if (d.card_received) line.append(el('strong', '', 'Картотеката е получена ✓'));
    else {
      line.append(el('span', 'muted', 'Документи за картотекиране: '), el('strong', '', `${d.done} от ${d.total} готови`));
      if (d.returned) line.append(el('span', 'doc-pill doc-returned', 'има върнат документ'));
    }
    card.append(line);
  }

  if (c.status === 'active') card.append(trainingsBlock(c));

  const links = el('div', 'child-links');
  const docs = el('a', 'btn btn-primary btn-sm', 'Картотекиране и документи');
  docs.href = `/parent-documents.html?child=${c.id}`;
  links.append(docs);
  const schedule = el('a', 'btn btn-outline btn-sm', 'Тренировъчен график');
  schedule.href = '/schedule';
  links.append(schedule);
  if (c.team_url) {
    const team = el('a', 'btn btn-outline btn-sm', 'Страница на отбора');
    team.href = c.team_url;
    links.append(team);
  }
  card.append(links);
  return card;
}

// Тренировките на детето: следващата от всеки слот на отбора + бутон „Потвърди“.
function trainingsBlock(c) {
  const block = el('div', 'child-trainings');
  block.append(el('h3', '', 'Тренировки'));
  const list = el('ul', 'training-list');
  const error = el('p', 'training-error');
  error.setAttribute('role', 'alert');

  function draw(items) {
    list.textContent = '';
    if (!items.length) {
      list.append(el('li', 'muted', c.team_label ? 'Все още няма въведен график за отбора.' : 'Графикът ще се появи, след като детето бъде разпределено в отбор.'));
      return;
    }
    items.forEach(t => list.append(row(t)));
  }

  function row(t) {
    const li = el('li', 'training-row' + (t.confirmed ? ' confirmed' : ''));
    const when = el('div', 'training-when');
    when.append(el('strong', '', `${t.day_name} ${t.time}`), el('span', 'muted', t.date_text));
    if (t.is_today) when.append(el('span', 'training-today', 'днес'));
    li.append(when);

    const actions = el('div', 'training-actions');
    if (t.confirmed) {
      actions.append(el('span', 'training-ok', 'Потвърдено ✓'));
      const undo = el('button', 'training-undo', 'Отмени');
      undo.type = 'button';
      undo.setAttribute('aria-label', `Отмени потвърждението за ${t.day_name} ${t.time}`);
      undo.addEventListener('click', () => send(t, false, undo));
      actions.append(undo);
    } else {
      const btn = el('button', 'btn btn-primary btn-sm', 'Потвърди');
      btn.type = 'button';
      btn.setAttribute('aria-label', `Потвърди тренировката ${t.day_name} ${t.time}, ${t.date_text}`);
      btn.addEventListener('click', () => send(t, true, btn));
      actions.append(btn);
    }
    li.append(actions);
    return li;
  }

  async function send(t, confirmed, button) {
    button.disabled = true;
    error.textContent = '';
    try {
      const { res, data } = await Parent.api(`/api/parent/children/${c.id}/trainings`, {
        method: 'POST',
        body: JSON.stringify({ slot_id: t.slot_id, date: t.date, confirmed })
      });
      if (!res.ok || !data.ok) { error.textContent = data.error || 'Неуспешно. Опитайте отново.'; button.disabled = false; return; }
      c.trainings = data.trainings;
      draw(c.trainings);
    } catch (e) {
      error.textContent = 'Няма връзка. Опитайте отново.';
      button.disabled = false;
    }
  }

  if ((c.trainings || []).length) {
    block.append(el('p', 'hint', 'Потвърдете, че детето ще дойде — така треньорът знае кой го очаква. Можете да отмените до началото на тренировката.'));
  }
  block.append(list, error);
  draw(c.trainings || []);
  return block;
}

function messageCards(data) {
  const box = document.querySelector('#messages');
  box.textContent = '';
  if (!data.reminders.length && !(data.announcements || []).length) {
    const card = el('section', 'parent-card parent-soon');
    card.append(el('h2', '', 'Съобщения'), el('p', 'muted', 'Засега няма нови съобщения.'));
    box.append(card);
    return;
  }
  data.reminders.forEach(r => {
    const card = el('section', 'parent-card message-card');
    if (r.type === 'fees') {
      card.append(el('h2', '', `Такси за ${r.child_name}`));
      const list = el('ul', 'fee-list');
      r.items.forEach(i => { const li = el('li'); li.append(el('span', '', i.label), el('strong', '', i.amount_text)); list.append(li); });
      card.append(list);
      const total = el('p', 'fee-total'); total.append(el('span', 'muted', 'Общо: '), el('strong', '', r.total_text));
      card.append(total, el('p', 'muted', r.text));
      if (data.pay_info) { card.append(el('h3', 'pay-title', 'Как се плаща'), el('p', 'pay-info', data.pay_info)); }
    } else {
      card.append(el('h2', '', 'Документи'), el('p', '', r.text));
      const a = el('a', 'btn btn-outline btn-sm', 'Към документите'); a.href = `/parent-documents.html?child=${r.child_id}`; card.append(a);
    }
    box.append(card);
  });
  (data.announcements || []).forEach(a => {
    const card = el('section', 'parent-card announcement-card');
    card.append(el('h2', '', a.title));
    const meta = [a.date_text];
    if (a.for_children.length) meta.push(`за ${a.for_children.join(', ')}`);
    card.append(el('p', 'announcement-meta', meta.join(' · ')));
    card.append(el('p', 'announcement-body', a.body)); // textContent: HTML не се интерпретира
    box.append(card);
  });
}

(async function init() {
  const me = await Parent.requireLogin();
  if (me.must_change_password || me.needs_consent) { location.replace('/parent-change-password.html'); return; }
  document.querySelector('#who').textContent = me.parent.name;

  Parent.api('/api/parent/messages').then(({ res, data }) => { if (res.ok && data.ok) messageCards(data); }).catch(() => {});
  const { res, data } = await Parent.api('/api/parent/children');
  if (res.status === 403 && data.code === 'password_change_required') { location.replace('/parent-change-password.html'); return; }
  box.textContent = '';
  if (!res.ok || !data.ok) { box.append(el('p', 'muted', 'Данните не могат да се заредят в момента. Опитайте отново по-късно.')); return; }
  if (!data.children.length) {
    const card = el('section', 'parent-card');
    card.append(el('h2', '', 'Няма активни профили'), el('p', 'muted', 'В момента няма активен профил на дете към този акаунт. Ако смятате, че е грешка, свържете се с академията.'));
    box.append(card);
    return;
  }
  data.children.forEach(c => box.append(childCard(c)));
})();

document.querySelector('#logoutBtn').addEventListener('click', Parent.logout);
