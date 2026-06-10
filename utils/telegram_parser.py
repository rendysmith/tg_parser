import asyncio
import logging
import os
import random
import time
from datetime import datetime, timedelta

import pandas as pd
import pyrogram.errors.exceptions.not_acceptable_406
from pyrogram import Client
from pyrogram.errors.exceptions.bad_request_400 import UserAlreadyParticipant

from utils.config import PARSER_PAUSE_SECONDS, SESSION_COOLDOWN_SECONDS, get_spreadsheet_ids, validate_config
from utils.gs_editor import GConnect

logger = logging.getLogger(__name__)
gc = GConnect()

time_now = time.time()
time_7days = time.time() + (5 * 24 * 3600)

POSITIONS = {
    "main": "Python developer (AI Engineer)",
    "teacher": "English teacher",
}


def convert_to_list(phrase: str) -> list:
    if not phrase or pd.isna(phrase):
        return []
    return [item.strip() for item in str(phrase).split(",") if item.strip()]


async def get_avg_interval(dates):
    if len(dates) < 2:
        return 3600
    dates.sort()
    intervals = [(dates[i + 1] - dates[i]).total_seconds() for i in range(len(dates) - 1)]
    return sum(intervals) / len(intervals)


def filter_message(msg_text, user_row):
    white_any = convert_to_list(user_row.get("white_list_any", ""))
    white_all = convert_to_list(user_row.get("white_list_all", ""))
    black_any = convert_to_list(user_row.get("black_list_any", ""))
    black_all = convert_to_list(user_row.get("black_list_all", ""))

    if not any([white_any, white_all, black_any, black_all]):
        return False

    msg_l = msg_text.lower()
    wlan = True if not white_any else any(w.lower() in msg_l for w in white_any)
    wlal = True if not white_all else all(w.lower() in msg_l for w in white_all)
    blan = True if not black_any else not any(b.lower() in msg_l for b in black_any)
    blal = True if not black_all else not all(b.lower() in msg_l for b in black_all)
    return wlan and wlal and blan and blal


async def process_channels_with_client(
    client, channels_chunk, manager, sets_df, msgs, ss_id_from, ss_id_to, position
):
    temp_msg = []
    tag = str(client.api_id)[:3]

    for idx_in_df, row in channels_chunk.iterrows():
        channel = row["channels"]
        logger.info("[%s] Processing channel: @%s", tag, channel)

        try:
            if "t.me/+" in channel:
                try:
                    chat = await client.join_chat(channel)
                    base_url = ""
                except UserAlreadyParticipant:
                    chat = await client.get_chat(channel)
                    base_url = ""
            else:
                chat = await client.get_chat(channel)
                base_url = "https://t.me/"

            msg_dates = []
            limit = 40
            try:
                async for message in client.get_chat_history(chat_id=chat.id, limit=limit):
                    if not message.text:
                        continue

                    msg_dates.append(message.date)
                    if message.date < datetime.now() - timedelta(days=7):
                        continue

                    msg_text = message.text
                    if msg_text in msgs or msg_text in temp_msg:
                        continue
                    temp_msg.append(msg_text)

                    for _, user_row in sets_df.iterrows():
                        if not filter_message(msg_text, user_row):
                            continue

                        link = f"{base_url}{channel}/{message.id}"
                        formatted_date = message.date.strftime("%d.%m.%Y %H:%M")

                        await manager.append_data_to_sheet_scope(
                            ss_id_from,
                            "bot_msg",
                            {
                                "unix_date": int(time.time()),
                                "link": link,
                                "message": msg_text,
                            },
                        )
                        await asyncio.sleep(1)

                        await manager.append_data_to_sheet_scope(
                            ss_id_to,
                            "tgDatas",
                            {
                                "date": formatted_date,
                                "position": position,
                                "about": msg_text,
                                "link": link,
                            },
                        )
                        await asyncio.sleep(1)

                if msg_dates:
                    avg_sec = await get_avg_interval(msg_dates)
                    record_date = max(msg_dates).strftime("%Y.%m.%d")
                    pars_unix = int(time.time() + (avg_sec * limit * 0.8))
                    if pars_unix > time_7days:
                        pars_unix = time_7days

                    await manager.append_data_to_sheet_cells(
                        ss_id_from,
                        "channel_list",
                        ["last_date", "pars_unix"],
                        idx_in_df + 2,
                        [record_date, pars_unix],
                    )

            except ValueError as error:
                await manager.append_data_to_sheet_cell(
                    ss_id_from,
                    "channel_list",
                    "status",
                    idx_in_df + 2,
                    f"Ошибка получения истории {channel}",
                )
                logger.error(error)
                continue

        except Exception as e:
            logger.error("Channel %s error: %s", channel, e)
            continue

        await asyncio.sleep(random.randint(15, 30))


async def run_parser_logic(parser_type="main"):
    ids = get_spreadsheet_ids()
    ss_id_from = ids["SS_ID_FROM"] if parser_type == "main" else ids["SS_ID_FROM_T"]
    ss_id_to = ids["SS_ID_TO"] if parser_type == "main" else ids["SS_ID_T_TO"]
    position = POSITIONS[parser_type]

    async with gc as manager:
        try:
            sessions_df = await manager.read_table_id(ids["SS_ID_FROM"], "sessions")
            sets_df = await manager.read_table_id(ss_id_from, "sets")
            channels_df = await manager.read_table_id(ss_id_from, "channel_list")
            msgs_df = await manager.read_table_id(ss_id_from, "bot_msg")
        except Exception as e:
            logger.error("Google Sheets read error: %s", e)
            return

        len_channels = max(1, len(channels_df) // 6)

        channels_df["pars_unix"] = (
            pd.to_numeric(channels_df.get("pars_unix", 0), errors="coerce")
            .fillna(0)
            .astype(int)
        )
        my_channels = channels_df[channels_df["pars_unix"] < time_now]

        if my_channels.empty:
            logger.info("[%s] No channels due for parsing", parser_type)
            return

        sessions_df["wait"] = (
            pd.to_numeric(sessions_df.get("wait", 0), errors="coerce").fillna(0).astype(int)
        )
        sessions_df = sessions_df[sessions_df["wait"] < time_now]

        sessions_df["block_time"] = (
            pd.to_numeric(sessions_df.get("block_time", 0), errors="coerce")
            .fillna(0)
            .astype(int)
        )
        active_sessions = sessions_df[sessions_df["block_time"] < time_now]

        if active_sessions.empty:
            logger.warning("[%s] All sessions are blocked or on cooldown", parser_type)
            return

        session_row = active_sessions.sample(n=1).iloc[0]
        logger.info("[%s] Using session api_id=%s", parser_type, session_row["api_id"])

        client = Client(
            name=str(session_row["bot_name"]),
            api_id=int(session_row["api_id"]),
            api_hash=str(session_row["api_hash"]),
            session_string=str(session_row["session_string"]),
            in_memory=True,
        )

        try:
            async with client:
                batch = my_channels.head(int(len_channels))
                logger.info(
                    "[%s] Parsing %s of %s due channels",
                    parser_type,
                    len(batch),
                    len(my_channels),
                )
                await process_channels_with_client(
                    client,
                    batch,
                    manager,
                    sets_df,
                    msgs_df["message"].tolist() if not msgs_df.empty else [],
                    ss_id_from,
                    ss_id_to,
                    position,
                )
        except pyrogram.errors.exceptions.not_acceptable_406.AuthKeyDuplicated:
            logger.error(
                "[%s] AUTH_KEY_DUPLICATED for api_id=%s — session used elsewhere",
                parser_type,
                session_row["api_id"],
            )
        except Exception as e:
            logger.error("[%s] Client error: %s", parser_type, e)
        else:
            await manager.append_data_to_sheet_cell(
                ids["SS_ID_FROM"],
                "sessions",
                "wait",
                session_row.name + 2,
                int(time_now + SESSION_COOLDOWN_SECONDS),
            )


async def get_parser_data():
    logger.info("Run environment: GITHUB_ACTIONS=%s", os.getenv("GITHUB_ACTIONS", "false"))
    validate_config()

    errors = []

    try:
        logger.info("Starting main parser...")
        await run_parser_logic("main")
        logger.info("Main parser finished")
    except Exception as e:
        logger.error("Main parser error: %s", e)
        errors.append(str(e))

    logger.info("Waiting %s seconds between parsers...", PARSER_PAUSE_SECONDS)
    await asyncio.sleep(PARSER_PAUSE_SECONDS)

    try:
        logger.info("Starting teacher parser...")
        await run_parser_logic("teacher")
        logger.info("Teacher parser finished")
    except Exception as e:
        logger.error("Teacher parser error: %s", e)
        errors.append(str(e))

    if errors:
        raise RuntimeError("; ".join(errors))

    logger.info("Parser cycle complete")
