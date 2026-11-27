import os, re, asyncio
from aiohttp import web
from pyrogram import Client, filters, idle
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from motor.motor_asyncio import AsyncIOMotorClient

API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
MONGO_URI = os.environ["MONGO_URI"]
DB_CHANNEL = int(os.environ["DB_CHANNEL"])  # e.g. -100123456789
PORT = int(os.environ.get("PORT", 8080))

app = Client("autofilter", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)
files = AsyncIOMotorClient(MONGO_URI)["moviebot"]["files"]


def fmt_size(b):
    for u in ("B", "KB", "MB", "GB"):
        if b < 1024:
            return f"{b:.1f}{u}"
        b /= 1024
    return f"{b:.1f}TB"


# 1) Channel me file aate hi auto-index
@app.on_message(filters.chat(DB_CHANNEL) & (filters.document | filters.video))
async def index_file(_, m):
    media = m.document or m.video
    name = media.file_name or (m.caption or "unknown")[:60]
    await files.update_one(
        {"msg_id": m.id},
        {"$set": {"msg_id": m.id, "name": name, "size": media.file_size}},
        upsert=True,
    )


# 2) User search kare
@app.on_message(filters.text & ~filters.command(["start"]) & (filters.private | filters.group))
async def search(_, m):
    q = m.text.strip()
    if len(q) < 3:
        return
    words = [re.escape(w) for w in re.split(r"[\s._-]+", q) if w]
    pattern = "".join(f"(?=.*{w})" for w in words)
    results = await files.find({"name": {"$regex": pattern, "$options": "i"}}).limit(10).to_list(10)
    if not results:
        if m.chat.type.name == "PRIVATE":
            await m.reply("Kuch nahi mila 😕 spelling check karo.")
        return
    buttons = [
        [InlineKeyboardButton(f"[{fmt_size(r['size'])}] {r['name'][:50]}", callback_data=f"f_{r['msg_id']}")]
        for r in results
    ]
    await m.reply(f"🎬 Results: {q}", reply_markup=InlineKeyboardMarkup(buttons), quote=True)


# 3) Button click -> file bhejo
@app.on_callback_query(filters.regex(r"^f_\d+$"))
async def send_file(_, cq):
    msg_id = int(cq.data[2:])
    await app.copy_message(cq.from_user.id, DB_CHANNEL, msg_id)
    await cq.answer("File bhej di ✅ (PM check karo)")


@app.on_message(filters.command("start") & filters.private)
async def start(_, m):
    await m.reply("Movie ka naam bhejo, main file de dunga 🎬")


# Render free hosting ke liye chhota web server
async def web_server():
    r = web.Application()
    r.add_routes([web.get("/", lambda req: web.Response(text="alive"))])
    runner = web.AppRunner(r)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()


async def main():
    await web_server()
    await app.start()
    await idle()
    await app.stop()


if __name__ == "__main__":
    asyncio.get_event_loop().run_until_complete(main())
