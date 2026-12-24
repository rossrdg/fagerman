"""Онлайн отказ от договор (чл. 52а ЗЗП): проверка, запис и имейли.

Купувачът попълва изявлението на /withdrawal.html, преглежда го и натиска „Потвърждавам отказа“.
Записваме точния час и веднага пращаме потвърждение със съдържанието на изявлението.
Отказът се приема винаги: непознат номер или друг имейл не го спират, само не се свързва с поръчка.
"""
from flask import current_app

from app import db
from app.models import Order, ShopWithdrawal, utcnow
from app.shop_orders import EMAIL_RE, _attempt, _clean, _coach_address
from app.shop_reports import to_local

FIELDS = (("name", 100), ("contract", 200), ("email", 150), ("items", 500))


def validate_withdrawal(payload):
    """(данни, грешки по полета). „items“ е по желание: празно = отказ от цялата поръчка."""
    data = payload if isinstance(payload, dict) else {}
    cleaned, errors = {}, {}
    for field, limit in FIELDS:
        value = _clean(data.get(field), limit) or ""
        if len(value) > limit:
            errors[field] = f"Текстът е твърде дълъг (до {limit} знака)."
        cleaned[field] = value
    if len(cleaned["name"]) < 2:
        errors["name"] = "Въведете име."
    if len(cleaned["contract"]) < 3:
        errors["contract"] = "Въведете номер на заявката или опишете поръчката."
    if "email" not in errors and not EMAIL_RE.match(cleaned["email"]):
        errors["email"] = "Въведете валиден имейл адрес."
    return cleaned, errors


def _find_order(data):
    """Поръчката със същия номер И същия имейл; иначе None (треньорът я намира ръчно)."""
    number = data["contract"].replace("№", "").strip()
    order = Order.query.filter_by(number=number).first()
    return order if order is not None and order.email.lower() == data["email"].lower() else None


def create_withdrawal(data):
    order = _find_order(data)
    row = ShopWithdrawal(
        customer_name=data["name"], contract_ref=data["contract"], email=data["email"], items=data["items"],
        order_id=order.id if order else None, created_at=utcnow(),
    )
    db.session.add(row)
    db.session.commit()
    return row


def submitted_text(row):
    return f"{to_local(row.created_at):%d.%m.%Y г., %H:%M:%S} ч."


def _statement(row):
    return (
        "С настоящото уведомявам, че се отказвам от сключения от мен договор за покупка.\n"
        f"  Име: {row.customer_name}\n"
        f"  Договор (номер на заявката или описание): {row.contract_ref}\n"
        f"  Артикули: {row.items or 'цялата поръчка'}\n"
        f"  Имейл за потвърждение: {row.email}\n"
    )


def build_customer_email(row):
    subject = "Получихме Вашия отказ от договор — Футболна Академия Герман"
    body = (
        f"Здравейте {row.customer_name},\n\n"
        "Потвърждаваме, че получихме Вашия отказ от договор.\n\n"
        f"Дата и час на подаване: {submitted_text(row)} (българско време)\n\n"
        "Съдържание на изявлението:\n" + _statement(row) + "\n"
        "Какво следва:\n"
        "  • Изпратете стоката до 14 дни от датата на отказа на адрес: с. Герман 1186, р-н Панчарево, "
        "Столична община, ул. „Патриарх Герман“ № 81Б, или я предайте лично след уговорка. "
        "Разходите за връщането са за Ваша сметка.\n"
        "  • Ще възстановим платеното до 14 дни от получаването на отказа, като можем да изчакаме "
        "стоката или доказателство, че е изпратена. Ще се свържем с Вас, за да уточним как.\n"
        "  • Правото на отказ не се прилага за артикули, изработени с име и/или номер по Ваша поръчка.\n\n"
        "Запазете този имейл. Ако не сте подавали отказ, моля, отговорете ни.\n\n"
        "Футболна Академия Герман\n"
        "info@fa-german.eu | +359 887 314 158\n"
    )
    return subject, body


def build_coach_email(row):
    subject = f"ОТКАЗ от договор — {row.customer_name}, {row.contract_ref}"
    linked = (f"Свързан с поръчка № {row.order.number}." if row.order
              else "Не е намерена поръчка с този номер и имейл — проверете ръчно в „Поръчки“.")
    body = (
        f"Подаден е отказ от договор на {submitted_text(row)}\n\n" + _statement(row) + f"\n{linked}\n\n"
        "Срокове: парите се възстановяват до 14 дни от подаването (може да изчакате стоката или "
        "доказателство за изпращането ѝ). Връщайте по банков път, не в брой.\n"
        "Отбележете отказа като обработен в админ „Поръчки“.\n"
    )
    return subject, body


def send_customer_email(row):
    row.customer_notified = _attempt(row, row.email, build_customer_email(row))
    db.session.commit()
    return row.customer_notified


def notify(row):
    send_customer_email(row)  # първо клиентът: потвърждението има законов срок
    row.coach_notified = _attempt(row, _coach_address(), build_coach_email(row), reply_to=row.email)
    db.session.commit()


def delete_for_order(order_id):
    ShopWithdrawal.query.filter_by(order_id=order_id).delete()


def delete_before(naive_utc):
    ShopWithdrawal.query.filter(ShopWithdrawal.created_at < naive_utc).delete()


def log_failure(row):
    current_app.logger.exception("Отказ %s: грешка при изпращане на имейлите.", row.number)
