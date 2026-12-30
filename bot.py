import asyncio
import os
from datetime import datetime, timedelta

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import (
    Message, CallbackQuery,
    LabeledPrice, PreCheckoutQuery,
    InlineKeyboardMarkup, InlineKeyboardButton
)
from aiogram.enums import ParseMode

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
CHANNEL_ID = os.getenv("CHANNEL_ID", "")

bot = Bot(token=BOT_TOKEN, parse_mode=ParseMode.HTML)
dp = Dispatcher()

auction = {
    "active": False,
    "leader_id": None,
    "leader_name": None,
    "leader_bid": 0,
    "bid_price": 0,
    "duration_min": 0,
    "ends_at": None,
    "item": "",
    "item_price": "",
    "message_id": None,
    "timer_task": None
}

def format_time(seconds: int) -> str:
    if seconds >= 60:
        minutes, sec = divmod(seconds, 60)
        if sec == 0:
            return f"{minutes} мин"
        return f"{minutes} мин {sec} сек"
    return f"{seconds} сек"

def build_text(show_seconds: bool = False) -> str:
    remaining = int((auction["ends_at"] - datetime.now()).total_seconds())
    if remaining < 0:
        remaining = 0

    if auction["leader_id"]:
        leader_part = (
            f"Новый лидер: <a href='tg://user?id={auction['leader_id']}'>{auction['leader_name']}</a>\n"
            f"Ставка: {auction['bid_price']} ⭐\n"
        )
    else:
        leader_part = "Лидер пока не определён.\n"

    if show_seconds:
        timer_part = f"⏳ До конца ивента: <b>{remaining} сек</b>"
    else:
        timer_part = f"⏳ До конца ивента: <b>{format_time(remaining)}</b>"

    return (
        f"🐸 <b>Перебито!</b>\n\n"
        f"{leader_part}"
        f"{timer_part}\n"
        f"Стоимость приза: {auction['item_price']} ⭐\n"
        f"Приз: <b>{auction['item']}</b>"
    )

def kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Сделать ставку ⭐", callback_data="bid")]
    ])

async def safe_edit(text: str):
    if not auction["message_id"]:
        return
    try:
        if CHANNEL_ID:
            await bot.edit_message_text(
                chat_id=CHANNEL_ID,
                message_id=auction["message_id"],
                text=text,
                reply_markup=kb()
            )
    except Exception:
        pass

async def end_auction():
    auction["active"] = False
    if auction["timer_task"]:
        auction["timer_task"].cancel()

    if auction["leader_id"]:
        text = (
            f"🏆 <b>Аукцион завершён!</b>\n\n"
            f"Победитель: <a href='tg://user?id={auction['leader_id']}'>{auction['leader_name']}</a>\n"
            f"Ставка: {auction['bid_price']} ⭐\n"
            f"Приз: <b>{auction['item']}</b>"
        )
    else:
        text = "😔 Аукцион завершён без победителя."

    if CHANNEL_ID and auction["message_id"]:
        try:
            await bot.edit_message_text(
                chat_id=CHANNEL_ID,
                message_id=auction["message_id"],
                text=text
            )
        except Exception:
            await bot.send_message(CHANNEL_ID, text)
    else:
        await bot.send_message(ADMIN_ID, text)

async def countdown_loop():
    while auction["active"]:
        if auction["ends_at"]:
            remaining = int((auction["ends_at"] - datetime.now()).total_seconds())
            if remaining <= 0:
                await end_auction()
                break
            if remaining <= 30:
                await safe_edit(build_text(show_seconds=True))
                await asyncio.sleep(2)
            else:
                await asyncio.sleep(1)
        else:
            await asyncio.sleep(1)

@dp.message(Command("start_auction"))
async def start_auction(message: Message):
    if message.from_user.id != ADMIN_ID:
        await message.reply("⛔ Только админ может запускать аукцион.")
        return

    parts = message.text.split(maxsplit=4)
    if len(parts) < 5:
        await message.reply(
            "Использование: /start_auction <минут> <цена_ставки> <название_приза> <стоимость_приза>\n"
            "Пример: /start_auction 5 10 NFT-подарок 600"
        )
        return

    try:
        minutes = int(parts[1])
        bid_price = int(parts[2])
    except ValueError:
        await message.reply("Минуты и цена ставки должны быть числами.")
        return

    item = parts[3]
    item_price = parts[4]

    auction.update({
        "active": True,
        "leader_id": None,
        "leader_name": None,
        "leader_bid": 0,
        "bid_price": bid_price,
        "duration_min": minutes,
        "ends_at": datetime.now() + timedelta(minutes=minutes),
        "item": item,
        "item_price": item_price,
        "message_id": None,
        "timer_task": None
    })

    text = (
        f"🎉 <b>Аукцион начался!</b>\n\n"
        f"Приз: <b>{item}</b> (стоимость {item_price} ⭐)\n"
        f"Цена ставки: {bid_price} ⭐\n"
        f"Время: {minutes} мин\n\n"
        f"Чтобы сделать ставку, нажми кнопку ниже и оплати {bid_price} ⭐."
    )

    if CHANNEL_ID:
        sent = await bot.send_message(CHANNEL_ID, text, reply_markup=kb())
    else:
        sent = await message.answer(text, reply_markup=kb())

    auction["message_id"] = sent.message_id
    auction["timer_task"] = asyncio.create_task(countdown_loop())

@dp.callback_query(F.data == "bid")
async def bid_callback(callback: CallbackQuery):
    if not auction["active"]:
        await callback.answer("Аукцион не активен.", show_alert=True)
        return

    prices = [LabeledPrice(label="Ставка", amount=auction["bid_price"] * 100)]

    await bot.send_invoice(
        chat_id=callback.from_user.id,
        title=f"Ставка на {auction['item']}",
        description=f"Цена ставки: {auction['bid_price']} ⭐",
        payload=f"bid_{callback.from_user.id}_{auction['bid_price']}",
        provider_token="",
        currency="XTR",
        prices=prices
    )
    await callback.answer()

@dp.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery):
    await bot.answer_pre_checkout_query(query.id, ok=True)

@dp.message(F.successful_payment)
async def successful_payment(message: Message):
    if not auction["active"]:
        await message.answer("Аукцион уже завершён, но оплата прошла.")
        return

    bid = message.successful_payment.total_amount // 100
    user = message.from_user

    if bid != auction["bid_price"]:
        await message.answer(f"Неверная сумма. Нужно ровно {auction['bid_price']} ⭐")
        return

    auction["leader_id"] = user.id
    auction["leader_name"] = user.full_name
    auction["leader_bid"] = bid
    auction["ends_at"] = datetime.now() + timedelta(minutes=auction["duration_min"])

    await safe_edit(build_text(show_seconds=False))

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
