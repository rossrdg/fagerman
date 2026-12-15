"""Потвърждения за тренировки: кои слотове има детето, следващата дата на всеки слот,
кой е потвърдил за дадена седмица.

Родителят потвърждава СЛЕДВАЩАТА тренировка от всеки слот на отбора на детето
(напр. „Понеделник 18:30 · 21.12“). Може да потвърди или отмени, докато тренировката
не е започнала. След това слотът се показва със следващата седмица.
"""
from datetime import date, datetime, timedelta

from sqlalchemy.orm import selectinload

from app.models import (
    KIND_YOUTH, PLAYER_ACTIVE, TEAM_ACTIVE, Player, Team, TrainingConfirmation, TrainingSlot,
)
from app.schedule_utils import day_name, slot_label

try:
    from zoneinfo import ZoneInfo
    _SOFIA = ZoneInfo("Europe/Sofia")
except Exception:  # pragma: no cover - без tzdata (Windows без пакета)
    _SOFIA = None


def local_now():
    """Текущото време в София, без часова зона (графикът е в местно време)."""
    if _SOFIA is None:
        return datetime.now()
    return datetime.now(_SOFIA).replace(tzinfo=None)


def date_text(value):
    return value.strftime("%d.%m")


def slot_start(slot, on_date):
    hours, minutes = (int(x) for x in slot.start_time.split(":"))
    return datetime(on_date.year, on_date.month, on_date.day, hours, minutes)


def next_occurrence(slot, now=None):
    """Датата на следващата (още незапочнала) тренировка от слота."""
    now = now or local_now()
    days_ahead = (slot.weekday - now.isoweekday()) % 7
    candidate = now.date() + timedelta(days=days_ahead)
    if slot_start(slot, candidate) <= now:
        candidate += timedelta(days=7)
    return candidate


def week_start(value):
    """Понеделникът на седмицата, в която е датата."""
    return value - timedelta(days=value.isoweekday() - 1)


# ------------------------------------------------------------ отбор на дете ---
class TeamResolver:
    """Като player_utils.player_team, но зарежда отборите веднъж (за много деца наведнъж)."""

    def __init__(self):
        self.youth = Team.query.filter_by(kind=KIND_YOUTH, status=TEAM_ACTIVE).all()

    def team(self, player):
        if player.team_override_id and player.team_override is not None:
            return player.team_override
        year = player.birth_date.year
        for team in self.youth:
            if team.birth_year_from is not None and team.birth_year_from <= year <= (team.birth_year_to or team.birth_year_from):
                return team
        return None


def _all_slots():
    return (TrainingSlot.query.options(selectinload(TrainingSlot.teams), selectinload(TrainingSlot.groups))
            .order_by(TrainingSlot.weekday, TrainingSlot.start_time, TrainingSlot.id).all())


def team_slots(team, slots=None):
    """Слотовете, в които тренира отборът (само ако отборът е активен)."""
    if team is None or team.status != TEAM_ACTIVE:
        return []
    return [s for s in (slots if slots is not None else _all_slots()) if any(t.id == team.id for t in s.teams)]


# ------------------------------------------------------------------ родител ---
def child_trainings(player, team, now=None, slots=None):
    """Следващата тренировка от всеки слот на отбора на детето, с потвърждението."""
    if player.archived or player.status != PLAYER_ACTIVE:
        return []
    now = now or local_now()
    items = []
    for slot in team_slots(team, slots):
        on = next_occurrence(slot, now)
        items.append((on, slot.start_time, slot))
    items.sort(key=lambda x: (x[0], x[1]))
    if not items:
        return []
    dates = {on for on, _t, _s in items}
    confirmed = {
        (c.slot_id, c.training_date)
        for c in TrainingConfirmation.query.filter(
            TrainingConfirmation.player_id == player.id,
            TrainingConfirmation.training_date.in_(dates),
        ).all()
    }
    return [{
        "slot_id": slot.id,
        "day": slot.weekday,
        "day_name": day_name(slot.weekday),
        "time": slot.start_time,
        "date": on.isoformat(),
        "date_text": date_text(on),
        "is_today": on == now.date(),
        "confirmed": (slot.id, on) in confirmed,
    } for on, _t, slot in items]


# -------------------------------------------------------------------- админ ---
def week_attendance(start, team_ids=None, season_end=None, label_for=None):
    """Тренировките от седмицата (понеделник = start) с потвърдилите деца.

    team_ids — ако е зададено, само слотове с поне един от тези отбори (обикновен треньор).
    label_for(team) — U етикетът на отбора за показване."""
    slots = _all_slots()
    resolver = TeamResolver()
    players = (Player.query.filter_by(archived=False, status=PLAYER_ACTIVE)
               .order_by(Player.child_name).all())
    by_team = {}
    for player in players:
        team = resolver.team(player)
        if team is not None:
            by_team.setdefault(team.id, []).append(player)

    end = start + timedelta(days=6)
    confirmations = {}
    for c in TrainingConfirmation.query.filter(
            TrainingConfirmation.training_date >= start, TrainingConfirmation.training_date <= end).all():
        confirmations[(c.player_id, c.slot_id, c.training_date)] = c

    now = local_now()
    days = []
    for offset in range(7):
        on = start + timedelta(days=offset)
        entries = []
        for slot in slots:
            if slot.weekday != on.isoweekday():
                continue
            active = [t for t in slot.teams if t.status == TEAM_ACTIVE]
            if not active:
                continue  # само вратари / архивирани отбори — няма свързани деца
            if team_ids is not None and not any(t.id in team_ids for t in active):
                continue
            kids = []
            for team in active:
                for player in by_team.get(team.id, []):
                    kids.append((player, team))
            kids.sort(key=lambda pt: pt[0].child_name.casefold())
            confirmed, missing = [], []
            for player, team in kids:
                row = {"id": player.id, "name": player.child_name,
                       "team": label_for(team) if label_for else ""}
                c = confirmations.get((player.id, slot.id, on))
                if c is not None:
                    row["confirmed_at"] = c.confirmed_at.isoformat() if c.confirmed_at else None
                    confirmed.append(row)
                else:
                    missing.append(row)
            entries.append({
                "slot_id": slot.id,
                "time": slot.start_time,
                "label": slot_label(active, slot.groups),
                "teams": [label_for(t) for t in active] if label_for else [],
                "total": len(kids),
                "confirmed": confirmed,
                "not_confirmed": missing,
                "past": slot_start(slot, on) <= now,
            })
        days.append({
            "date": on.isoformat(),
            "date_text": date_text(on),
            "day_name": day_name(on.isoweekday()),
            "is_today": on == now.date(),
            "trainings": entries,
        })
    return days


def drop_future_confirmations(slot, today=None):
    """След смяна на ден/час на слот: махаме потвържденията за предстоящите дати
    (родителят е потвърдил друг час)."""
    today = today or local_now().date()
    for c in list(slot.confirmations):
        if c.training_date >= today:
            slot.confirmations.remove(c)
