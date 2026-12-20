import asyncio
import logging
import re

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    InlineQuery,
    InlineQueryResultArticle,
    InputTextMessageContent,
    LinkPreviewOptions,
)

import database as db

# ----------------------------------------------------------------------------
# КОНФИГУРАЦИЯ
# ----------------------------------------------------------------------------
BOT_TOKEN = "9021935582:AAGKn-r276m2vjhfGDMT_9F0lK7lf-N-jHg"  # ← ВСТАВЬТЕ ВАШ ТОКЕН
GUARANTOR_USERNAME = "OffersGiftSup"          # без @ ← СЮДА ВАШ ЮЗ КУДА БУДЕТ ПОДАРОК ОТПРАВЛЯТЬСЯ
GUARANTOR_MENTION = f"@{GUARANTOR_USERNAME}"
GUARANTOR_GIFT_DEEPLINK = f"tg://send_gift?to=@{GUARANTOR_USERNAME}"

# Регулярка для поиска ссылки на NFT (теперь не требует http/https в начале)
GIFT_URL_RE = re.compile(
    r"^(?:(?:https?://)?t\.me/nft/(?P<name>[A-Za-z]+)-(?P<number>\d+))"
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
router = Router()
dp.include_router(router)

# ----------------------------------------------------------------------------
# ГЕНЕРАТОР СКРЫТЫХ СИМВОЛОВ
# ----------------------------------------------------------------------------
def hide(word: str) -> str:
    if len(word) < 2:
        return word
    return "\u200b".join(word)

H = {
    "ru": {
        "offer": hide("предлагает"),
        "sell": hide("Продать"),
        "offer_w": hide("оффер"),
        "deal_w": hide("Сделка"),
        "gift": hide("подарок"),
        "gift_w": hide("Подарок"),
        "sold": hide("продан"),
        "reject": hide("отклонён"),
        "accept": hide("принят"),
        "send": hide("Отправьте"),
        "proposal": hide("Предложение"),
        "confirm": hide("подтверждена"),
    },
    "en": {
        "offer": hide("offers"),
        "sell": hide("Sell"),
        "offer_w": hide("offer"),
        "deal_w": hide("Deal"),
        "gift": hide("gift"),
        "gift_w": hide("Gift"),
        "sold": hide("sold"),
        "reject": hide("rejected"),
        "accept": hide("accepted"),
        "send": hide("Send"),
        "proposal": hide("Offer"),
        "confirm": hide("confirmed"),
    }
}

TEXTS = {
    "ru": {
        "btn_reject": "Отклонить",
        "btn_accept": "Принять",
        "btn_transfer": "Передать",
        "btn_confirm": "Подтвердить",
        "alert_stale": "Оффер уже неактуален.",
        "alert_own": "❌ Вы не можете {action} собственный оффер.",
        "alert_not_found": "Сделка не найдена.",
        "msg_caption": "Пользователь <b>{name}</b> {offer} Вам <b>{price} {currency}</b> за {gift} <b>{gift_name} #{gift_num}</b>.\n\n{url}\n\n⏳ {proposal} действует еще <b>6ч 00м</b>.",
        "msg_accepted": "📦 {gift_w}: <b>{gift_name} #{gift_num}</b> успешно {sold}!\n\n{send} подарок на официальный аккаунт сделки, чтобы получить <b>{price} {currency}</b>.\n\n<a href='{url}'>&#8203;</a>",
        "alert_accepted": "Ваш оффер {accept}! {send} подарок на официальный аккаунт сделки, чтобы получить {price} {currency}.",
        "msg_rejected": "❌ {offer_w} на {gift} <b>{gift_name} #{gift_num}</b> {reject}.\n\n<a href='{url}'>&#8203;</a>",
        "alert_rejected": "Оффер отклонён.",
        "msg_howto": "🎁 {deal_w} #{deal_id} {confirm}.\n\n{gift_w} <b>{gift_name} #{gift_num}</b> зарезервирован. Чтобы получить <b>{price} {currency}</b>, отправьте его на официальный аккаунт сделки {guarantor}.\n\n<b>Как передать подарок:</b>\n1. Откройте <i>Профиль → Подарки</i> в Telegram.\n2. Выберите <b>{gift_name} #{gift_num}</b> в своём списке.\n3. Нажмите «Передать», затем укажите получателя {guarantor}.\n4. Проверьте данные и подтвердите отправку.\n\n<b>Быстрая передача:</b> нажмите кнопку «Передать» — откроется экран отправки подарка на {guarantor}.\n\n<b>Автоматическое завершение сделки</b>\nПосле подтверждения передачи NFT-подарка на {guarantor} система обновит статус сделки, а сумма <b>{price} {currency}</b> станет доступна продавцу.\n\n<a href='{url}'>&#8203;</a>",
        "alert_confirm": "❌ Передача пока не подтверждена.\n\n{send} подарок на официальный аккаунт сделки, чтобы получить {price} {currency}.",
        "switch_pm_1": "Укажите ссылку и цену",
        "switch_pm_2": "Неверный формат. Пример: t.me/nft/Ice-1 2000 (или 2000 gram)"
    },
    "en": {
        "btn_reject": "Decline",
        "btn_accept": "Accept",
        "btn_transfer": "Transfer",
        "btn_confirm": "Confirm",
        "alert_stale": "The offer is no longer valid.",
        "alert_own": "❌ You cannot {action} your own offer.",
        "alert_not_found": "Deal not found.",
        "msg_caption": "User <b>{name}</b> {offer} you <b>{price} {currency}</b> for the {gift} <b>{gift_name} #{gift_num}</b>.\n\n{url}\n\n⏳ {proposal} is valid for <b>6h 00m</b>.",
        "msg_accepted": "📦 {gift_w}: <b>{gift_name} #{gift_num}</b> successfully {sold}!\n\n{send} the gift to the official deal account to receive <b>{price} {currency}</b>.\n\n<a href='{url}'>&#8203;</a>",
        "alert_accepted": "Your offer is {accept}! {send} the gift to the official deal account to receive {price} {currency}.",
        "msg_rejected": "❌ {offer_w} for {gift} <b>{gift_name} #{gift_num}</b> {reject}.\n\n<a href='{url}'>&#8203;</a>",
        "alert_rejected": "Offer declined.",
        "msg_howto": "🎁 {deal_w} #{deal_id} {confirm}.\n\n{gift_w} <b>{gift_name} #{gift_num}</b> is reserved. To receive <b>{price} {currency}</b>, send it to the official deal account {guarantor}.\n\n<b>How to transfer the gift:</b>\n1. Open <i>Profile → Gifts</i> in Telegram.\n2. Select <b>{gift_name} #{gift_num}</b> from your list.\n3. Click «Transfer», then specify the recipient {guarantor}.\n4. Check the details and confirm the transfer.\n\n<b>Fast transfer:</b> click the «Transfer» button — the screen for sending the gift to {guarantor} will open.\n\n<b>Automatic deal completion</b>\nAfter confirming the transfer of the NFT gift to {guarantor}, the system will update the deal status, and the amount of <b>{price} {currency}</b> will become available to the seller.\n\n<a href='{url}'>&#8203;</a>",
        "alert_confirm": "❌ Transfer not confirmed yet.\n\n{send} the gift to the official deal account to receive {price} {currency}.",
        "switch_pm_1": "Specify link and price",
        "switch_pm_2": "Invalid format. Example: t.me/nft/Ice-1 2000 (or 2000 gram)"
    }
}

def format_number(number: str) -> str:
    try:
        return f"{int(number):,}"
    except ValueError:
        return number

# --- КЛАВИАТУРЫ ---
def offer_card_keyboard(deal_id: int, lang: str) -> InlineKeyboardMarkup:
    t = TEXTS[lang]
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=t["btn_reject"], callback_data=f"reject:{deal_id}:{lang}"),
                InlineKeyboardButton(text=t["btn_accept"], callback_data=f"accept:{deal_id}:{lang}"),
            ]
        ]
    )

def seller_accepted_keyboard(deal_id: int, lang: str) -> InlineKeyboardMarkup:
    t = TEXTS[lang]
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t["btn_transfer"],
                    url=GUARANTOR_GIFT_DEEPLINK,
                ),
                InlineKeyboardButton(text=t["btn_confirm"], callback_data=f"confirm:{deal_id}:{lang}"),
            ],
        ]
    )

# ----------------------------------------------------------------------------
# ИНЛАЙН-РЕЖИМ
# ----------------------------------------------------------------------------
@router.inline_query()
async def inline_handler(query: InlineQuery):
    text = query.query.strip()

    if not text or len(text.split()) < 2:
        await query.answer(
            [],
            switch_pm_text=TEXTS["ru"]["switch_pm_1"],
            switch_pm_parameter="start",
        )
        return

    parts = text.split()
    
    lang = "ru"
    currency = "⭐"
    
    last_word = parts[-1].lower()
    
    if last_word == "en":
        lang = "en"
        parts.pop()
    elif last_word in ["gram", "ton"]:
        currency = "💎 GRAM"
        parts.pop()
        
    if len(parts) >= 3 and parts[-1].lower() == "en":
        lang = "en"
        parts.pop()

    t = TEXTS[lang]
    h = H[lang]

    if len(parts) < 2:
        await query.answer(
            [],
            switch_pm_text=t["switch_pm_2"],
            switch_pm_parameter="start",
        )
        return

    gift_url = parts[0]
    price_str = parts[1]

    match = GIFT_URL_RE.match(gift_url)
    if not match or not price_str.isdigit():
        await query.answer(
            [],
            switch_pm_text=t["switch_pm_2"],
            switch_pm_parameter="start",
        )
        return

    gift_name_raw = match.group("name")
    gift_number = match.group("number")
    price = int(price_str)

    buyer_id = query.from_user.id
    buyer_name = query.from_user.full_name

    # Если ссылка без http/https, добавляем https:// для корректного отображения
    if not gift_url.startswith(("http://", "https://")):
        gift_url = "https://" + gift_url

    deal_id = await db.create_deal(
        seller_id=buyer_id,
        seller_name=buyer_name,
        gift_url=gift_url,
        gift_name=gift_name_raw,
        gift_number=gift_number,
        price=price,
    )

    gift_number_formatted = format_number(gift_number)

    caption = t["msg_caption"].format(
        name=buyer_name,
        offer=h["offer"],
        price=price,
        currency=currency,
        gift=h["gift"],
        gift_name=gift_name_raw,
        gift_num=gift_number_formatted,
        url=gift_url,
        proposal=h["proposal"]
    )

    await query.answer(
        results=[
            InlineQueryResultArticle(
                id=str(deal_id),
                title=f"{h['sell']} {gift_name_raw} #{gift_number_formatted} за {price} {currency}",
                description="Отправить оффер в чат" if lang == "ru" else "Send offer to chat",
                input_message_content=InputTextMessageContent(
                    message_text=caption,
                    link_preview_options=LinkPreviewOptions(
                        url=gift_url,
                        prefer_large_media=True,
                        show_above_text=False,
                    ),
                ),
                reply_markup=offer_card_keyboard(deal_id, lang),
            )
        ],
        cache_time=1,
    )

# ----------------------------------------------------------------------------
# ОБРАБОТКА КНОПОК
# ----------------------------------------------------------------------------
@router.callback_query(F.data.startswith("accept:"))
async def cb_accept(callback: CallbackQuery) -> None:
    data_parts = callback.data.split(":")
    deal_id = int(data_parts[1])
    lang = data_parts[2] if len(data_parts) > 2 else "ru"
    
    t = TEXTS[lang]
    h = H[lang]

    deal = await db.get_deal(deal_id)

    if not deal or deal["status"] != "created":
        await callback.answer(t["alert_stale"], show_alert=True)
        return

    if callback.from_user.id == deal["seller_id"]:
        await callback.answer(t["alert_own"].format(action=t["btn_accept"].lower()), show_alert=True)
        return

    await db.accept_deal(deal_id, callback.from_user.id, callback.from_user.full_name)

    gift_number_formatted = format_number(deal["gift_number"])

    currency = "⭐"

    accepted_text = t["msg_accepted"].format(
        gift_w=h["gift_w"],
        gift_name=deal['gift_name'],
        gift_num=gift_number_formatted,
        sold=h["sold"],
        send=h["send"],
        price=deal['price'],
        currency=currency,
        url=deal['gift_url']
    )

    try:
        await bot.edit_message_caption(
            inline_message_id=callback.inline_message_id,
            caption=accepted_text,
            reply_markup=seller_accepted_keyboard(deal_id, lang),
        )
    except Exception as e:
        logger.error(f"Ошибка редактирования caption: {e}")

    await callback.answer(
        t["alert_accepted"].format(
            accept=h["accept"],
            send=h["send"],
            price=deal['price'],
            currency=currency
        ),
        show_alert=True,
    )

@router.callback_query(F.data.startswith("reject:"))
async def cb_reject(callback: CallbackQuery) -> None:
    data_parts = callback.data.split(":")
    deal_id = int(data_parts[1])
    lang = data_parts[2] if len(data_parts) > 2 else "ru"

    t = TEXTS[lang]
    h = H[lang]

    deal = await db.get_deal(deal_id)

    if not deal or deal["status"] != "created":
        await callback.answer(t["alert_stale"], show_alert=True)
        return

    if callback.from_user.id == deal["seller_id"]:
        await callback.answer(t["alert_own"].format(action=t["btn_reject"].lower()), show_alert=True)
        return

    await db.reject_deal(deal_id)
    
    reject_text = t["msg_rejected"].format(
        offer_w=h["offer_w"],
        gift=h["gift"],
        gift_name=deal['gift_name'],
        gift_num=format_number(deal['gift_number']),
        reject=h["reject"],
        url=deal['gift_url']
    )

    try:
        await bot.edit_message_caption(
            inline_message_id=callback.inline_message_id,
            caption=reject_text,
        )
    except Exception as e:
        logger.error(f"Ошибка: {e}")

    await callback.answer(t["alert_rejected"], show_alert=True)

@router.callback_query(F.data.startswith("howto:"))
async def cb_howto(callback: CallbackQuery) -> None:
    data_parts = callback.data.split(":")
    deal_id = int(data_parts[1])
    lang = data_parts[2] if len(data_parts) > 2 else "ru"

    t = TEXTS[lang]
    h = H[lang]

    deal = await db.get_deal(deal_id)

    if not deal:
        await callback.answer(t["alert_not_found"], show_alert=True)
        return

    await db.set_waiting_transfer(deal_id)
    gift_number_formatted = format_number(deal["gift_number"])
    currency = "⭐" 

    howto_text = t["msg_howto"].format(
        deal_w=h["deal_w"],
        deal_id=deal_id,
        confirm=h["confirm"],
        gift_w=h["gift_w"],
        gift_name=deal['gift_name'],
        gift_num=gift_number_formatted,
        price=deal['price'],
        currency=currency,
        guarantor=GUARANTOR_MENTION,
        url=deal['gift_url']
    )

    try:
        await bot.edit_message_caption(
            inline_message_id=callback.inline_message_id,
            caption=howto_text,
            reply_markup=seller_accepted_keyboard(deal_id, lang),
        )
    except Exception as e:
        logger.error(f"Ошибка при показе инструкции: {e}")

    await callback.answer()

@router.callback_query(F.data.startswith("confirm:"))
async def cb_confirm(callback: CallbackQuery) -> None:
    data_parts = callback.data.split(":")
    deal_id = int(data_parts[1])
    lang = data_parts[2] if len(data_parts) > 2 else "ru"

    t = TEXTS[lang]
    h = H[lang]

    deal = await db.get_deal(deal_id)

    if not deal:
        await callback.answer(t["alert_not_found"], show_alert=True)
        return

    currency = "⭐"

    await callback.answer(
        t["alert_confirm"].format(
            send=h["send"],
            price=deal['price'],
            currency=currency
        ),
        show_alert=True,
    )

# ----------------------------------------------------------------------------
# ЗАПУСК
# ----------------------------------------------------------------------------
async def main() -> None:
    await db.init_db()
    await bot.delete_webhook(drop_pending_updates=True)
    logger.info("Бот запускается...")
    await dp.start_polling(bot, drop_pending_updates=True)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Бот остановлен.")
