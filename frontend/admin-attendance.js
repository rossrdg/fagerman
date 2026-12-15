// Админ „График“: кои групи тренират през седмицата и кои деца са потвърдили (от родителския портал).
(function () {
  const API = '/api/admin/schedule/attendance';
  const listEl = document.querySelector('#attList');
  const weekEl = document.querySelector('#attWeek');
  let current = null; // заредената седмица

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function slotRow(t) {
    const row = el('div', 'att-slot' + (t.past ? ' past' : ''));
    row.append(el('div', 'att-time', t.time));

    const group = el('div', 'att-group', t.label);
    if (t.teams.length) group.append(el('small', '', t.teams.join(' · ')));
    row.append(group);

    const n = t.confirmed.length;
    row.append(el('span', 'att-count' + (n ? ' some' : ''), `Потвърдили: ${n} от ${t.total}`));

    if (n) {
      const names = el('div', 'att-names');
      t.confirmed.forEach(c => {
        const chip = el('span', 'att-name', c.name);
        if (t.teams.length > 1 && c.team) chip.append(el('small', '', c.team));
        names.append(chip);
      });
      row.append(names);
    } else {
      row.append(el('div', 'att-none', t.total ? 'Още няма потвърждения.' : 'Няма активни деца в тази група.'));
    }

    if (n && t.not_confirmed.length) {
      const details = el('details', 'att-missing');
      details.append(el('summary', '', `Не са потвърдили (${t.not_confirmed.length})`));
      details.append(el('p', '', t.not_confirmed.map(c => c.name).join(', ')));
      row.append(details);
    }
    return row;
  }

  function render(data) {
    current = data;
    weekEl.textContent = `Седмица ${data.week_text}.`;
    document.querySelector('#attToday').disabled = data.is_current;
    listEl.textContent = '';
    if (data.limited) listEl.append(el('p', 'user-hint', 'Виждате само групите на вашите отбори.'));

    let any = false;
    data.days.forEach(day => {
      const box = el('div', 'att-day' + (day.is_today ? ' today' : '') + (day.trainings.length ? '' : ' empty'));
      const title = `${day.day_name}, ${day.date_text}`;
      box.append(el('h4', '', day.trainings.length ? title : `${title} — няма тренировки`));
      day.trainings.forEach(t => { any = true; box.append(slotRow(t)); });
      listEl.append(box);
    });
    if (!any) {
      listEl.textContent = '';
      listEl.append(el('p', 'user-hint', 'През тази седмица няма тренировки на отбори в графика.'));
    }
  }

  async function load(week) {
    const url = week ? `${API}?week=${encodeURIComponent(week)}` : API;
    try {
      const res = await fetch(url, { headers: { 'Content-Type': 'application/json' } });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.ok) throw new Error(data.error || 'api');
      render(data);
    } catch (e) {
      listEl.textContent = '';
      listEl.append(el('p', 'user-hint', 'Потвържденията не могат да се заредят в момента.'));
    }
  }

  document.querySelector('#attPrev').addEventListener('click', () => current && load(current.prev_week));
  document.querySelector('#attNext').addEventListener('click', () => current && load(current.next_week));
  document.querySelector('#attToday').addEventListener('click', () => load());

  // Презарежда се и след промяна на слот (виж admin-schedule.js).
  window.Attendance = { reload: () => load(current ? current.week_start : undefined) };
  load();
})();
