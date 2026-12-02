#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Telegram-бот для сбора заявок.

Сценарий: клиент нажимает «Оставить заявку», отвечает на три вопроса,
проверяет данные и отправляет. Заявка сохраняется в SQLite и приходит
администратору в чат.

Запуск:
    1. Скопируй .env.example в .env и вставь токен от @BotFather.
    2. python bot.py

Переменные окружения:
    BOT_TOKEN — токен бота (обязательно)
    ADMIN_ID  — Telegram ID владельца, куда приходят заявки
    DB_PATH   — путь к файлу базы (по умолчанию data/bot.db)
"""

from __future__ import annotations

import asyncio
import html
import logging
import os
import re
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dotenv import load_dotenv

from db import Storage

load_dotenv()  # подхватывает .env рядом с bot.py

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("bot")

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
DB_PATH = os.getenv("DB_PATH", "data/bot.db")

router = Router()
storage = Storage(DB_PATH)


class Form(StatesGroup):
    """Шаги формы заявки."""

    name = State()
    phone = State()
    comment = State()
    confirm = State()


# ---------------------------------------------------------------- клавиатуры


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📝 Оставить заявку", callback_data="order")],
            [InlineKeyboardButton(text="🛠 Что умею", callback_data="services")],
            [InlineKeyboardButton(text="💬 Связаться", callback_data="contact")],
        ]
    )


def cancel_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")]]
    )


def skip_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Пропустить", callback_data="skip_comment")]]
    )


def confirm_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Отправить", callback_data="send")],
            [InlineKeyboardButton(text="✏️ Заполнить заново", callback_data="restart")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")],
        ]
    )


# ---------------------------------------------------------------- утилиты


def clean_name(raw: str) -> str | None:
    """Имя: 2–64 символа, без цифр и мусора."""
    name = " ".join(raw.split())
    if not 2 <= len(name) <= 64:
        return None
    if re.search(r"\d", name):
        return None
    return name


def clean_phone(raw: str) -> str | None:
    """Телефон: 10–15 цифр, приводим к виду +7 999 123-45-67, если это РФ."""
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 11 and digits.startswith("8"):
        digits = "7" + digits[1:]
    if not 10 <= len(digits) <= 15:
        return None
    if len(digits) == 11 and digits.startswith("7"):
        return f"+7 {digits[1:4]} {digits[4:7]}-{digits[7:9]}-{digits[9:11]}"
    return "+" + digits


def clean_comment(raw: str) -> str:
    return " ".join(raw.split())[:500]


def card(request_id: int, name: str, phone: str, comment: str, username: str | None) -> str:
    """Текст заявки для администратора."""
    contact = f"@{username}" if username else "без username"
    lines = [
        f"<b>Новая заявка №{request_id}</b>",
        f"Имя: {html.escape(name)}",
        f"Телефон: {html.escape(phone)}",
        f"Клиент: {html.escape(contact)}",
    ]
    if comment:
        lines.append(f"Комментарий: {html.escape(comment)}")
    return "\n".join(lines)


# ---------------------------------------------------------------- обработчики


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "Здравствуйте! Это демо-бот для сбора заявок.\n\n"
        "Нажмите «Оставить заявку» — я задам три вопроса и передам её владельцу.",
        reply_markup=main_menu(),
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "Команды:\n"
        "/start — меню\n"
        "/cancel — сбросить заполнение\n"
        "/zayavki — последние заявки (только для владельца)",
    )


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Заполнение отменено.", reply_markup=main_menu())


@router.message(Command("zayavki"))
async def admin_requests(message: Message) -> None:
    if not ADMIN_ID or message.from_user.id != ADMIN_ID:
        await message.answer("Команда доступна только владельцу бота.")
        return

    rows = storage.recent(10)
    if not rows:
        await message.answer("Заявок пока нет.")
        return

    chunks = [f"<b>Последние заявки</b> (всего: {storage.count()})\n"]
    for item in rows:
        chunks.append(
            f"\n<b>№{item.id}</b> · {html.escape(item.created_at)}\n"
            f"{html.escape(item.name)} · {html.escape(item.phone)}\n"
            f"{html.escape(item.comment or 'без комментария')}"
        )
    await message.answer("\n".join(chunks))


@router.callback_query(F.data == "services")
async def show_services(callback: CallbackQuery) -> None:
    await callback.message.edit_text(
        "Что делает этот бот:\n\n"
        "• принимает заявки по шагам, без «напишите нам в личку»;\n"
        "• проверяет имя и телефон, отсекает мусор;\n"
        "• сохраняет заявки в базу и присылает владельцу;\n"
        "• владелец смотрит историю командой /zayavki.\n\n"
        "Меняются вопросы, тексты и получатель — логика остаётся.",
        reply_markup=main_menu(),
    )
    await callback.answer()


@router.callback_query(F.data == "contact")
async def show_contact(callback: CallbackQuery) -> None:
    await callback.message.edit_text(
        "Связаться: @username_владельца\n"
        "(в демо-версии это заглушка — вставь свой контакт)",
        reply_markup=main_menu(),
    )
    await callback.answer()


@router.callback_query(F.data == "order")
async def start_form(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(Form.name)
    await callback.message.edit_text(
        "Шаг 1 из 3. Как вас зовут?",
        reply_markup=cancel_menu(),
    )
    await callback.answer()


@router.callback_query(F.data == "cancel", StateFilter("*"))
async def cancel_form(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("Хорошо, заявка отменена.", reply_markup=main_menu())
    await callback.answer()


@router.message(Form.name)
async def form_name(message: Message, state: FSMContext) -> None:
    name = clean_name(message.text or "")
    if not name:
        await message.answer("Введите имя буквами, от 2 до 64 символов.")
        return
    await state.update_data(name=name)
    await state.set_state(Form.phone)
    await message.answer(
        f"Приятно познакомиться, {html.escape(name)}!\nШаг 2 из 3. Телефон для связи?",
        reply_markup=cancel_menu(),
    )


@router.message(Form.phone)
async def form_phone(message: Message, state: FSMContext) -> None:
    phone = clean_phone(message.text or "")
    if not phone:
        await message.answer("Похоже, это не телефон. Введите номер, например +7 999 123-45-67.")
        return
    await state.update_data(phone=phone)
    await state.set_state(Form.comment)
    await message.answer(
        "Шаг 3 из 3. Коротко опишите задачу.\n"
        "Если нечего добавить — нажмите «Пропустить».",
        reply_markup=skip_menu(),
    )


@router.callback_query(F.data == "skip_comment", Form.comment)
async def skip_comment(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(comment="")
    await show_summary(callback.message, state, edit=True)
    await callback.answer()


@router.message(Form.comment)
async def form_comment(message: Message, state: FSMContext) -> None:
    await state.update_data(comment=clean_comment(message.text or ""))
    await show_summary(message, state, edit=False)


async def show_summary(message: Message, state: FSMContext, edit: bool) -> None:
    data = await state.get_data()
    await state.set_state(Form.confirm)
    text = (
        "<b>Проверьте заявку</b>\n\n"
        f"Имя: {html.escape(data['name'])}\n"
        f"Телефон: {html.escape(data['phone'])}\n"
        f"Комментарий: {html.escape(data.get('comment') or '—')}"
    )
    if edit:
        await message.edit_text(text, reply_markup=confirm_menu())
    else:
        await message.answer(text, reply_markup=confirm_menu())


@router.callback_query(F.data == "restart", Form.confirm)
async def restart_form(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(Form.name)
    await callback.message.edit_text("Шаг 1 из 3. Как вас зовут?", reply_markup=cancel_menu())
    await callback.answer()


@router.callback_query(F.data == "send", Form.confirm)
async def send_request(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    user = callback.from_user
    request_id = storage.add(
        user_id=user.id,
        username=user.username,
        name=data["name"],
        phone=data["phone"],
        comment=data.get("comment", ""),
    )
    await state.clear()
    await callback.message.edit_text(
        f"Заявка №{request_id} принята ✅\n"
        "Владелец получил её и свяжется с вами.",
        reply_markup=main_menu(),
    )
    await callback.answer("Отправлено")

    if ADMIN_ID:
        try:
            await bot.send_message(
                ADMIN_ID,
                card(request_id, data["name"], data["phone"], data.get("comment", ""), user.username),
            )
        except Exception as exc:  # админ мог не начать диалог с ботом
            log.warning("Не удалось отправить заявку админу: %s", exc)


@router.message()
async def fallback(message: Message) -> None:
    await message.answer("Не понял. Нажмите /start, чтобы открыть меню.")


# ---------------------------------------------------------------- запуск


async def main() -> None:
    if not BOT_TOKEN:
        raise SystemExit(
            "Не задан BOT_TOKEN. Скопируйте .env.example в .env и вставьте токен от @BotFather."
        )

    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dispatcher = Dispatcher()
    dispatcher.include_router(router)

    log.info("Бот запущен. Заявки: %s", Path(DB_PATH).resolve())
    try:
        await dispatcher.start_polling(bot)
    finally:
        storage.close()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit) as exc:
        log.info("Остановлено: %s", exc)
