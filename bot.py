"""Username Sniper - sends one name at a time and uses reactions to move on.

Server owner commands: /start and /stop. No @everyone pings.

Flow:
- Bot posts a name with a thumbs up and a thumbs down reaction.
- Thumbs down: the name did not work. Bot posts the next name.
- Thumbs up: the name worked. Bot asks "Nice! Do you wanna go again?" with
  thumbs up (yes) and thumbs down (no). Thumbs up gives the next name.

Note: Discord gives bots no endpoint to check or claim usernames. The owner
tries names by hand in Discord: User Settings -> My Account -> Username.
"""

import os
from pathlib import Path

import discord
from discord import app_commands

TOKEN = (os.environ.get("DISCORD_TOKEN") or "").strip()
NAMES_FILE = Path(__file__).with_name("usernames.txt")
NAME_COUNT = 5000
NAME_SEED = 7
ONSETS = ["b", "br", "c", "ch", "d", "dr", "f", "fl", "g", "gr", "h", "j", "k", "kr", "l", "m",
          "n", "p", "pl", "pr", "qu", "r", "s", "sh", "sk", "sl", "sn", "st", "t", "tr", "v", "w", "y", "z"]
VOWELS = ["a", "e", "i", "o", "u", "ai", "ea", "ee", "oo", "ie", "ou", "ay"]
CODAS = ["", "b", "ck", "d", "f", "g", "k", "l", "ll", "m", "n", "nd", "ng", "nk", "p", "r",
         "rk", "s", "sh", "sk", "st", "t", "th", "x", "z", "ve", "ne", "ra", "lo", "mi", "ro", "ka", "to", "no", "ri", "sa"]

UP = "\N{THUMBS UP SIGN}"
DOWN = "\N{THUMBS DOWN SIGN}"

intents = discord.Intents.default()
bot = discord.Client(intents=intents)
tree = app_commands.CommandTree(bot)

# mode: "idle" (not started), "name" (waiting on a name answer), "ask" (waiting on go again)
state = {"mode": "idle", "names": [], "index": 0, "channel_id": None, "msg_id": None}


def make_names(count=NAME_COUNT, seed=NAME_SEED):
    """Make short pronounceable one-word names, e.g. zavo, kirel, mirel."""
    import random

    rng = random.Random(seed)
    out = []
    seen = set()
    while len(out) < count:
        name = rng.choice(ONSETS) + rng.choice(VOWELS) + rng.choice(CODAS)
        if 3 <= len(name) <= 6 and name not in seen:
            seen.add(name)
            out.append(name)
    return out


def load_names():
    try:
        raw = NAMES_FILE.read_text(encoding="utf-8").splitlines()
    except OSError:
        raw = []
    names = []
    for line in raw:
        name = line.strip().lower()
        if name and name not in names:
            names.append(name)
    if not names:
        names = make_names()
        try:
            NAMES_FILE.write_text("\n".join(names) + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"Could not write usernames.txt: {exc}", flush=True)
    return names


def is_owner(interaction):
    return interaction.guild is not None and interaction.user.id == interaction.guild.owner_id


async def send_name(channel):
    names = state["names"]
    if state["index"] >= len(names):
        state["index"] = 0
    name = names[state["index"]]
    state["index"] += 1
    msg = await channel.send(f"Try this name: **{name}** ({state['index']}/{len(names)})")
    await msg.add_reaction(UP)
    await msg.add_reaction(DOWN)
    state["msg_id"] = msg.id
    state["mode"] = "name"


async def send_ask(channel):
    msg = await channel.send("Nice! Do you wanna go again?")
    await msg.add_reaction(UP)
    await msg.add_reaction(DOWN)
    state["msg_id"] = msg.id
    state["mode"] = "ask"


@tree.command(name="start", description="Start sending names (server owner only)")
async def start(interaction: discord.Interaction):
    if not is_owner(interaction):
        await interaction.response.send_message("Only the server owner can use this.", ephemeral=True)
        return
    names = load_names()
    if not names:
        await interaction.response.send_message("usernames.txt is empty or missing.", ephemeral=True)
        return
    state["names"] = names
    state["index"] = 0
    state["channel_id"] = interaction.channel_id
    await interaction.response.send_message("Started. React on my names: thumbs up = worked, thumbs down = try another.", ephemeral=True)
    await send_name(interaction.channel)


@tree.command(name="stop", description="Stop sending names (server owner only)")
async def stop(interaction: discord.Interaction):
    if not is_owner(interaction):
        await interaction.response.send_message("Only the server owner can use this.", ephemeral=True)
        return
    if state["mode"] == "idle":
        await interaction.response.send_message("It is not running.", ephemeral=True)
        return
    state["mode"] = "idle"
    state["msg_id"] = None
    await interaction.response.send_message("Stopped.", ephemeral=True)


@bot.event
async def on_raw_reaction_add(payload: discord.RawReactionActionEvent):
    if bot.user is None or payload.user_id == bot.user.id:
        return
    if payload.guild_id is None:
        return
    if state["mode"] == "idle" or payload.message_id != state["msg_id"]:
        return
    guild = bot.get_guild(payload.guild_id)
    if guild is None or payload.user_id != guild.owner_id:
        return
    emoji = payload.emoji.name
    if emoji not in (UP, DOWN):
        return
    channel = bot.get_channel(payload.channel_id or state["channel_id"])
    if channel is None:
        return
    try:
        if state["mode"] == "name":
            if emoji == UP:
                await send_ask(channel)
            else:
                await send_name(channel)
        elif state["mode"] == "ask":
            if emoji == UP:
                await send_name(channel)
            else:
                state["mode"] = "idle"
                state["msg_id"] = None
                await channel.send("Ok, stopped. Use /start when you want more names.")
    except Exception as exc:
        print(f"Reaction flow failed: {exc}", flush=True)


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}", flush=True)
    for guild in bot.guilds:
        try:
            tree.copy_global_to(guild=guild)
            synced = await tree.sync(guild=guild)
            print(f"Commands synced in {guild.name}: {[c.name for c in synced]}", flush=True)
        except Exception as exc:
            print(f"Command sync failed in {guild.id}: {exc}", flush=True)


if __name__ == "__main__":
    if not TOKEN:
        print("Missing DISCORD_TOKEN. Add it in your host settings.", flush=True)
        raise SystemExit(1)
    bot.run(TOKEN)
