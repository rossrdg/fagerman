"""Онлайн отказ от договор и плащане без касов апарат. Пускане: python tests/test_shop_withdrawals.py"""
import os, sys, tempfile
tmp = tempfile.mkdtemp()
os.environ.update(DATABASE_URL=f"sqlite:///{tmp}/t.db", UPLOAD_DIR=tmp, DOCS_DIR=tmp + "/docs", MAIL_SERVER="smtp.test", MAIL_FROM="info@fa-german.eu",
                  SHOP_ORDER_EMAIL="coach@e.bg", SHOP_ORDER_LIMIT="50")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import create_app, db, shop_orders
from app.mailer import MailError
from app.models import AdminUser, Order, Product, ShopWithdrawal, SIZE_ADULT

sent, broken = [], False
def fake_send(to, subject, body, reply_to=None, attachments=()):
    if broken: raise MailError("няма поща")
    sent.append((to, subject, body, list(attachments))); return True
shop_orders.send_email = fake_send
app = create_app()

def ok(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond: sys.exit(1)

with app.app_context():
    p = Product(name="Шапка", size_mode=SIZE_ADULT, price_adult_cents=1500)
    u = AdminUser(username="boss", display_name="Б", role="owner"); u.set_password("parola-12345")
    db.session.add_all([p, u]); db.session.commit(); pid = p.id
c = app.test_client()
cust = {"name": "Мария", "email": "M@example.com", "phone": "0888123456", "delivery": "pickup", "terms": True, "consent": True}
number = c.post("/api/shop/orders", json={"customer": cust, "items": [{"id": pid, "size": "M", "qty": 1}]}).get_json()["order"]["number"]
coach, client = sent[0], sent[1]
ok("ППП" in client[2] and "/withdrawal.html" in client[2], "имейл до клиента: ППП и линк за онлайн отказ")
ok(len(client[3]) == 2 and "7. Право на отказ" in client[3][0][1] and "Номер на заявката" in client[3][1][1] and "<" not in client[3][0][1], "условията и формулярът са прикачени като текст")
ok("НЕ приемайте пари в брой" in coach[2] and "Приемам" in coach[2] and "фактура" in coach[2], "имейл до треньора: готово предложение, без брой")

sent.clear()
url = "/api/shop/withdrawals"
r = c.post(url, json={"name": "", "contract": "", "email": "x"})
ok(r.status_code == 400 and set(r.get_json()["errors"]) == {"name", "contract", "email"}, "празна форма се връща с грешки")
ok(c.post(url, json=[1]).status_code == 400 and c.post(url, data="x").status_code == 400, "невалидно тяло -> 400")
good = {"name": "Мария", "contract": "№ " + number, "email": "m@example.com", "items": ""}
r = c.post(url, json=good); d = r.get_json()
ok(r.status_code == 201 and d["emailed"], "отказът се приема и потвърждава")
ok(sent[0][0] == "m@example.com" and d["submitted"] in sent[0][2] and number in sent[0][2] and "цялата поръчка" in sent[0][2], "потвърждението има съдържание, дата и час")
ok(sent[1][0] == "coach@e.bg" and number in sent[1][2], "треньорът е известен")
c.post(url, json={**good, "email": "drug@example.com"})
with app.app_context():
    a, b = ShopWithdrawal.query.order_by(ShopWithdrawal.id).all()
    ok(a.order_id is not None and b.order_id is None, "свързва се само при съвпадащи номер и имейл")
c.post(url, json={**good, "website": "bot"})
broken = True
r = c.post(url, json={**good, "contract": "шапка, миналата седмица"})
ok(r.status_code == 201 and r.get_json()["emailed"] is False, "без поща отказът пак се записва")
broken = False

adm = "/api/admin/shop/withdrawals"
ok(c.get(adm).status_code in (401, 403), "отказите не се виждат без вход")
c.post("/api/auth/login", json={"username": "boss", "password": "parola-12345"})
with c.session_transaction() as s: c.environ_base["HTTP_X_CSRF_TOKEN"] = s["csrf"]
rows = c.get(adm).get_json()["withdrawals"]
ok(len(rows) == 3, "админът вижда трите отказа (ботът не е записан)")
bad = next(w for w in rows if w["customer_notified"] is False)
ok(c.post(f"{adm}/{bad['id']}/resend", json={}).get_json()["withdrawal"]["customer_notified"], "повторно потвърждение")
ok(c.patch(f"{adm}/{bad['id']}", json={"handled": True}).get_json()["withdrawal"]["handled_at"], "отбелязване като обработен")
ok(c.get(adm).get_json()["withdrawals"][-1]["id"] == bad["id"], "обработените са последни")
with app.app_context(): oid = Order.query.one().id
c.delete(f"/api/admin/shop/orders/{oid}")
ok(len(c.get(adm).get_json()["withdrawals"]) == 2, "с поръчката се трие и отказът ѝ")

shop = c.get("/shop").get_data(as_text=True)
ok("Откажете се от договора тук" in shop and "Законова гаранция" in shop and "ППП" in shop, "магазинът показва отказ, гаранция и ППП")
ok("Потвърждавам отказа" in c.get("/withdrawal.html").get_data(as_text=True), "страницата за отказ се отваря")
terms = c.get("/shop-terms.html").get_data(as_text=True)
ok("в брой в Академията" not in terms and "пощенски паричен превод" in terms, "условията са без плащане в брой")
print("Всички проверки минаха.")
