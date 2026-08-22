"""/stats — approval counters, reach and process health."""

from __future__ import annotations

import logging
import time

from pyrogram import Client, filters
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, Message

from config import Config
from database import get_db
from helpers import animate as anim
from helpers import keyboards as k
from helpers import texts as t
from helpers.state import Runtime

log = logging.getLogger("stats")

DAY = 86400.0


async def render_stats(is_admin: bool = False) -> str:
    db = get_db()

    total = await db.total_requests()
    today = await db.requests_since(DAY)
    week = await db.requests_since(DAY * 7)
    hour = await db.requests_since(3600)
    chats = await db.total_chats()

    lines = [
        "Total approved: <b>%s</b>" % t.group_num(total),
        "Last 24 hours: <b>%s</b>" % t.group_num(today),
        "Last 7 days: <b>%s</b>" % t.group_num(week),
        "Last hour: <b>%s</b>" % t.group_num(hour),
        "Chats served: <b>%s</b>" % t.group_num(chats),
    ]

    if is_admin:
        users = await db.total_users()
        active = await db.total_users(only_active=True)
        unique = await db.unique_requesters()
        lines.extend(
            [
                "",
                "Users reachable: <b>%s</b> of %s"
                % (t.group_num(active), t.group_num(users)),
                "Unique members: <b>%s</b>" % t.group_num(unique),
                "Approved this run: <b>%s</b>" % t.group_num(Runtime.approved),
                "Failed approvals: <b>%s</b>" % t.group_num(Runtime.approve_errors),
                "Undeliverable greetings: <b>%s</b>" % t.group_num(Runtime.welcome_failed),
                "Database: <b>%s</b>" % t.human_bytes(db.size_bytes()),
            ]
        )

    body = "\n".join(lines)
    return (
        "<b>Statistics</b>\n\n"
        "<blockquote>%s</blockquote>\n\n"
        "Uptime <code>%s</code>" % (body, t.human_time(time.time() - Runtime.started_at))
    )


async def render_top_chats() -> str:
    db = get_db()
    rows = await db.top_chats(limit=10)

    if not rows:
        return "<b>Top chats</b>\n\nNo approvals recorded yet."

    lines = []
    for index, row in enumerate(rows, start=1):
        title = t.esc(row["title"]) or "<code>%d</code>" % row["chat_id"]
        lines.append("%d. %s — <b>%s</b>" % (index, title, t.group_num(row["count"])))

    return "<b>Top chats</b>\n\n<blockquote>%s</blockquote>" % "\n".join(lines)


@Client.on_message(filters.command("stats") & filters.private)
async def stats_command(client: Client, message: Message) -> None:
    user = message.from_user
    is_admin = Config.is_admin(user.id)

    final = await render_stats(is_admin)
    markup = k.stats_screen(is_admin)

    frames = anim.build_steps(
        "Collecting", ("Counting approvals", "Measuring reach"), sub=1, width=12
    )
    await anim.send_and_play(
        client,
        message.chat.id,
        frames,
        final=final,
        keyboard=markup,
        skip=not Runtime.allow_animation(user.id),
    )


@Client.on_callback_query(filters.regex(r"^stats:"))
async def stats_callbacks(client: Client, query: CallbackQuery) -> None:
    action = query.data.split(":", 1)[1]
    is_admin = Config.is_admin(query.from_user.id)

    if action == "chats":
        if not is_admin:
            await query.answer("Owner only.", show_alert=True)
            return
        await query.answer()
        await anim.safe_edit(query.message, await render_top_chats(), k.stats_screen(is_admin))
        return

    # refresh
    await query.answer("Updated")
    await anim.safe_edit(
        query.message, await render_stats(is_admin), k.stats_screen(is_admin)
    )
