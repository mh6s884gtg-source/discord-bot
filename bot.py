import os
import re
import sqlite3
import discord
from discord.ext import commands
from dotenv import load_dotenv

# ======================
# Load environment
# ======================
load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise RuntimeError("DISCORD_TOKEN not found in .env")

# ======================
# Intents
# ======================
intents = discord.Intents.default()
intents.members = True
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)

# ======================
# Database
# ======================
DB_FILE = "bot.db"

def db():
    return sqlite3.connect(DB_FILE)

def init_db():
    with db() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS config (
            key TEXT PRIMARY KEY,
            value TEXT
        )
        """)
        conn.commit()

def set_config(key: str, value: str):
    with db() as conn:
        conn.execute(
            """
            INSERT INTO config (key, value)
            VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, value)
        )
        conn.commit()

def get_config(key: str):
    with db() as conn:
        row = conn.execute("SELECT value FROM config WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

# ======================
# Helpers
# ======================
def is_admin(member: discord.Member) -> bool:
    return member.guild_permissions.administrator or member.guild_permissions.manage_guild

def is_staff(member: discord.Member) -> bool:
    p = member.guild_permissions
    return p.manage_messages or p.kick_members or p.ban_members or p.moderate_members or p.administrator

async def log_action(guild: discord.Guild, message: str):
    if not guild:
        return
    log_id = get_config("log_channel")
    if not log_id:
        return
    channel = guild.get_channel(int(log_id))
    if channel:
        try:
            await channel.send(message)
        except Exception:
            pass

# Invite link detection (other server invites)
INVITE_REGEX = re.compile(r"(discord\.gg/|discord\.com/invite/)", re.IGNORECASE)

# Hard-R slur detection (exact word)
SLUR_REGEX = re.compile(r"\b(nigger)\b", re.IGNORECASE)

# ======================
# Events
# ======================
@bot.event
async def on_ready():
    init_db()
    print(f"✅ Logged in as {bot.user}")

@bot.event
async def on_member_join(member: discord.Member):
    chat_id = get_config("chat_channel")
    if chat_id:
        ch = member.guild.get_channel(int(chat_id))
        if ch:
            await ch.send(f"Welcome to the server {member.mention}, enjoy your stay ⭐️")
    await log_action(member.guild, f"📥 **JOIN** {member.mention} (`{member.id}`)")

@bot.event
async def on_member_remove(member: discord.Member):
    chat_id = get_config("chat_channel")
    if chat_id:
        ch = member.guild.get_channel(int(chat_id))
        if ch:
            await ch.send(f"Bye i guess?? {member.mention}")
    await log_action(member.guild, f"📤 **LEAVE** {member} (`{member.id}`)")

@bot.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return

    # If used in DMs, ignore
    if not message.guild:
        return

    # === AutoMod: invite links ===
    if INVITE_REGEX.search(message.content):
        try:
            await message.delete()
        except Exception:
            pass

        await log_action(
            message.guild,
            f"🚫 **INVITE LINK DELETED**\n"
            f"User: {message.author.mention}\n"
            f"Channel: {message.channel.mention}\n"
            f"Content: `{message.content[:200]}`"
        )
        return

    # === AutoMod: slur filter ===
    if SLUR_REGEX.search(message.content):
        try:
            await message.delete()
        except Exception:
            pass

        try:
            await message.channel.send("No hard R's around here ✨")
        except Exception:
            pass

        await log_action(
            message.guild,
            f"🛑 **SLUR DELETED**\n"
            f"User: {message.author.mention}\n"
            f"Channel: {message.channel.mention}"
        )
        return

    await bot.process_commands(message)

@bot.event
async def on_message_delete(message: discord.Message):
    if not message.guild:
        return
    if not message.author or message.author.bot:
        return

    content = message.content or ""
    if len(content) > 400:
        content = content[:400] + "…"

    await log_action(
        message.guild,
        f"🗑️ **MESSAGE DELETED**\n"
        f"User: {message.author.mention}\n"
        f"Channel: {message.channel.mention}\n"
        f"Content: `{content}`"
    )

# ======================
# Setup command (prefix)
# ======================
@bot.command(name="setup")
@commands.has_permissions(administrator=True)
async def setup(ctx: commands.Context):
    guild = ctx.guild
    if not guild:
        return

    # Create channels if missing
    chat = discord.utils.get(guild.text_channels, name="chat")
    logs = discord.utils.get(guild.text_channels, name="logs")
    admin = discord.utils.get(guild.text_channels, name="admin")

    if chat is None:
        chat = await guild.create_text_channel("chat")
    if logs is None:
        logs = await guild.create_text_channel("logs")
    if admin is None:
        admin = await guild.create_text_channel("admin")

    # Lock logs + admin for @everyone
    try:
        await logs.set_permissions(guild.default_role, view_channel=False)
        await admin.set_permissions(guild.default_role, view_channel=False)
    except Exception:
        pass

    set_config("chat_channel", str(chat.id))
    set_config("log_channel", str(logs.id))

    await ctx.send(
        "✅ **Setup complete!**\n"
        f"💬 Chat: {chat.mention}\n"
        f"📋 Logs: {logs.mention}\n"
        f"🔐 Admin: {admin.mention}\n\n"
        "Now the bot will welcome/bye in #chat and log to #logs."
    )

# ======================
# Run bot
# ======================
bot.run(TOKEN)
