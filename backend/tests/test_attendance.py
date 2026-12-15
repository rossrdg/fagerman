"""Потвърждения за тренировки (родителски портал + админ „График“). Пускане: python tests/test_attendance.py"""
import os, sys, tempfile
from datetime import date, datetime, timedelta
tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/t.db"
os.environ["UPLOAD_DIR"] = tmp
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app, db
from app.models import (AdminUser, CoachProfile, ParentAccount, Player, Team, TrainingConfirmation, TrainingSlot,
                        ROLE_COACH, ROLE_HEAD_COACH, KIND_YOUTH, utcnow)
import app.attendance_utils as au
import app.routes.parent as parent_routes
import app.routes.schedule as schedule_routes

# Фиксирано „сега“: сряда, 16.12.2026, 12:00 (София)
NOW = datetime(2026, 12, 16, 12, 0)
for mod in (au, parent_routes, schedule_routes):
    mod.local_now = lambda: NOW


def ok(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond: sys.exit(1)


ok(au.next_occurrence(TrainingSlot(weekday=3, start_time="18:30"), NOW) == date(2026, 12, 16), "днешен слот, още не е започнал")
ok(au.next_occurrence(TrainingSlot(weekday=3, start_time="10:00"), NOW) == date(2026, 12, 23), "днешен, вече започнал -> следващата седмица")
ok(au.next_occurrence(TrainingSlot(weekday=1, start_time="18:30"), NOW) == date(2026, 12, 21), "понеделник -> 21.12")

app = create_app()
with app.app_context():
    for name, role in (("head", ROLE_HEAD_COACH), ("coach", ROLE_COACH)):
        u = AdminUser(username=name, display_name=name, role=role); u.set_password("password123"); db.session.add(u)
    t16 = Team(slug="2016", kind=KIND_YOUTH, birth_year_from=2016, description="")
    t17 = Team(slug="2017", kind=KIND_YOUTH, birth_year_from=2017, description="")
    db.session.add_all([t16, t17]); db.session.flush()
    prof = CoachProfile(user=AdminUser.query.filter_by(username="coach").first()); prof.teams = [t17]; db.session.add(prof)
    mon = TrainingSlot(weekday=1, start_time="18:30", label=""); mon.teams = [t16]
    wed = TrainingSlot(weekday=3, start_time="10:00", label=""); wed.teams = [t16]
    thu = TrainingSlot(weekday=4, start_time="17:00", label=""); thu.teams = [t17]
    db.session.add_all([mon, wed, thu])
    parent = ParentAccount(email="p@example.com", display_name="Мария", must_change_password=False, consent_at=utcnow())
    parent.set_password("parolaparola"); parent.must_change_password = False
    db.session.add(parent); db.session.flush()
    ivan = Player(parent_id=parent.id, child_name="Иван Петров", birth_date=date(2016, 5, 4))
    other = Player(parent_id=parent.id, child_name="Ана Петрова", birth_date=date(2016, 9, 1))
    db.session.add_all([ivan, other]); db.session.commit()
    ids = dict(ivan=ivan.id, other=other.id, mon=mon.id, wed=wed.id, thu=thu.id)

p = app.test_client()
r = p.post("/api/parent/login", json={"email": "p@example.com", "password": "parolaparola"}); ok(r.status_code == 200, "вход на родител")
P = {"X-CSRF-Token": r.get_json()["csrf"]}
kids = {c["id"]: c for c in p.get("/api/parent/children").get_json()["children"]}
tr = kids[ids["ivan"]]["trainings"]
ok([(t["day_name"], t["date"]) for t in tr] == [("Понеделник", "2026-12-21"), ("Сряда", "2026-12-23")],
   "детето вижда само слотовете на отбора си, със следващата дата")
ok(not any(t["confirmed"] for t in tr), "нищо не е потвърдено")

url = f"/api/parent/children/{ids['ivan']}/trainings"
r = p.post(url, json={"slot_id": ids["mon"], "date": "2026-12-21", "confirmed": True}, headers=P)
ok(r.status_code == 200 and r.get_json()["trainings"][0]["confirmed"], "потвърждаване")
r = p.post(url, json={"slot_id": ids["mon"], "date": "2026-12-21", "confirmed": True}, headers=P)
ok(r.status_code == 200, "повторно потвърждаване не дублира")
ok(p.post(url, json={"slot_id": ids["thu"], "date": "2026-12-17", "confirmed": True}, headers=P).status_code == 409, "чужд слот се отказва")
ok(p.post(url, json={"slot_id": ids["wed"], "date": "2026-12-16", "confirmed": True}, headers=P).status_code == 409, "започнала тренировка се отказва")
ok(p.post(url, json={"slot_id": ids["mon"], "date": "2026-12-21", "confirmed": True}).status_code == 403, "без CSRF се отказва")
r = p.post(url, json={"slot_id": ids["wed"], "date": "2026-12-23", "confirmed": True}, headers=P)
r = p.post(url, json={"slot_id": ids["wed"], "date": "2026-12-23", "confirmed": False}, headers=P)
ok(r.status_code == 200 and not r.get_json()["trainings"][1]["confirmed"], "отмяна")
with app.app_context():
    ok(TrainingConfirmation.query.count() == 1, "в базата остава едно потвърждение")


def admin(name):
    c = app.test_client()
    r = c.post("/api/auth/login", json={"username": name, "password": "password123"})
    assert r.status_code == 200, r.data
    return c, {"X-CSRF-Token": r.get_json()["csrf"]}


head, H = admin("head")
d = head.get("/api/admin/schedule/attendance?week=2026-12-21").get_json()
ok(d["week_start"] == "2026-12-21" and len(d["days"]) == 7, "седмица понеделник–неделя")
monday = d["days"][0]["trainings"][0]
ok(monday["total"] == 2 and [c["name"] for c in monday["confirmed"]] == ["Иван Петров"]
   and [c["name"] for c in monday["not_confirmed"]] == ["Ана Петрова"], "главен треньор вижда кой е потвърдил")
ok(head.get("/api/admin/schedule/attendance").get_json()["week_start"] == "2026-12-14", "по подразбиране текущата седмица")

coach, _ = admin("coach")
d = coach.get("/api/admin/schedule/attendance?week=2026-12-21").get_json()
labels = [t["slot_id"] for day in d["days"] for t in day["trainings"]]
ok(d["limited"] and labels == [ids["thu"]], "треньор вижда само групите на своите отбори")

# смяна на часа на слота -> предстоящите потвърждения отпадат
with app.app_context():
    t16 = Team.query.filter_by(slug="2016").first().id
r = head.patch(f"/api/admin/schedule/{ids['mon']}", json={"day": 1, "time": "17:00", "team_ids": [t16]}, headers=H)
ok(r.status_code == 200, "редакция на слот")
with app.app_context():
    ok(TrainingConfirmation.query.count() == 0, "след смяна на часа потвържденията за този слот отпадат")
r = head.delete(f"/api/admin/schedule/{ids['wed']}", headers=H); ok(r.status_code == 200, "изтриване на слот с потвърждения")
print("Всички проверки минаха.")
