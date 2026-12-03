import asyncio
import hashlib
import hmac
import json
import logging
import os
import sqlite3
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl

from aiohttp import web
from roulette_engine import credit_progress, draw


def authenticate(raw, token):
    try:
        data = dict(parse_qsl(raw, strict_parsing=True))
        signature = data.pop("hash")
        check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
        key = hmac.digest(b"WebAppData", token.encode(), "sha256")
        expected = hmac.new(key, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected) or not -30 <= time.time()-int(data["auth_date"]) <= 86400:
            raise ValueError()
        return int(json.loads(data["user"])["id"])
    except (ValueError, KeyError, TypeError):
        raise web.HTTPUnauthorized(text="Откройте приложение заново через бота.")


async def start(core):
    url = core.MINI_APP_URL
    conn = sqlite3.connect(os.getenv("ROULETTE_DB", "roulette.sqlite3"))
    conn.row_factory = sqlite3.Row
    conn.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS wallet(uid INTEGER PRIMARY KEY, balance INTEGER DEFAULT 0,
        progress INTEGER DEFAULT 0, completed TEXT DEFAULT '[]', repeat TEXT);
    CREATE TABLE IF NOT EXISTS invoice(id TEXT PRIMARY KEY, uid INTEGER, amount INTEGER,
        url TEXT, created INTEGER, status TEXT DEFAULT 'PENDING');
    CREATE TABLE IF NOT EXISTS spin(uid INTEGER, nonce TEXT, prize TEXT, PRIMARY KEY(uid,nonce));
    CREATE TABLE IF NOT EXISTS delivery(uid INTEGER, nonce TEXT, tariff TEXT, link TEXT,
        expiry INTEGER DEFAULT 0, sent INTEGER DEFAULT 0, PRIMARY KEY(uid,nonce,tariff));
    """)
    def wallet(uid):
        conn.execute("INSERT OR IGNORE INTO wallet(uid) VALUES (?)", (uid,))
        return conn.execute("SELECT * FROM wallet WHERE uid=?", (uid,)).fetchone()

    creating = set()

    async def api(req):
        uid = authenticate(req.headers.get("X-Telegram-Init-Data", ""), core.BOT_TOKEN)
        action = req.match_info["action"]
        result = {}
        with conn:
            row = wallet(uid)
            if action == "state":
                return web.json_response({"balance": row["balance"]})
        body = await req.json()
        if action == "invoice":
            amount = body.get("amount")
            if type(amount) is not int or not 1 <= amount <= 100000:
                raise web.HTTPBadRequest(text="Введите сумму от 1 до 100 000 ₽.")
            now = int(time.time())
            recent = conn.execute("SELECT * FROM invoice WHERE uid=? AND created>? ORDER BY created DESC", (uid, now-1800)).fetchall()
            for inv in recent:
                if inv["amount"] == amount and inv["status"] == "PENDING" and inv["created"] > now-600:
                    return web.json_response({"url": inv["url"]})
            if len(recent) >= 2 or uid in creating:
                raise web.HTTPTooManyRequests(text="Попробуйте создать счёт позже.")
            creating.add(uid)
            try:
                inv = await core.platega_create_transaction(amount,"sbp","Пополнение баланса рулетки",str(uuid.uuid4()),url)
                if not inv:
                    raise web.HTTPBadGateway(text="Platega не создала счёт.")
                with conn:
                    conn.execute("INSERT INTO invoice(id,uid,amount,url,created) VALUES(?,?,?,?,?)",
                                 (inv["transaction_id"],uid,amount,inv["pay_url"],now))
                return web.json_response({"url":inv["pay_url"]})
            finally:
                creating.discard(uid)
        if action != "spin":
            raise web.HTTPNotFound()
        try:
            nonce = str(uuid.UUID(body["nonce"]))
        except (ValueError, KeyError, TypeError, AttributeError):
            raise web.HTTPBadRequest()
        with conn:
            row = wallet(uid)
            prior = conn.execute("SELECT prize FROM spin WHERE uid=? AND nonce=?", (uid,nonce)).fetchone()
            if prior:
                prize = prior["prize"]
            else:
                if row["balance"] < 50:
                    raise web.HTTPConflict(text="Для прокрутки нужно 50 ₽.")
                prize, progress, completed, repeat = draw(row["progress"],json.loads(row["completed"]),row["repeat"])
                conn.execute("UPDATE wallet SET balance=balance-50,progress=?,completed=?,repeat=? WHERE uid=?",
                             (progress,json.dumps(completed),repeat,uid))
                conn.execute("INSERT INTO spin VALUES(?,?,?)",(uid,nonce,prize))
                if prize:
                    tariffs = core.BUNDLE_KEYS if prize == core.BUNDLE_KEY else [prize]
                    conn.executemany("INSERT INTO delivery(uid,nonce,tariff) VALUES(?,?,?)",
                                     [(uid,nonce,k) for k in tariffs])
            result.update(balance=wallet(uid)["balance"],prize=prize)
        return web.json_response(result)

    async def payments():
        for inv in conn.execute("SELECT * FROM invoice WHERE status='PENDING' ORDER BY created").fetchall():
            status = await core.platega_get_status(inv["id"])
            if status not in {"CONFIRMED","CANCELED","CANCELLED","CHARGEBACKED","EXPIRED"}:
                continue
            with conn:
                updated = conn.execute("UPDATE invoice SET status=? WHERE id=? AND status='PENDING'", (status,inv["id"]))
                if updated.rowcount and status == "CONFIRMED":
                    row = wallet(inv["uid"])
                    progress = credit_progress(row["progress"],json.loads(row["completed"]),inv["amount"])
                    conn.execute("UPDATE wallet SET balance=balance+?,progress=? WHERE uid=?",(inv["amount"],progress,inv["uid"]))

    async def deliveries():
        for job in conn.execute("SELECT d.*,s.prize FROM delivery d JOIN spin s USING(uid,nonce) WHERE sent=0").fetchall():
            try:
                uid, nonce, tariff = job["uid"],job["nonce"],job["tariff"]
                core.db.add_tariff(uid,tariff)
                if job["prize"] == core.BUNDLE_KEY:
                    core.db.add_tariff(uid,core.BUNDLE_KEY)
                link = job["link"]
                if not link or job["expiry"] <= time.time()+30:
                    chat = core.channel_id_for(tariff)
                    until = datetime.now().astimezone()+timedelta(seconds=core.LINK_EXPIRE_SECONDS)
                    invite = await core.bot.create_chat_invite_link(chat,creates_join_request=True,expire_date=until)
                    link = invite.invite_link
                    core.db.save_invite_link(link,chat,tariff,uid,intended_user_id=uid)
                    with conn:
                        conn.execute("UPDATE delivery SET link=?,expiry=? WHERE uid=? AND nonce=? AND tariff=?",
                                     (link,int(until.timestamp()),uid,nonce,tariff))
                name = (core.db.get_tariff(tariff) or {}).get("name",tariff)
                await core.bot.send_message(uid,f"🎉 Ваш приват «{name}»\n{link}")
                with conn:
                    conn.execute("UPDATE delivery SET sent=1 WHERE uid=? AND nonce=? AND tariff=?",(uid,nonce,tariff))
            except Exception:
                logging.exception("Ошибка отправки выигрыша")

    async def worker(job, interval):
        while True:
            try:
                await job()
            except Exception:
                logging.exception("Ошибка обработки рулетки")
            await asyncio.sleep(interval)

    async def home(req):
        return web.FileResponse(Path(__file__).with_name("roulette.html"))
    app = web.Application(client_max_size=16384)
    app.router.add_get("/",home)
    app.router.add_post("/api/{action}",api)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner,os.getenv("HOST","0.0.0.0"),int(os.getenv("PORT","3000"))).start()
    return runner, asyncio.create_task(worker(payments,10)), asyncio.create_task(worker(deliveries,5))
