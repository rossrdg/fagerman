"""Проверка: дата на новините, рубрики, биографии, заглавия, noindex. Пускане: python tests/test_small_fixes.py"""
import os, sys, tempfile
from datetime import date, datetime, timedelta, timezone
tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/t.db"
os.environ["UPLOAD_DIR"] = tmp
os.environ["SITE_NOINDEX"] = "0"  # независимо от локалния .env
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app, db
from app.models import AdminUser, Match, Post, Team, KIND_YOUTH, ROLE_COACH, ROLE_OWNER
from app.team_utils import get_season_end_year
from config import Config

app = create_app()

def ok(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond: sys.exit(1)

with app.app_context():
    u = AdminUser(username="owner", display_name="owner", role=ROLE_OWNER); u.set_password("password123")
    k = AdminUser(username="coach", display_name="Треньор", role=ROLE_COACH); k.set_password("password123")
    s = get_season_end_year()
    team = Team(slug="2019", kind=KIND_YOUTH, birth_year_from=s - 8)
    db.session.add_all([u, k, team]); db.session.flush()
    db.session.add(Match(team_id=team.id, season_end=s, match_date=date(2026, 11, 28), opponent="ФК Тест"))
    db.session.commit(); coach_id = k.id

c = app.test_client()
r = c.post("/api/auth/login", json={"username": "owner", "password": "password123"})
ok(r.status_code == 200, "вход")
c.environ_base["HTTP_X_CSRF_TOKEN"] = r.get_json()["csrf"]

def create(**kw):
    return c.post("/api/admin/news", json={"title": "Т", "body": "<p>x</p>", "status": "published", **kw})
def patch(i, **kw):
    return c.patch(f"/api/admin/news/{i}", json=kw)

new = create(title="Нова", published_date="").get_json()["post"]
ok(new["published_at"][:10] == datetime.now(timezone.utc).date().isoformat(), "празна дата = днес")
old = create(title="Стара", category="турнири", published_date="2023-06-10").get_json()["post"]
ok(old["published_at"].startswith("2023-06-10"), "стара дата при създаване")
ok([p["title"] for p in c.get("/api/news").get_json()["posts"]] == ["Нова", "Стара"], "подредба по дата")
page = c.get(old["url"]).get_data(as_text=True)
ok("10 юни 2023" in page and "ТУРНИРИ" in page, "страница: дата и рубрика с главни букви")
ok("ТУРНИРИ · 10.06.2023" in c.get("/news").get_data(as_text=True), "списък: дата и рубрика")

same = patch(new["id"], published_date=new["published_at"][:10], title="Нова 2").get_json()["post"]
ok(same["published_at"][:19] == new["published_at"][:19], "непроменена дата пази часа")
ok(patch(new["id"], title="Нова 3").get_json()["post"]["published_at"][:19] == new["published_at"][:19], "без поле — без промяна")
moved = patch(new["id"], published_date="2024-02-29").get_json()["post"]
ok(moved["published_at"].startswith("2024-02-29"), "смяна на дата")
future = (datetime.now(timezone.utc) + timedelta(days=3)).date().isoformat()
for bad in (future, "2024-02-30", "вчера", 5, "0023-06-10"):
    r = patch(new["id"], published_date=bad)
    ok(r.status_code == 400 and "published_date" in r.get_json()["errors"], f"отказана дата: {bad}")
ok(c.get(f"/api/admin/news/{new['id']}").get_json()["post"]["published_at"].startswith("2024-02-29"), "грешната дата не се записва")
draft = create(title="Чернова", status="draft", published_date="2022-05-01").get_json()["post"]
ok(patch(draft["id"], status="published").get_json()["post"]["published_at"].startswith("2022-05-01"), "черновата пази датата")

ok(c.patch(f"/api/admin/coaches/{coach_id}", json={"bio": "а" * 1500}).status_code == 200, "биография 1500 знака")
ok("а" * 1500 in c.get("/coaches").get_data(as_text=True), "показва се цялата")
ok(c.patch(f"/api/admin/coaches/{coach_id}", json={"bio": "а" * 1501}).status_code == 400, "1501 знака — отказ")

h = c.get("/teams/2019").get_data(as_text=True)
ok("Macro" not in h and "<title>U8 — набор" in h and "ФК Тест" in h, "заглавие на отбор")

ok("X-Robots-Tag" not in c.get("/").headers, "истински сайт: без noindex")
class TestSite(Config):
    SITE_NOINDEX = True
t = create_app(TestSite).test_client()
ok(all(t.get(p).headers.get("X-Robots-Tag") == "noindex, nofollow" for p in ("/", "/news", "/coaches", "/shop-terms.html")), "тестов сайт: noindex")
print("ВСИЧКО МИНА")
