"""Username Sniper - loops over a list of short usernames and reports each lap.

Server owner commands: /start and /stop. No @everyone pings.

Note: Discord gives bots no endpoint to check or claim usernames. The loop
only moves through the list and posts the lap number. Try names by hand in
Discord: User Settings -> My Account -> Username.
"""

import asyncio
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
# Seconds to wait between names. Default 1s: one full lap takes about 83 minutes.
try:
    DELAY = max(0.05, float(os.environ.get("CHECK_DELAY", "1")))
except ValueError:
    DELAY = 1.0

intents = discord.Intents.default()
bot = discord.Client(intents=intents)
tree = app_commands.CommandTree(bot)

state = {"task": None, "lap": 0, "channel_id": None, "speed": DELAY}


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


async def run_loop(channel_id, names, delay):
    channel = bot.get_channel(channel_id)
    while True:
        for _ in names:
            await asyncio.sleep(delay)
        state["lap"] += 1
        if channel is not None:
            try:
                await channel.send(
                    f"Lap {state['lap']} - went through all {len(names)} names.",
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except Exception as exc:
                print(f"Lap message failed: {exc}", flush=True)


@tree.command(name="start", description="Start the username loop (server owner only)")
async def start(interaction: discord.Interaction):
    if not is_owner(interaction):
        await interaction.response.send_message("Only the server owner can use this.", ephemeral=True)
        return
    task = state["task"]
    if task is not None and not task.done():
        await interaction.response.send_message(f"Already running. Lap {state['lap']}.", ephemeral=True)
        return
    names = load_names()
    if not names:
        await interaction.response.send_message("usernames.txt is empty or missing.", ephemeral=True)
        return
    state["lap"] = 0
    state["channel_id"] = interaction.channel_id
    state["task"] = asyncio.create_task(run_loop(interaction.channel_id, names, DELAY))
    await interaction.response.send_message(
        f"Started. {len(names)} names per lap. I post here after each lap. No pings."
    )


@tree.command(name="stop", description="Stop the username loop (server owner only)")
async def stop(interaction: discord.Interaction):
    if not is_owner(interaction):
        await interaction.response.send_message("Only the server owner can use this.", ephemeral=True)
        return
    task = state["task"]
    if task is None or task.done():
        await interaction.response.send_message("It is not running.", ephemeral=True)
        return
    task.cancel()
    state["task"] = None
    await interaction.response.send_message(f"Stopped at lap {state['lap']}.", ephemeral=True)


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
