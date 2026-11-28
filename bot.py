"""
Liar's Bar Telegram bot  (aiogram 3.x + SQLite)
Ishga tushirish:  python bot.py
"""
import asyncio
import html
import logging
import os
import random
from collections import Counter
from dataclasses import dataclass, field

import aiosqlite
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatMemberStatus as CMS, ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    ChatMemberUpdated,
    InlineKeyboardButton as Btn,
    InlineKeyboardMarkup as Kb,
    Message,
)

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("liarsbar")

# ───────────────────────── CONFIG ─────────────────────────
TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x}
DB_PATH = os.getenv("DB_PATH", "liarsbar.db")
MIN_PLAYERS = int(os.getenv("MIN_PLAYERS", "2"))
MAX_PLAYERS = int(os.getenv("MAX_PLAYERS", "4"))  # shuncha odam yig'ilsa avto boshlanadi
REG_TIMEOUT = int(os.getenv("REG_TIMEOUT", "120"))  # ro'yxat vaqti (sek)
TURN_TIMEOUT = int(os.getenv("TURN_TIMEOUT", "60"))  # navbat vaqti (sek)

GROUPS = {"group", "supergroup"}
LANGS = {"uz": "🇺🇿 O'zbekcha", "ru": "🇷🇺 Русский", "en": "🇬🇧 English", "tr": "🇹🇷 Türkçe"}
MEDIA_KEYS = {
    "round": "🃏 Raund boshlanishi (bosh karta) — guruhda",
    "hand": "🎴 Kartalar rasmi — privatega",
    "shoot": "🔫 O'q otilmoqda",
    "safe": "😮‍💨 Omon qoldi",
    "dead": "💀 O'ldi",
    "win": "🏆 G'olib",
}
GL_PROMPT = (
    "🌐 Guruhda o'yin qaysi tilda bo'lsin?\n"
    "На каком языке играть в группе?\n"
    "Which language for the group game?\n"
    "Grupta oyun hangi dilde olsun?"
)
USER_PROMPT = "🌐 Tilni tanlang / Выберите язык / Choose language / Dil seçin"

bot: Bot = None  # type: ignore
BOT_USERNAME = ""
db: aiosqlite.Connection = None  # type: ignore

# ───────────────────────── TEXTS ─────────────────────────
T = {
    "uz": {
        "welcome": "👋 <b>Salom!</b>\nMen <b>Liar's Bar</b> rasmiy botiman.\n\n🃏 Aldash va ishonish o'yini — pastdagi tugmalardan foydalaning 👇",
        "btn_add": "➕ Guruhga qo'shish", "btn_groups": "👥 Guruhlar", "btn_news": "📰 Yangilik",
        "btn_help": "❓ Yordam", "btn_back": "⬅️ Orqaga", "empty": "Hozircha hech narsa yo'q.",
        "help": "❓ <b>Yordam</b>\n\n1️⃣ Botni guruhga qo'shing va admin qiling.\n2️⃣ Guruhda /game bosing va ro'yxatdan o'ting.\n3️⃣ Har raundda bosh karta aytiladi. Navbat sizga kelganda 1–3 ta karta tashlang (aldashingiz mumkin).\n4️⃣ Keyingi o'yinchi sizga ishonadi yoki «Ishonmaslik»ni bosadi.\n5️⃣ Aldagan (yoki noto'g'ri gumon qilgan) o'yinchi o'zini otadi 🔫\n🃏 Joker — istalgan karta o'rnida o'tadi.\n\nOxirgi tirik qolgan g'olib! 🏆\n\n<b>Buyruqlar:</b> /start /lang /profile",
        "profile": "👤 <b>Profil</b>\n\n🏷 Ism: {name}\n🎮 O'yinlar: {games}\n🏆 G'alabalar: {wins}\n🔫 Omon qolgan o'qlar: {survived}\n🕵️ Fosh qilingan yolg'onlar: {caught}",
        "need_admin": "⚠️ Menga <b>admin</b> huquqini bering (xabarlarni o'chirish huquqi bilan), aks holda o'yin ishlamaydi!",
        "ready": "✅ Rahmat, admin qildingiz! Endi /game bosib o'yinni boshlashingiz mumkin!",
        "admins_only": "🚫 Faqat adminlar uchun.",
        "reg_started": "🎮 <b>Ro'yxatdan o'tish boshlandi!</b>\n\nKamida {min}, ko'pi bilan {max} o'yinchi.",
        "reg_progress": "📝 <b>Ro'yxatdan o'tish davom etmoqda</b>\n\n<b>Ro'yxatdan o'tganlar:</b>\n{players}\n\nJami {n} ta odam.",
        "btn_join": "➕ Qo'shilish", "btn_view": "🃏 Karta ko'rish",
        "joined": "✅ Siz o'yinga qo'shildingiz!", "btn_back_group": "↩️ Guruhga qaytish",
        "already_joined": "Siz allaqachon ro'yxatdasiz ✅", "in_other_game": "Siz boshqa o'yinda ishtirok etyapsiz.",
        "no_game": "Bu guruhda hozir faol ro'yxat yo'q.", "game_running": "O'yin allaqachon ketyapti!",
        "reg_exists": "Ro'yxatdan o'tish allaqachon ochiq!", "reg_cancel": "❌ O'yinchilar yetarli emas, ro'yxat bekor qilindi.",
        "stopped": "🛑 O'yin to'xtatildi.",
        "game_started": "🎲 <b>O'yin boshlandi!</b>",
        "round_start": "🃏 <b>{n}-raund</b>\n\nBosh karta: <b>{card}</b>\nHamma shu kartani tashlashi kerak (yoki aldashi)!",
        "dealing": "🎴 Kartalar tarqatilmoqda... Botni (private) tekshiring.",
        "your_cards": "🎴 <b>Sizning kartalaringiz:</b>\n\n{cards}",
        "card_ace": "Ace", "card_king": "King", "card_queen": "Queen", "card_joker": "Joker",
        "turn_group": "👉 {mention}ning navbati — karta tashlash",
        "your_turn": "🎯 <b>Salom, hozir sizning navbatingiz!</b>\n\nBosh karta: <b>{card}</b>\nKarta tashlang (1–3 ta):\n\n{cards}",
        "btn_random": "🎲 Random", "btn_throw": "📤 Tashlash",
        "need_sel": "Kamida 1 ta karta tanlang!", "max3": "Bir vaqtda ko'pi bilan 3 ta karta!",
        "threw_private": "✅ Siz {n} ta karta tashladingiz.",
        "decide_group": "🎴 {thrower} {n} ta karta tashladi.\n👉 {mention}, ishonasizmi yoki karta tashlaysizmi?",
        "decide_private": "🎴 <b>{thrower}</b> {n} ta karta tashladi.\nBosh karta: <b>{card}</b>\n\nUnga ishonasizmi? 👇\n\n{cards}",
        "forced_call": "Sizda karta qolmadi — faqat «Ishonmaslik» mumkin.",
        "btn_play": "🎴 Karta tashlash", "btn_call": "🕵️ Ishonmaslik", "called_private": "🕵️ Siz ishonmadingiz.",
        "call_group": "🕵️ {caller} {thrower}ga ishonmadi!\n\nOchilgan kartalar: {cards}\nBosh karta: <b>{card}</b>\n\n{verdict}",
        "verdict_lie": "❌ Yolg'on! {name} o'zini otadi.", "verdict_true": "✅ Rost! {name} o'zini otadi.",
        "shoot": "🔫 {mention} o'zini otmoqda... <b>({n}/6)</b>",
        "safe": "😮‍💨 <b>Omon qoldi!</b> {mention} o'yinda qoladi.",
        "dead": "💀 <b>{mention} o'ldi!</b> Omadi kelmadi.",
        "win": "🏆 <b>G'olib: {mention}!</b>\n\nTabriklaymiz! 🎉",
        "timeout": "⏰ {mention} vaqtida harakat qilmadi — avtomatik tanlandi.",
    },
    "ru": {
        "welcome": "👋 <b>Привет!</b>\nЯ официальный бот <b>Liar's Bar</b>.\n\n🃏 Игра на блеф и доверие — используйте кнопки ниже 👇",
        "btn_add": "➕ Добавить в группу", "btn_groups": "👥 Группы", "btn_news": "📰 Новости",
        "btn_help": "❓ Помощь", "btn_back": "⬅️ Назад", "empty": "Пока ничего нет.",
        "help": "❓ <b>Помощь</b>\n\n1️⃣ Добавьте бота в группу и сделайте админом.\n2️⃣ В группе нажмите /game и зарегистрируйтесь.\n3️⃣ В каждом раунде называется главная карта. В свой ход бросьте 1–3 карты (можно блефовать).\n4️⃣ Следующий игрок верит вам или нажимает «Не верю».\n5️⃣ Соврал (или зря не поверил) — стреляет в себя 🔫\n🃏 Джокер заменяет любую карту.\n\nПобеждает последний выживший! 🏆\n\n<b>Команды:</b> /start /lang /profile",
        "profile": "👤 <b>Профиль</b>\n\n🏷 Имя: {name}\n🎮 Игры: {games}\n🏆 Победы: {wins}\n🔫 Пережитые выстрелы: {survived}\n🕵️ Раскрытая ложь: {caught}",
        "need_admin": "⚠️ Сделайте меня <b>админом</b> (с правом удалять сообщения), иначе игра не будет работать!",
        "ready": "✅ Спасибо, что сделали меня админом! Теперь нажмите /game, чтобы начать игру!",
        "admins_only": "🚫 Только для админов.",
        "reg_started": "🎮 <b>Регистрация началась!</b>\n\nОт {min} до {max} игроков.",
        "reg_progress": "📝 <b>Регистрация продолжается</b>\n\n<b>Зарегистрированы:</b>\n{players}\n\nВсего: {n}.",
        "btn_join": "➕ Присоединиться", "btn_view": "🃏 Посмотреть карты",
        "joined": "✅ Вы присоединились к игре!", "btn_back_group": "↩️ Вернуться в группу",
        "already_joined": "Вы уже в списке ✅", "in_other_game": "Вы участвуете в другой игре.",
        "no_game": "В этой группе сейчас нет активной регистрации.", "game_running": "Игра уже идёт!",
        "reg_exists": "Регистрация уже открыта!", "reg_cancel": "❌ Недостаточно игроков, регистрация отменена.",
        "stopped": "🛑 Игра остановлена.",
        "game_started": "🎲 <b>Игра началась!</b>",
        "round_start": "🃏 <b>Раунд {n}</b>\n\nГлавная карта: <b>{card}</b>\nВсе должны бросать эту карту (или блефовать)!",
        "dealing": "🎴 Раздаём карты... Проверьте бота (личные сообщения).",
        "your_cards": "🎴 <b>Ваши карты:</b>\n\n{cards}",
        "card_ace": "Туз", "card_king": "Король", "card_queen": "Дама", "card_joker": "Джокер",
        "turn_group": "👉 Ход {mention} — бросить карты",
        "your_turn": "🎯 <b>Привет, сейчас ваш ход!</b>\n\nГлавная карта: <b>{card}</b>\nВыберите 1–3 карты:\n\n{cards}",
        "btn_random": "🎲 Случайно", "btn_throw": "📤 Бросить",
        "need_sel": "Выберите хотя бы 1 карту!", "max3": "Не больше 3 карт за раз!",
        "threw_private": "✅ Вы бросили карт: {n}.",
        "decide_group": "🎴 {thrower} бросил(а) карт: {n}.\n👉 {mention}, вы верите или бросаете карты?",
        "decide_private": "🎴 <b>{thrower}</b> бросил(а) карт: {n}.\nГлавная карта: <b>{card}</b>\n\nВы ему/ей верите? 👇\n\n{cards}",
        "forced_call": "У вас не осталось карт — можно только «Не верю».",
        "btn_play": "🎴 Бросить карты", "btn_call": "🕵️ Не верю", "called_private": "🕵️ Вы не поверили.",
        "call_group": "🕵️ {caller} не поверил(а) {thrower}!\n\nВскрытые карты: {cards}\nГлавная карта: <b>{card}</b>\n\n{verdict}",
        "verdict_lie": "❌ Ложь! {name} стреляет в себя.", "verdict_true": "✅ Правда! {name} стреляет в себя.",
        "shoot": "🔫 {mention} стреляет в себя... <b>({n}/6)</b>",
        "safe": "😮‍💨 <b>Выжил(а)!</b> {mention} остаётся в игре.",
        "dead": "💀 <b>{mention} погиб(ла)!</b> Не повезло.",
        "win": "🏆 <b>Победитель: {mention}!</b>\n\nПоздравляем! 🎉",
        "timeout": "⏰ {mention} не успел(а) — выбрано автоматически.",
    },
    "en": {
        "welcome": "👋 <b>Hello!</b>\nI'm the official <b>Liar's Bar</b> bot.\n\n🃏 A game of bluffing and trust — use the buttons below 👇",
        "btn_add": "➕ Add to group", "btn_groups": "👥 Groups", "btn_news": "📰 News",
        "btn_help": "❓ Help", "btn_back": "⬅️ Back", "empty": "Nothing here yet.",
        "help": "❓ <b>Help</b>\n\n1️⃣ Add the bot to a group and make it admin.\n2️⃣ Send /game in the group and register.\n3️⃣ Each round has a table card. On your turn, throw 1–3 cards (you may bluff).\n4️⃣ The next player either believes you or hits «Call liar».\n5️⃣ The liar (or the wrong accuser) shoots themselves 🔫\n🃏 Joker counts as any card.\n\nLast one alive wins! 🏆\n\n<b>Commands:</b> /start /lang /profile",
        "profile": "👤 <b>Profile</b>\n\n🏷 Name: {name}\n🎮 Games: {games}\n🏆 Wins: {wins}\n🔫 Shots survived: {survived}\n🕵️ Lies caught: {caught}",
        "need_admin": "⚠️ Please make me an <b>admin</b> (with the delete messages right), otherwise the game won't work!",
        "ready": "✅ Thanks for making me admin! Now send /game to start a game!",
        "admins_only": "🚫 Admins only.",
        "reg_started": "🎮 <b>Registration started!</b>\n\n{min} to {max} players.",
        "reg_progress": "📝 <b>Registration in progress</b>\n\n<b>Registered:</b>\n{players}\n\nTotal: {n}.",
        "btn_join": "➕ Join", "btn_view": "🃏 View cards",
        "joined": "✅ You joined the game!", "btn_back_group": "↩️ Back to group",
        "already_joined": "You are already registered ✅", "in_other_game": "You are in another game.",
        "no_game": "There is no open registration in this group.", "game_running": "A game is already running!",
        "reg_exists": "Registration is already open!", "reg_cancel": "❌ Not enough players, registration cancelled.",
        "stopped": "🛑 Game stopped.",
        "game_started": "🎲 <b>The game has started!</b>",
        "round_start": "🃏 <b>Round {n}</b>\n\nTable card: <b>{card}</b>\nEveryone must throw this card (or bluff)!",
        "dealing": "🎴 Dealing cards... Check the bot (private chat).",
        "your_cards": "🎴 <b>Your cards:</b>\n\n{cards}",
        "card_ace": "Ace", "card_king": "King", "card_queen": "Queen", "card_joker": "Joker",
        "turn_group": "👉 {mention}'s turn — throw cards",
        "your_turn": "🎯 <b>Hi, it's your turn!</b>\n\nTable card: <b>{card}</b>\nPick 1–3 cards:\n\n{cards}",
        "btn_random": "🎲 Random", "btn_throw": "📤 Throw",
        "need_sel": "Pick at least 1 card!", "max3": "Max 3 cards at a time!",
        "threw_private": "✅ You threw {n} card(s).",
        "decide_group": "🎴 {thrower} threw {n} card(s).\n👉 {mention}, do you believe it or throw cards?",
        "decide_private": "🎴 <b>{thrower}</b> threw {n} card(s).\nTable card: <b>{card}</b>\n\nDo you believe them? 👇\n\n{cards}",
        "forced_call": "You have no cards left — you can only call liar.",
        "btn_play": "🎴 Throw cards", "btn_call": "🕵️ Call liar", "called_private": "🕵️ You called liar.",
        "call_group": "🕵️ {caller} doesn't believe {thrower}!\n\nRevealed cards: {cards}\nTable card: <b>{card}</b>\n\n{verdict}",
        "verdict_lie": "❌ A lie! {name} shoots themselves.", "verdict_true": "✅ Truth! {name} shoots themselves.",
        "shoot": "🔫 {mention} pulls the trigger... <b>({n}/6)</b>",
        "safe": "😮‍💨 <b>Survived!</b> {mention} stays in the game.",
        "dead": "💀 <b>{mention} is dead!</b> Unlucky.",
        "win": "🏆 <b>Winner: {mention}!</b>\n\nCongratulations! 🎉",
        "timeout": "⏰ {mention} didn't act in time — auto-picked.",
    },
    "tr": {
        "welcome": "👋 <b>Merhaba!</b>\nBen <b>Liar's Bar</b> resmi botuyum.\n\n🃏 Blöf ve güven oyunu — aşağıdaki düğmeleri kullanın 👇",
        "btn_add": "➕ Gruba ekle", "btn_groups": "👥 Gruplar", "btn_news": "📰 Haberler",
        "btn_help": "❓ Yardım", "btn_back": "⬅️ Geri", "empty": "Şimdilik hiçbir şey yok.",
        "help": "❓ <b>Yardım</b>\n\n1️⃣ Botu gruba ekleyin ve yönetici yapın.\n2️⃣ Grupta /game yazın ve kayıt olun.\n3️⃣ Her turda ana kart söylenir. Sıra size gelince 1–3 kart atın (blöf yapabilirsiniz).\n4️⃣ Sıradaki oyuncu size inanır ya da «İnanmıyorum»a basar.\n5️⃣ Yalan söyleyen (ya da haksız yere inanmayan) kendine ateş eder 🔫\n🃏 Joker her kartın yerine geçer.\n\nSon hayatta kalan kazanır! 🏆\n\n<b>Komutlar:</b> /start /lang /profile",
        "profile": "👤 <b>Profil</b>\n\n🏷 İsim: {name}\n🎮 Oyunlar: {games}\n🏆 Galibiyetler: {wins}\n🔫 Atlatılan atışlar: {survived}\n🕵️ Yakalanan yalanlar: {caught}",
        "need_admin": "⚠️ Bana <b>yönetici</b> yetkisi verin (mesaj silme yetkisiyle), yoksa oyun çalışmaz!",
        "ready": "✅ Teşekkürler, yönetici yaptınız! Şimdi /game yazarak oyunu başlatabilirsiniz!",
        "admins_only": "🚫 Sadece yöneticiler için.",
        "reg_started": "🎮 <b>Kayıt başladı!</b>\n\n{min}–{max} oyuncu.",
        "reg_progress": "📝 <b>Kayıt devam ediyor</b>\n\n<b>Kayıt olanlar:</b>\n{players}\n\nToplam {n} kişi.",
        "btn_join": "➕ Katıl", "btn_view": "🃏 Kartlara bak",
        "joined": "✅ Oyuna katıldınız!", "btn_back_group": "↩️ Gruba dön",
        "already_joined": "Zaten listedesiniz ✅", "in_other_game": "Başka bir oyundasınız.",
        "no_game": "Bu grupta şu an açık kayıt yok.", "game_running": "Oyun zaten sürüyor!",
        "reg_exists": "Kayıt zaten açık!", "reg_cancel": "❌ Yeterli oyuncu yok, kayıt iptal edildi.",
        "stopped": "🛑 Oyun durduruldu.",
        "game_started": "🎲 <b>Oyun başladı!</b>",
        "round_start": "🃏 <b>{n}. tur</b>\n\nAna kart: <b>{card}</b>\nHerkes bu kartı atmalı (ya da blöf yapmalı)!",
        "dealing": "🎴 Kartlar dağıtılıyor... Botu (özel mesaj) kontrol edin.",
        "your_cards": "🎴 <b>Kartlarınız:</b>\n\n{cards}",
        "card_ace": "As", "card_king": "Kral", "card_queen": "Kraliçe", "card_joker": "Joker",
        "turn_group": "👉 Sıra {mention} oyuncusunda — kart atma",
        "your_turn": "🎯 <b>Merhaba, şimdi sıra sizde!</b>\n\nAna kart: <b>{card}</b>\n1–3 kart seçin:\n\n{cards}",
        "btn_random": "🎲 Rastgele", "btn_throw": "📤 At",
        "need_sel": "En az 1 kart seçin!", "max3": "Bir seferde en fazla 3 kart!",
        "threw_private": "✅ {n} kart attınız.",
        "decide_group": "🎴 {thrower} {n} kart attı.\n👉 {mention}, inanıyor musunuz yoksa kart mı atacaksınız?",
        "decide_private": "🎴 <b>{thrower}</b> {n} kart attı.\nAna kart: <b>{card}</b>\n\nOna inanıyor musunuz? 👇\n\n{cards}",
        "forced_call": "Kartınız kalmadı — sadece «İnanmıyorum» mümkün.",
        "btn_play": "🎴 Kart at", "btn_call": "🕵️ İnanmıyorum", "called_private": "🕵️ İnanmadınız.",
        "call_group": "🕵️ {caller}, {thrower} oyuncusuna inanmadı!\n\nAçılan kartlar: {cards}\nAna kart: <b>{card}</b>\n\n{verdict}",
        "verdict_lie": "❌ Yalan! {name} kendine ateş ediyor.", "verdict_true": "✅ Doğru! {name} kendine ateş ediyor.",
        "shoot": "🔫 {mention} kendine ateş ediyor... <b>({n}/6)</b>",
        "safe": "😮‍💨 <b>Kurtuldu!</b> {mention} oyunda kalıyor.",
        "dead": "💀 <b>{mention} öldü!</b> Şansı yaver gitmedi.",
        "win": "🏆 <b>Kazanan: {mention}!</b>\n\nTebrikler! 🎉",
        "timeout": "⏰ {mention} zamanında hareket etmedi — otomatik seçildi.",
    },
}


def t(lang: str | None, key: str, **kw) -> str:
    return T.get(lang or "uz", T["uz"])[key].format(**kw)


# ───────────────────────── DB ─────────────────────────
async def init_db():
    global db
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    await db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY, name TEXT, username TEXT, lang TEXT,
            games INTEGER DEFAULT 0, wins INTEGER DEFAULT 0,
            survived INTEGER DEFAULT 0, caught INTEGER DEFAULT 0, active INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS chats(
            id INTEGER PRIMARY KEY, title TEXT, username TEXT, lang TEXT, active INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS media(key TEXT PRIMARY KEY, file_id TEXT, kind TEXT);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
        """
    )
    await db.commit()


async def fetch(sql, args=()):
    cur = await db.execute(sql, args)
    rows = await cur.fetchall()
    await cur.close()
    return rows


async def fetch1(sql, args=()):
    rows = await fetch(sql, args)
    return rows[0] if rows else None


async def run(sql, args=()):
    await db.execute(sql, args)
    await db.commit()


async def touch_user(u):
    await run(
        "INSERT INTO users(id,name,username) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET "
        "name=excluded.name, username=excluded.username, active=1",
        (u.id, u.full_name, u.username),
    )


async def touch_chat(c):
    await run(
        "INSERT INTO chats(id,title,username) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET "
        "title=excluded.title, username=excluded.username, active=1",
        (c.id, c.title, c.username),
    )


async def user_lang(uid):
    r = await fetch1("SELECT lang FROM users WHERE id=?", (uid,))
    return r["lang"] if r else None


async def chat_lang(cid):
    r = await fetch1("SELECT lang FROM chats WHERE id=?", (cid,))
    return r["lang"] if r else None


async def get_setting(key, default=None):
    r = await fetch1("SELECT value FROM settings WHERE key=?", (key,))
    return r["value"] if r else default


async def set_setting(key, value):
    await run(
        "INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )


# ───────────────────────── HELPERS ─────────────────────────
BG: set = set()


def spawn(coro):
    async def guard():
        try:
            await coro
        except Exception:
            log.exception("background task failed")

    task = asyncio.create_task(guard())
    BG.add(task)
    task.add_done_callback(BG.discard)


async def safe(coro):
    try:
        return await coro
    except TelegramAPIError as e:
        log.warning("Telegram error: %s", e)
    except Exception:
        log.exception("unexpected error")
    return None


async def send_media(chat_id, key, text, reply_markup=None):
    row = await fetch1("SELECT file_id,kind FROM media WHERE key=?", (key,))
    if row:
        fn = {"photo": bot.send_photo, "animation": bot.send_animation, "video": bot.send_video}[row["kind"]]
        try:
            return await fn(chat_id, row["file_id"], caption=text, reply_markup=reply_markup)
        except TelegramAPIError as e:
            log.warning("media send failed (%s): %s", key, e)
    return await safe(bot.send_message(chat_id, text, reply_markup=reply_markup))


async def is_chat_admin(chat_id, uid) -> bool:
    try:
        m = await bot.get_chat_member(chat_id, uid)
        return m.status in (CMS.CREATOR, CMS.ADMINISTRATOR)
    except TelegramAPIError:
        return False


async def bot_ok(chat_id) -> bool:
    try:
        m = await bot.get_chat_member(chat_id, bot.id)
        return m.status == CMS.ADMINISTRATOR and bool(getattr(m, "can_delete_messages", False))
    except TelegramAPIError:
        return False


def lang_kb(prefix: str) -> Kb:
    items = list(LANGS.items())
    rows = [
        [Btn(text=n, callback_data=f"{prefix}:{c}") for c, n in items[i:i + 2]]
        for i in range(0, len(items), 2)
    ]
    return Kb(inline_keyboard=rows)


def menu_kb(lang) -> Kb:
    add = f"https://t.me/{BOT_USERNAME}?startgroup=true&admin=delete_messages"
    return Kb(inline_keyboard=[
        [Btn(text=t(lang, "btn_add"), url=add)],
        [Btn(text=t(lang, "btn_groups"), callback_data="m:groups"),
         Btn(text=t(lang, "btn_news"), callback_data="m:news")],
        [Btn(text=t(lang, "btn_help"), callback_data="m:help")],
    ])


# ───────────────────────── GAME STATE ─────────────────────────
EMO = {"ace": "🅰️", "king": "👑", "queen": "👸", "joker": "🃏"}
ORDER = ["ace", "king", "queen", "joker"]
TABLE_CARDS = ["ace", "king", "queen"]


@dataclass
class Player:
    uid: int
    name: str
    lang: str
    hand: list = field(default_factory=list)
    alive: bool = True
    shots: int = 0
    bullet: int = 6
    sel: set = field(default_factory=set)
    msg_id: int | None = None


@dataclass
class Game:
    chat_id: int
    lang: str
    chat_username: str | None = None
    players: dict = field(default_factory=dict)
    state: str = "reg"  # reg / play / end
    reg_msg_id: int | None = None
    round: int = 0
    table: str = "ace"
    cur: int = 0
    phase: str = "play"  # play / decide
    last: list | None = None
    last_by: int | None = None
    token: int = 0
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


GAMES: dict[int, Game] = {}
PLAYER_GAME: dict[int, int] = {}


def mention(p: Player) -> str:
    return f'<a href="tg://user?id={p.uid}">{html.escape(p.name)}</a>'


def cname(lang, c) -> str:
    return f"{EMO[c]} {t(lang, 'card_' + c)}"


def hand_text(p: Player) -> str:
    cnt = Counter(p.hand)
    return "\n".join(f"{cname(p.lang, c)} — {cnt[c]}x" for c in ORDER if cnt[c]) or "—"


def next_alive(game: Game, uid: int) -> int:
    ids = list(game.players)
    i = ids.index(uid)
    for k in range(1, len(ids) + 1):
        u = ids[(i + k) % len(ids)]
        if game.players[u].alive:
            return u
    return uid


def alive_players(game: Game):
    return [p for p in game.players.values() if p.alive]


def find_game(uid):
    cid = PLAYER_GAME.get(uid)
    return GAMES.get(cid) if cid else None


def valid(game: Game, uid, tok, phase) -> bool:
    return game.state == "play" and game.cur == uid and game.token == tok and game.phase == phase


async def gsend(game: Game, key, reply_markup=None, **kw):
    return await safe(bot.send_message(game.chat_id, t(game.lang, key, **kw), reply_markup=reply_markup))


def group_link(game: Game) -> str:
    if game.chat_username:
        return f"https://t.me/{game.chat_username}/{game.reg_msg_id or ''}"
    return f"https://t.me/c/{str(game.chat_id)[4:]}/{game.reg_msg_id or ''}"


# ───────────────────────── REGISTRATION ─────────────────────────
def reg_text(game: Game) -> str:
    if not game.players:
        return t(game.lang, "reg_started", min=MIN_PLAYERS, max=MAX_PLAYERS)
    names = "\n".join(f"• {mention(p)}" for p in game.players.values())
    return t(game.lang, "reg_progress", players=names, n=len(game.players))


def reg_kb(game: Game) -> Kb:
    url = f"https://t.me/{BOT_USERNAME}?start=join_{game.chat_id}"
    return Kb(inline_keyboard=[[Btn(text=t(game.lang, "btn_join"), url=url)]])


async def update_reg(game: Game):
    if game.reg_msg_id:
        await safe(bot.edit_message_text(
            reg_text(game), chat_id=game.chat_id, message_id=game.reg_msg_id, reply_markup=reg_kb(game)))


def drop_game(game: Game):
    game.state = "end"
    game.token += 1
    GAMES.pop(game.chat_id, None)
    for p in game.players.values():
        if PLAYER_GAME.get(p.uid) == game.chat_id:
            PLAYER_GAME.pop(p.uid, None)


async def reg_timer(game: Game):
    await asyncio.sleep(REG_TIMEOUT)
    async with game.lock:
        if game.state != "reg":
            return
        if len(game.players) >= MIN_PLAYERS:
            await start_game(game)
        else:
            drop_game(game)
            await gsend(game, "reg_cancel")


# ───────────────────────── GAME FLOW ─────────────────────────
async def start_game(game: Game):
    game.state = "play"
    for p in game.players.values():
        p.bullet = random.randint(1, 6)
    await gsend(game, "game_started")
    await asyncio.sleep(1)
    await new_round(game, random.choice(list(game.players)))


async def new_round(game: Game, starter: int):
    if game.state != "play":
        return
    game.round += 1
    game.table = random.choice(TABLE_CARDS)
    game.last, game.last_by = None, None
    for p in alive_players(game):
        p.hand = sorted(random.choices(ORDER, weights=[3, 3, 3, 1], k=5), key=ORDER.index)
        p.sel = set()
    await send_media(game.chat_id, "round",
                     t(game.lang, "round_start", n=game.round, card=cname(game.lang, game.table)))
    await gsend(game, "dealing")
    for p in alive_players(game):
        await send_media(p.uid, "hand", t(p.lang, "your_cards", cards=hand_text(p)))
    await asyncio.sleep(1)
    await begin_turn(game, starter, "play")


def hand_kb(game: Game, p: Player) -> Kb:
    btns = [
        Btn(text=("✅ " if i in p.sel else "") + cname(p.lang, c), callback_data=f"sel:{game.token}:{i}")
        for i, c in enumerate(p.hand)
    ]
    rows = [btns[i:i + 3] for i in range(0, len(btns), 3)]
    rows.append([
        Btn(text=t(p.lang, "btn_random"), callback_data=f"rnd:{game.token}"),
        Btn(text=t(p.lang, "btn_throw"), callback_data=f"thr:{game.token}"),
    ])
    return Kb(inline_keyboard=rows)


def turn_ui(game: Game, p: Player):
    if game.phase == "play":
        text = t(p.lang, "your_turn", card=cname(p.lang, game.table), cards=hand_text(p))
        return text, hand_kb(game, p)
    thrower = game.players[game.last_by]
    text = t(p.lang, "decide_private", thrower=html.escape(thrower.name), n=len(game.last),
             card=cname(p.lang, game.table), cards=hand_text(p))
    rows = []
    if p.hand:
        rows.append([Btn(text=t(p.lang, "btn_play"), callback_data=f"play:{game.token}")])
    else:
        text += "\n\n" + t(p.lang, "forced_call")
    rows.append([Btn(text=t(p.lang, "btn_call"), callback_data=f"call:{game.token}")])
    return text, Kb(inline_keyboard=rows)


async def send_turn_ui(game: Game, p: Player):
    text, kb = turn_ui(game, p)
    m = await safe(bot.send_message(p.uid, text, reply_markup=kb))
    if m:
        p.msg_id = m.message_id


async def begin_turn(game: Game, uid: int, phase: str):
    if game.state != "play":
        return
    game.token += 1
    game.cur, game.phase = uid, phase
    p = game.players[uid]
    view = Kb(inline_keyboard=[[Btn(
        text=t(game.lang, "btn_view"),
        url=f"https://t.me/{BOT_USERNAME}?start=turn_{game.chat_id}")]])
    if phase == "play":
        await gsend(game, "turn_group", reply_markup=view, mention=mention(p))
    else:
        thrower = game.players[game.last_by]
        await gsend(game, "decide_group", reply_markup=view,
                    thrower=mention(thrower), n=len(game.last), mention=mention(p))
    await send_turn_ui(game, p)
    spawn(turn_timeout(game, game.token))


async def turn_timeout(game: Game, tok: int):
    await asyncio.sleep(TURN_TIMEOUT)
    async with game.lock:
        if game.state != "play" or game.token != tok:
            return
        p = game.players[game.cur]
        await gsend(game, "timeout", mention=mention(p))
        if game.phase == "decide" or not p.hand:
            await do_call(game, p, p.msg_id)
        else:
            n = random.randint(1, min(3, len(p.hand)))
            await do_throw(game, p, random.sample(range(len(p.hand)), n), p.msg_id)


async def edit_private(p: Player, mid, text):
    if mid:
        await safe(bot.edit_message_text(text, chat_id=p.uid, message_id=mid))


async def do_throw(game: Game, p: Player, idxs, mid):
    game.token += 1
    cards = [p.hand[i] for i in idxs]
    for i in sorted(idxs, reverse=True):
        p.hand.pop(i)
    p.sel = set()
    game.last, game.last_by = cards, p.uid
    await edit_private(p, mid, t(p.lang, "threw_private", n=len(cards)))
    await begin_turn(game, next_alive(game, p.uid), "decide")


async def do_call(game: Game, caller: Player, mid):
    game.token += 1
    thrower = game.players[game.last_by]
    cards = game.last or []
    truthful = all(c in (game.table, "joker") for c in cards)
    loser = caller if truthful else thrower
    await edit_private(caller, mid, t(caller.lang, "called_private"))
    verdict = t(game.lang, "verdict_true" if truthful else "verdict_lie", name=mention(loser))
    await gsend(game, "call_group", caller=mention(caller), thrower=mention(thrower),
                cards=", ".join(cname(game.lang, c) for c in cards),
                card=cname(game.lang, game.table), verdict=verdict)
    if not truthful:
        await run("UPDATE users SET caught=caught+1 WHERE id=?", (caller.uid,))
    await asyncio.sleep(2)
    await resolve_shot(game, loser)


async def resolve_shot(game: Game, loser: Player):
    if game.state != "play":
        return
    loser.shots += 1
    await send_media(game.chat_id, "shoot", t(game.lang, "shoot", mention=mention(loser), n=loser.shots))
    await asyncio.sleep(3)
    if game.state != "play":
        return
    if loser.shots >= loser.bullet:
        loser.alive = False
        PLAYER_GAME.pop(loser.uid, None)
        await send_media(game.chat_id, "dead", t(game.lang, "dead", mention=mention(loser)))
    else:
        await run("UPDATE users SET survived=survived+1 WHERE id=?", (loser.uid,))
        await send_media(game.chat_id, "safe", t(game.lang, "safe", mention=mention(loser)))
    alive = alive_players(game)
    if len(alive) <= 1:
        await finish_game(game, alive[0] if alive else loser)
        return
    starter = loser.uid if loser.alive else next_alive(game, loser.uid)
    await asyncio.sleep(3)
    await new_round(game, starter)


async def finish_game(game: Game, winner: Player):
    await send_media(game.chat_id, "win", t(game.lang, "win", mention=mention(winner)))
    for p in game.players.values():
        await run("UPDATE users SET games=games+1 WHERE id=?", (p.uid,))
    await run("UPDATE users SET wins=wins+1 WHERE id=?", (winner.uid,))
    await run(
        "INSERT INTO settings(key,value) VALUES('games_total','1') "
        "ON CONFLICT(key) DO UPDATE SET value=CAST(value AS INTEGER)+1")
    drop_game(game)


# ───────────────────────── ROUTERS ─────────────────────────
router = Router()
admin = Router()
admin.message.filter(F.chat.type == "private", F.from_user.id.in_(ADMIN_IDS))
admin.callback_query.filter(F.from_user.id.in_(ADMIN_IDS))


# ---------- private: start / lang / profile ----------
async def join_game(m: Message, chat_id: int):
    uid = m.from_user.id
    game = GAMES.get(chat_id)
    lang = await user_lang(uid)
    if not game or game.state != "reg":
        return await m.answer(t(lang, "no_game"))
    if not lang:
        lang = game.lang
        await run("UPDATE users SET lang=? WHERE id=?", (lang, uid))
    back = Kb(inline_keyboard=[[Btn(text=t(lang, "btn_back_group"), url=group_link(game))]])
    async with game.lock:
        if game.state != "reg":
            return await m.answer(t(lang, "no_game"))
        if uid in game.players:
            return await m.answer(t(lang, "already_joined"), reply_markup=back)
        if uid in PLAYER_GAME:
            return await m.answer(t(lang, "in_other_game"))
        game.players[uid] = Player(uid, m.from_user.full_name, lang)
        PLAYER_GAME[uid] = chat_id
        await m.answer(t(lang, "joined"), reply_markup=back)
        await update_reg(game)
        if len(game.players) >= MAX_PLAYERS:
            await start_game(game)


async def view_turn(m: Message, chat_id: int):
    game = GAMES.get(chat_id)
    uid = m.from_user.id
    if not game or game.state != "play" or uid not in game.players or not game.players[uid].alive:
        return
    p = game.players[uid]
    if game.cur == uid:
        await send_turn_ui(game, p)
    else:
        await m.answer(t(p.lang, "your_cards", cards=hand_text(p)))


@router.message(CommandStart(), F.chat.type == "private")
async def cmd_start(m: Message, command: CommandObject):
    await touch_user(m.from_user)
    arg = command.args or ""
    try:
        if arg.startswith("join_"):
            return await join_game(m, int(arg[5:]))
        if arg.startswith("turn_"):
            return await view_turn(m, int(arg[5:]))
    except ValueError:
        pass
    lang = await user_lang(m.from_user.id)
    if not lang:
        return await m.answer(USER_PROMPT, reply_markup=lang_kb("ul"))
    await m.answer(t(lang, "welcome"), reply_markup=menu_kb(lang))


@router.message(Command("lang"), F.chat.type == "private")
async def cmd_lang(m: Message):
    await touch_user(m.from_user)
    await m.answer(USER_PROMPT, reply_markup=lang_kb("ul"))


@router.callback_query(F.data.startswith("ul:"))
async def cb_user_lang(cb: CallbackQuery):
    lang = cb.data[3:]
    if lang not in LANGS:
        return await cb.answer()
    await touch_user(cb.from_user)
    await run("UPDATE users SET lang=? WHERE id=?", (lang, cb.from_user.id))
    await safe(cb.message.edit_text(t(lang, "welcome"), reply_markup=menu_kb(lang)))
    await cb.answer()


@router.message(Command("profile"), F.chat.type == "private")
async def cmd_profile(m: Message):
    await touch_user(m.from_user)
    r = await fetch1("SELECT * FROM users WHERE id=?", (m.from_user.id,))
    lang = r["lang"]
    if not lang:
        return await m.answer(USER_PROMPT, reply_markup=lang_kb("ul"))
    await m.answer(t(lang, "profile", name=html.escape(m.from_user.full_name), games=r["games"],
                     wins=r["wins"], survived=r["survived"], caught=r["caught"]))


@router.callback_query(F.data.startswith("m:"))
async def cb_menu(cb: CallbackQuery):
    lang = await user_lang(cb.from_user.id) or "uz"
    act = cb.data[2:]
    back = Kb(inline_keyboard=[[Btn(text=t(lang, "btn_back"), callback_data="m:menu")]])
    if act == "menu":
        await safe(cb.message.edit_text(t(lang, "welcome"), reply_markup=menu_kb(lang)))
    elif act == "help":
        await safe(cb.message.edit_text(t(lang, "help"), reply_markup=back))
    elif act in ("news", "groups"):
        text = await get_setting(act) or t(lang, "empty")
        await safe(cb.message.edit_text(text, reply_markup=back, disable_web_page_preview=True))
    await cb.answer()


# ---------- private: in-game callbacks ----------
@router.callback_query(F.data.startswith("sel:"))
async def cb_sel(cb: CallbackQuery):
    _, tok, i = cb.data.split(":")
    uid = cb.from_user.id
    game = find_game(uid)
    if not game:
        return await cb.answer("⌛")
    async with game.lock:
        if not valid(game, uid, int(tok), "play"):
            return await cb.answer("⌛")
        p, i = game.players[uid], int(i)
        if i >= len(p.hand):
            return await cb.answer()
        if i in p.sel:
            p.sel.discard(i)
        elif len(p.sel) >= 3:
            return await cb.answer(t(p.lang, "max3"), show_alert=True)
        else:
            p.sel.add(i)
        await safe(cb.message.edit_reply_markup(reply_markup=hand_kb(game, p)))
    await cb.answer()


@router.callback_query(F.data.startswith("rnd:"))
async def cb_rnd(cb: CallbackQuery):
    uid = cb.from_user.id
    game = find_game(uid)
    if not game:
        return await cb.answer("⌛")
    async with game.lock:
        if not valid(game, uid, int(cb.data.split(":")[1]), "play"):
            return await cb.answer("⌛")
        p = game.players[uid]
        n = random.randint(1, min(3, len(p.hand)))
        p.sel = set(random.sample(range(len(p.hand)), n))
        await safe(cb.message.edit_reply_markup(reply_markup=hand_kb(game, p)))
    await cb.answer()


@router.callback_query(F.data.startswith("thr:"))
async def cb_thr(cb: CallbackQuery):
    uid = cb.from_user.id
    game = find_game(uid)
    if not game:
        return await cb.answer("⌛")
    async with game.lock:
        if not valid(game, uid, int(cb.data.split(":")[1]), "play"):
            return await cb.answer("⌛")
        p = game.players[uid]
        if not p.sel:
            return await cb.answer(t(p.lang, "need_sel"), show_alert=True)
        await cb.answer()
        await do_throw(game, p, sorted(p.sel), cb.message.message_id)


@router.callback_query(F.data.startswith("play:"))
async def cb_play(cb: CallbackQuery):
    uid = cb.from_user.id
    game = find_game(uid)
    if not game:
        return await cb.answer("⌛")
    async with game.lock:
        if not valid(game, uid, int(cb.data.split(":")[1]), "decide"):
            return await cb.answer("⌛")
        p = game.players[uid]
        p.sel = set()
        game.phase = "play"
        text, kb = turn_ui(game, p)
        await safe(cb.message.edit_text(text, reply_markup=kb))
    await cb.answer()


@router.callback_query(F.data.startswith("call:"))
async def cb_call(cb: CallbackQuery):
    uid = cb.from_user.id
    game = find_game(uid)
    if not game:
        return await cb.answer("⌛")
    async with game.lock:
        if not valid(game, uid, int(cb.data.split(":")[1]), "decide"):
            return await cb.answer("⌛")
        await cb.answer()
        await do_call(game, game.players[uid], cb.message.message_id)


# ---------- group: bot added / language / admin ----------
@router.my_chat_member()
async def on_my_chat_member(ev: ChatMemberUpdated):
    chat = ev.chat
    old, new = ev.old_chat_member.status, ev.new_chat_member.status
    if chat.type == "private":
        if new == CMS.KICKED:
            await run("UPDATE users SET active=0 WHERE id=?", (chat.id,))
        return
    if chat.type not in GROUPS:
        return
    if new in (CMS.LEFT, CMS.KICKED):
        await run("UPDATE chats SET active=0 WHERE id=?", (chat.id,))
        g = GAMES.get(chat.id)
        if g:
            drop_game(g)
        return
    await touch_chat(chat)
    if old in (CMS.LEFT, CMS.KICKED):
        await safe(bot.send_message(chat.id, GL_PROMPT, reply_markup=lang_kb("gl")))
    elif new == CMS.ADMINISTRATOR:
        lang = await chat_lang(chat.id)
        if lang:
            await admin_check(chat.id, lang)


async def admin_check(chat_id, lang):
    key = "ready" if await bot_ok(chat_id) else "need_admin"
    await safe(bot.send_message(chat_id, t(lang, key)))


@router.callback_query(F.data.startswith("gl:"))
async def cb_group_lang(cb: CallbackQuery):
    lang = cb.data[3:]
    if lang not in LANGS or cb.message.chat.type not in GROUPS:
        return await cb.answer()
    if not await is_chat_admin(cb.message.chat.id, cb.from_user.id):
        return await cb.answer(t(await chat_lang(cb.message.chat.id), "admins_only"), show_alert=True)
    await touch_chat(cb.message.chat)
    await run("UPDATE chats SET lang=? WHERE id=?", (lang, cb.message.chat.id))
    await safe(cb.message.edit_text(f"✅ {LANGS[lang]}"))
    await cb.answer()
    await admin_check(cb.message.chat.id, lang)


@router.message(Command("lang"), F.chat.type.in_(GROUPS))
async def cmd_group_lang(m: Message):
    if m.chat.id in GAMES or not await is_chat_admin(m.chat.id, m.from_user.id):
        return
    await touch_chat(m.chat)
    await m.answer(GL_PROMPT, reply_markup=lang_kb("gl"))


# ---------- group: /game /stop ----------
@router.message(Command("game"), F.chat.type.in_(GROUPS))
async def cmd_game(m: Message):
    await safe(m.delete())
    chat = m.chat
    await touch_chat(chat)
    lang = await chat_lang(chat.id)
    if not lang:
        return await safe(bot.send_message(chat.id, GL_PROMPT, reply_markup=lang_kb("gl")))
    if not await bot_ok(chat.id):
        return await safe(bot.send_message(chat.id, t(lang, "need_admin")))
    g = GAMES.get(chat.id)
    if g:
        return await safe(bot.send_message(chat.id, t(lang, "reg_exists" if g.state == "reg" else "game_running")))
    game = Game(chat_id=chat.id, lang=lang, chat_username=chat.username)
    GAMES[chat.id] = game
    msg = await safe(bot.send_message(chat.id, reg_text(game), reply_markup=reg_kb(game)))
    if not msg:
        GAMES.pop(chat.id, None)
        return
    game.reg_msg_id = msg.message_id
    spawn(reg_timer(game))


@router.message(Command("stop"), F.chat.type.in_(GROUPS))
async def cmd_stop(m: Message):
    game = GAMES.get(m.chat.id)
    if not game:
        return
    if not (await is_chat_admin(m.chat.id, m.from_user.id) or m.from_user.id in ADMIN_IDS):
        return await m.answer(t(game.lang, "admins_only"))
    drop_game(game)
    await gsend(game, "stopped")


# ---------- group: boshqalarning xabarlarini o'chirish ----------
@router.message(F.chat.type.in_(GROUPS))
async def group_cleaner(m: Message):
    game = GAMES.get(m.chat.id)
    if not game or game.state != "play" or not m.from_user:
        return
    if m.text and m.text.startswith("/"):
        return
    p = game.players.get(m.from_user.id)
    if p and p.alive:
        return
    await safe(m.delete())


# ───────────────────────── ADMIN PANEL ─────────────────────────
class AdminSt(StatesGroup):
    bc_msg = State()
    media = State()
    text = State()


def adm_kb() -> Kb:
    return Kb(inline_keyboard=[
        [Btn(text="📊 Statistika", callback_data="adm:stats")],
        [Btn(text="📢 Reklama (xabar yuborish)", callback_data="adm:bc")],
        [Btn(text="🖼 Rasm / GIF sozlash", callback_data="adm:media")],
        [Btn(text="📰 Yangilik matni", callback_data="adm:news"),
         Btn(text="👥 Guruhlar matni", callback_data="adm:groups")],
    ])


BACK_ADM = Kb(inline_keyboard=[[Btn(text="⬅️ Admin panel", callback_data="adm:menu")]])


@admin.message(Command("admin"))
async def adm_cmd(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("🛠 <b>Admin panel</b>", reply_markup=adm_kb())


@admin.callback_query(F.data == "adm:menu")
async def adm_menu(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await safe(cb.message.edit_text("🛠 <b>Admin panel</b>", reply_markup=adm_kb()))
    await cb.answer()


@admin.callback_query(F.data == "adm:stats")
async def adm_stats(cb: CallbackQuery):
    users = (await fetch1("SELECT COUNT(*) c FROM users"))["c"]
    active_u = (await fetch1("SELECT COUNT(*) c FROM users WHERE active=1"))["c"]
    chats = (await fetch1("SELECT COUNT(*) c FROM chats WHERE active=1"))["c"]
    total = await get_setting("games_total", "0")
    text = (f"📊 <b>Statistika</b>\n\n👤 Foydalanuvchilar: {users} (faol: {active_u})\n"
            f"👥 Faol guruhlar: {chats}\n🎮 O'ynalgan o'yinlar: {total}\n▶️ Hozir ketayotgan: {len(GAMES)}")
    await safe(cb.message.edit_text(text, reply_markup=BACK_ADM))
    await cb.answer()


# --- reklama ---
@admin.callback_query(F.data == "adm:bc")
async def adm_bc(cb: CallbackQuery):
    kb = Kb(inline_keyboard=[
        [Btn(text="👤 Foydalanuvchilarga", callback_data="bc_t:users")],
        [Btn(text="👥 Guruhlarga", callback_data="bc_t:groups")],
        [Btn(text="🌍 Hammasiga", callback_data="bc_t:all")],
        [Btn(text="⬅️ Orqaga", callback_data="adm:menu")],
    ])
    await safe(cb.message.edit_text("📢 Kimga yuboramiz?", reply_markup=kb))
    await cb.answer()


@admin.callback_query(F.data.startswith("bc_t:"))
async def adm_bc_target(cb: CallbackQuery, state: FSMContext):
    await state.update_data(target=cb.data[5:])
    await state.set_state(AdminSt.bc_msg)
    await safe(cb.message.edit_text("📨 Reklama xabarini yuboring (matn, rasm, video — hammasi bo'ladi).",
                                    reply_markup=BACK_ADM))
    await cb.answer()


async def bc_ids(target):
    ids = []
    if target in ("users", "all"):
        ids += [r["id"] for r in await fetch("SELECT id FROM users WHERE active=1")]
    if target in ("groups", "all"):
        ids += [r["id"] for r in await fetch("SELECT id FROM chats WHERE active=1")]
    return ids


@admin.message(AdminSt.bc_msg)
async def adm_bc_msg(m: Message, state: FSMContext):
    data = await state.get_data()
    await state.update_data(src=m.chat.id, mid=m.message_id)
    ids = await bc_ids(data["target"])
    await safe(bot.copy_message(m.chat.id, m.chat.id, m.message_id))
    kb = Kb(inline_keyboard=[[Btn(text=f"✅ Yuborish ({len(ids)})", callback_data="bc_ok"),
                              Btn(text="❌ Bekor", callback_data="bc_no")]])
    await m.answer("Yuqoridagi xabar yuboriladi. Tasdiqlaysizmi?", reply_markup=kb)


@admin.callback_query(F.data == "bc_no")
async def adm_bc_no(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await safe(cb.message.edit_text("❌ Bekor qilindi.", reply_markup=BACK_ADM))
    await cb.answer()


@admin.callback_query(F.data == "bc_ok")
async def adm_bc_ok(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    if "mid" not in data:
        return await cb.answer("⌛")
    await safe(cb.message.edit_text("🚀 Yuborish boshlandi..."))
    spawn(broadcast(cb.from_user.id, data["target"], data["src"], data["mid"]))
    await cb.answer()


async def broadcast(admin_id, target, src, mid):
    ok = fail = 0
    for cid in await bc_ids(target):
        try:
            try:
                await bot.copy_message(cid, src, mid)
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after + 1)
                await bot.copy_message(cid, src, mid)
            ok += 1
        except TelegramForbiddenError:
            fail += 1
            await run("UPDATE chats SET active=0 WHERE id=?" if cid < 0 else "UPDATE users SET active=0 WHERE id=?", (cid,))
        except Exception:
            fail += 1
        await asyncio.sleep(0.05)
    await safe(bot.send_message(admin_id, f"✅ Reklama tugadi.\nYetkazildi: {ok}\nXato: {fail}", reply_markup=BACK_ADM))


# --- media ---
@admin.callback_query(F.data == "adm:media")
async def adm_media(cb: CallbackQuery):
    have = {r["key"] for r in await fetch("SELECT key FROM media")}
    rows = [[Btn(text=("✅ " if k in have else "❌ ") + n, callback_data=f"mk:{k}")] for k, n in MEDIA_KEYS.items()]
    rows.append([Btn(text="⬅️ Orqaga", callback_data="adm:menu")])
    await safe(cb.message.edit_text("🖼 Qaysi joy uchun rasm/GIF qo'yamiz?", reply_markup=Kb(inline_keyboard=rows)))
    await cb.answer()


@admin.callback_query(F.data.startswith("mk:"))
async def adm_media_pick(cb: CallbackQuery, state: FSMContext):
    key = cb.data[3:]
    if key not in MEDIA_KEYS:
        return await cb.answer()
    await state.update_data(key=key)
    await state.set_state(AdminSt.media)
    await safe(cb.message.edit_text(
        f"<b>{MEDIA_KEYS[key]}</b>\n\nRasm, GIF yoki video yuboring.\nO'chirish uchun: /del", reply_markup=BACK_ADM))
    await cb.answer()


@admin.message(AdminSt.media, Command("del"))
async def adm_media_del(m: Message, state: FSMContext):
    key = (await state.get_data())["key"]
    await run("DELETE FROM media WHERE key=?", (key,))
    await state.clear()
    await m.answer("🗑 O'chirildi.", reply_markup=BACK_ADM)


@admin.message(AdminSt.media, F.photo | F.animation | F.video)
async def adm_media_set(m: Message, state: FSMContext):
    key = (await state.get_data())["key"]
    if m.animation:
        fid, kind = m.animation.file_id, "animation"
    elif m.video:
        fid, kind = m.video.file_id, "video"
    else:
        fid, kind = m.photo[-1].file_id, "photo"
    await run("INSERT INTO media(key,file_id,kind) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET "
              "file_id=excluded.file_id, kind=excluded.kind", (key, fid, kind))
    await state.clear()
    await m.answer(f"✅ Saqlandi: {MEDIA_KEYS[key]}", reply_markup=BACK_ADM)


# --- yangilik / guruhlar matni ---
@admin.callback_query(F.data.in_({"adm:news", "adm:groups"}))
async def adm_text(cb: CallbackQuery, state: FSMContext):
    key = cb.data.split(":")[1]
    await state.update_data(key=key)
    await state.set_state(AdminSt.text)
    cur = await get_setting(key) or "— yo'q —"
    await safe(cb.message.edit_text(
        f"Hozirgi matn:\n\n{cur}\n\n✏️ Yangi matnni yuboring (HTML bo'ladi). O'chirish uchun: /del",
        reply_markup=BACK_ADM))
    await cb.answer()


@admin.message(AdminSt.text, F.text)
async def adm_text_set(m: Message, state: FSMContext):
    key = (await state.get_data())["key"]
    if m.text.strip() == "/del":
        await run("DELETE FROM settings WHERE key=?", (key,))
    else:
        await set_setting(key, m.html_text)
    await state.clear()
    await m.answer("✅ Saqlandi.", reply_markup=BACK_ADM)


# ───────────────────────── MAIN ─────────────────────────
async def main():
    global bot, BOT_USERNAME
    if not TOKEN:
        raise SystemExit("BOT_TOKEN topilmadi. .env faylga yozing.")
    bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    BOT_USERNAME = (await bot.me()).username
    await init_db()
    dp = Dispatcher()
    dp.include_router(admin)
    dp.include_router(router)
    await bot.delete_webhook(drop_pending_updates=True)
    port = os.getenv("PORT")
    if port:  # Render "Web Service" uchun port ochib turish kerak
        from aiohttp import web

        async def ping(_):
            return web.Response(text="ok")

        app = web.Application()
        app.router.add_get("/", ping)
        runner = web.AppRunner(app)
        await runner.setup()
        await web.TCPSite(runner, "0.0.0.0", int(port)).start()
    log.info("Bot ishga tushdi: @%s", BOT_USERNAME)
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
