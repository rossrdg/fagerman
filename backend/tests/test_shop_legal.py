"""Правна част на магазина: приемане на условията, версия, текстове на имейлите, страници.
Пускане: python tests/test_shop_legal.py"""
import os, sqlite3, sys, tempfile
tmp = tempfile.mkdtemp()
db_path = f"{tmp}/t.db"
os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"
os.environ["UPLOAD_DIR"] = tmp
os.environ["DOCS_DIR"] = os.path.join(tmp, "docs")
os.environ.pop("MAIL_SERVER", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Стара база: таблица orders без колоната terms_version — миграцията трябва да я добави.
con = sqlite3.connect(db_path)
con.execute("""CREATE TABLE orders (id INTEGER PRIMARY KEY, number VARCHAR(12) NOT NULL UNIQUE,
  status VARCHAR(12) NOT NULL DEFAULT 'new', customer_name VARCHAR(100) NOT NULL, email VARCHAR(150) NOT NULL,
  phone VARCHAR(40) NOT NULL, delivery VARCHAR(10) NOT NULL DEFAULT 'pickup', address VARCHAR(300) NOT NULL DEFAULT '',
  total_cents INTEGER NOT NULL, consent_at DATETIME NOT NULL, coach_notified BOOLEAN, customer_notified BOOLEAN,
  admin_note TEXT NOT NULL DEFAULT '', created_at DATETIME, updated_at DATETIME)""")
con.execute("INSERT INTO orders (number, customer_name, email, phone, total_cents, consent_at) VALUES ('010126-001','Стар','s@e.bg','1',100,'2026-01-01')")
con.commit(); con.close()

from app import create_app, db
from app.models import Order, Product, SIZE_ADULT
from app.shop_orders import SHOP_TERMS_VERSION, build_coach_email, build_customer_email

app = create_app()

def ok(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond: sys.exit(1)

with app.app_context():
    old = Order.query.filter_by(number="010126-001").one()
    ok(old.terms_version == "", "миграция: старата поръчка има празна версия на условията")
    p = Product(name="Тениска", size_mode=SIZE_ADULT, price_adult_cents=3900, allows_personalization=True,
                personalization_fee_cents=500)
    db.session.add(p); db.session.commit(); pid = p.id

c = app.test_client()
base = {"name": "Мария Иванова", "email": "m@example.com", "phone": "0888 123 456", "delivery": "delivery", "address": "Офис Еконт Герман"}
item = [{"id": pid, "size": "M", "qty": 1, "personal": {"name": "LOZANOV", "number": "22"}}]

r = c.post("/api/shop/orders", json={"customer": {**base, "consent": True}, "items": item})
ok(r.status_code == 400 and "terms" in r.get_json()["errors"], "без приети условия заявката се отказва")
r = c.post("/api/shop/orders", json={"customer": {**base, "terms": True}, "items": item})
ok(r.status_code == 400 and "consent" in r.get_json()["errors"], "без политиката за поверителност се отказва")
r = c.post("/api/shop/orders", json={"customer": {**base, "terms": True, "consent": True}, "items": item})
ok(r.status_code == 201, "с двете отметки заявката се приема")
number = r.get_json()["order"]["number"]

with app.test_request_context("/"):
    o = Order.query.filter_by(number=number).one()
    ok(o.terms_version == SHOP_TERMS_VERSION, "версията на условията се записва към заявката")
    ok(o.to_dict()["terms_version"] == SHOP_TERMS_VERSION, "версията се вижда в админ API")
    subject, body = build_customer_email(o)
    ok("заявката" in subject and "поръчката" not in subject, "темата на имейла говори за заявка")
    ok("/shop-terms.html" in body and "/withdrawal-form.html" in body, "имейлът сочи условията и формуляра за отказ")
    ok("не е регистрирано по ЗДДС" in body, "имейлът казва, че няма ДДС")
    ok("не се прилага правото на" in body, "имейлът предупреждава за персонализацията")
    ok("Нова заявка" in build_coach_email(o)[0], "имейлът до треньора говори за заявка")

r = c.get("/privacy")
ok(r.status_code == 301 and r.headers["Location"].endswith("/privacy.html"), "/privacy пренасочва към /privacy.html")
for page in ("/shop-terms.html", "/withdrawal-form.html", "/privacy.html", "/terms.html"):
    ok(c.get(page).status_code == 200, f"{page} се отваря")
shop = c.get("/shop").get_data(as_text=True)
ok("Изпрати заявка" in shop and "Изпрати поръчка" not in shop, "бутонът е „Изпрати заявка“")
ok('name="terms"' in shop and "/shop-terms.html" in shop, "в магазина има отметка за условията")
ok("pm-pers-warn" in shop, "предупреждението за персонализацията е преди количката")
ok("/shop-terms.html" in c.get("/").get_data(as_text=True), "футърът на началната страница сочи условията на магазина")
print("Всички проверки минаха.")
