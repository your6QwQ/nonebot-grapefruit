import re
import datetime as dt
import time
import json
import random
import collections
import sqlite3 as sql
from typing import Any, Literal, Optional
import nonebot
from nonebot import get_plugin_config, logger, require, rule, params
require("nonebot_plugin_alconna")
from arclet.alconna import Subcommand
from nonebot_plugin_alconna import on_alconna, Alconna, Option, Args, Field, Arparma, Match
require("nonebot_plugin_apscheduler")
from nonebot_plugin_apscheduler import scheduler
require("nonebot_plugin_localstore")
from nonebot_plugin_localstore import get_config_dir, get_data_dir, get_data_file
from nonebot.adapters.onebot.v11 import Bot, Message, GroupRequestEvent, MessageSegment, RequestEvent, Event
from nonebot.plugin import PluginMetadata
from nonebot.permission import SUPERUSER
from nonebot.typing import T_State
from jinja2 import Template

from .config import Config, GrapeConfigInfo

__plugin_meta__ = PluginMetadata(
    name="grapefruit",
    description="葡萄柚（柚子）插件，by your6, to 晗烁.",
    usage="晗烁群管理",
    config=Config,
)

faces_path = get_data_file("grapefruit", "faces.json")
if not faces_path.is_file():
    with open(faces_path, "w+"):
        faces_path.write_text("[\n]")
faces: list = json.load(open(faces_path, 'r'))
cfg = get_plugin_config(Config)
db: Optional[sql.Connection] = None 
def db_init():
    global db
    db = sql.connect(get_data_dir("grapefruit") / "grapefruit.db")
    db_cursor = db.cursor()
    db_cursor.execute("""CREATE TABLE IF NOT EXISTS members (
        userid INTEGER PRIMARY KEY)""")
    db_cursor.execute("""CREATE TABLE IF NOT EXISTS sign_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        userid INTEGER NOT NULL,             
        points INTEGER NOT NULL,
        created_at TEXT DEFAULT (datetime('now')), 
        FOREIGN KEY(userid) REFERENCES users(userid) ON DELETE CASCADE)""")
    db_cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_sign_user_date ON sign_records(userid, created_at)")
    db_cursor.execute("""CREATE TABLE IF NOT EXISTS sign_stats (
        userid INTEGER PRIMARY KEY,
        total_days INTEGER DEFAULT 0,
        continuous_days INTEGER DEFAULT 0,
        total_points INTEGER DEFAULT 0,
        last_sign_date TEXT,
        FOREIGN KEY(userid) REFERENCES users(userid) ON DELETE CASCADE)""")
    db.commit()
if cfg.grapefruit.toggle_enable_signin:
    db_init()

# =============================================

# 自定义的工具函数

# =============================================

def render_msg(msg: list[dict[str, Any]] | str, **kwargs) -> Message:
    current_time = dt.datetime.now()
    sdate = current_time.strftime("%y/%m/%d")
    stime = current_time.time().isoformat()
    sdatetime = current_time.strftime("%y/%m/%d-%H:%M:%S")

    if isinstance(msg, str):
        try:
            msg = json.loads(msg)
            if not isinstance(msg, list):
                msg = str(msg)
        except:
            pass

    if isinstance(msg, str):
        template = Template(msg)
        return Message(template.render(time=stime, date=sdate, datetime=sdatetime, **kwargs))
    elif isinstance(msg, list):
        que = collections.deque()
        for seg in msg:
            if seg["type"] == "random_face":
                if not faces:
                    logger.warning("faces is empty but 'random_face' was found!")
                que.append(MessageSegment(type="mface", data=random.choice(faces)))
                continue
            if "data" in seg.keys():
                for key, value in seg["data"].items():
                    if isinstance(value, str):
                        seg["data"][key] = Template(value).render(time=stime, date=sdate, datetime=sdatetime, **kwargs)
                que.append(MessageSegment(type=seg["type"], data=seg["data"]))
            else:
                que.append(MessageSegment(type=seg["type"]))
        return Message(list(que))

def clock(sep: int = 2):
    last_true = 0
    async def call():
        nonlocal last_true
        temp = time.time()
        if temp - last_true > sep:
            last_true = temp
            return True
        return False
    return call


# =============================================

# 用于测试的指令

# =============================================

# 问候语
say_hello = nonebot.on_command("say_hello", aliases={"hello", "hi", "问候"}, rule=rule.to_me() & clock(), permission=SUPERUSER, block=True)

@say_hello.handle()
async def say_hello_handle():
    msg = render_msg([{"type": "text", "data": {"text":"This is GrapeFruit!\ncurrent server time: {{ datetime }}"}}, {"type": "random_face"}])
    await say_hello.finish(msg)

# DEBUG
from_superusers = nonebot.on_message(rule=rule.to_me(), permission=SUPERUSER, priority=20, block=False)

@from_superusers.handle()
async def from_superusers_handle(event: Event):
    msg: Message = event.get_message()
    logger.warning("unhandled message from SUPERUSER - " + str(event.get_user_id()))
    logger.warning("unhandled message[" + str(len(msg)) + "]: " + str(msg))
    
    if len(msg) == 1 and "emoji_package_id" in msg[0].data.keys():
        faces.append({
            "summary": msg[0].data["summary"],
            "emoji_id": msg[0].data["emoji_id"],
            "emoji_package_id": msg[0].data["emoji_package_id"],
            "key": msg[0].data["key"]
        })
        emoji_id = msg[0].data["emoji_id"]
        with open(faces_path, "w+") as f:
            json.dump(faces, f, ensure_ascii=False, indent=4)
        logger.success(f"emoji added: {emoji_id=}")
        await from_superusers.finish(f"emoji added: {emoji_id=}")

echo_command = Alconna("echo", Args["_msg", str])

echo = on_alconna(echo_command, rule=rule.to_me(), permission=SUPERUSER, block=True)

@echo.handle()
async def echo_command_handle(_msg: Match[str]):
    if _msg.available:
        msg = render_msg(_msg.result)
        await echo.finish(msg)

what_command = Alconna("what")

what = on_alconna(what_command, rule=rule.to_me(), permission=SUPERUSER, block=True)

@what.handle()
async def what_command_handle():
    msg = await what.prompt("请输入消息", timeout=20, block=True)
    await what.send(str(msg))
    await what.finish()

# =============================================

# 登录状态保活日志

# =============================================

@scheduler.scheduled_job("interval", hours=2, id="keep_alive")
async def keep_alive_handle():
    temp = cfg.grapefruit.message_keepalive_to
    if not temp:
        return
    elif temp == "self":
        temp = None
    
    timestr = time.strftime("%y.%m.%d-%H:%M:%S", time.localtime(time.time()))
    for self_id, bot in nonebot.get_bots().items():
        if temp is None:
            await bot.send_private_msg(user_id=self_id, message="It is still alive! " + timestr)
        else:
            await bot.send_private_msg(user_id=temp, message="It is still alive! " + timestr)
    logger.success("Succeeded in sending alive message.")

# 帮助
list_help = nonebot.on_command("list_help", aliases={"?", "？", "doc", "help", "帮助"}, rule=rule.to_me() & clock(), permission=SUPERUSER, block=True)

@list_help.handle()
async def list_help_handle(args: Message = params.CommandArg()):
    s = args.extract_plain_text().strip()
    if s in ("config", "settings", "cfg"):
        ret = "配置帮助如下：\n"
        for k, v in GrapeConfigInfo().model_dump().items():
            ret += " - " + k + ": " + v + "\n"
        await list_help.finish(ret)
    else:
        await list_help.finish("""命令列表如下('|'表示别名)：
    SUPERUSER可用：
     - say_hello|hello|hi: 问候语，检查插件是否成功安装。
     - list_help|?|doc|help: 显示该列表，
         --  config|cfg|settings: 显示配置项功能
     - set_config|set: 进行插件配置
     - list_config|config|cfg|settings: 显示当前配置

    普通用户可用：
     - 开发中

    后台运行：
     - 简单处理进群请求""")

# =============================================

# 用于配置项的指令

# =============================================

# 检查配置项
list_config = nonebot.on_command("list_config", aliases={"config", "cfg", "settings"}, rule=rule.to_me() & clock(), permission=SUPERUSER, block=True)

def cfg_dumps(obj: Any):
    return json.dumps(obj, ensure_ascii=False)

@list_config.handle()
async def list_config_handle():
    ret = "当前配置如下: \n"
    for k, v in cfg.grapefruit.model_dump().items():
        ret += str(k) + " = " + cfg_dumps(v) + "\n"
    await list_config.finish(ret)


# 修改配置项
set_config_command = Alconna(
    "set_config",
    Args["key", str, Field(completion=lambda: "请输入配置项名称")],
    Args["value", str, Field(completion=lambda: "请输入配置项值")],
    Option("-y|--yes")
)

set_config = on_alconna(set_config_command, rule=rule.to_me() & clock(), permission=SUPERUSER, block=True, aliases={"set"}, comp_config={"lite": True, "block": True})

@set_config.handle()
async def set_config_handle(arparma: Arparma, key: Match[str], value: Match[str]):
    if not key.available or not value.available:
        await set_config.finish("响应超时，参数不完整，配置项修改已中止")
    if "yes" not in arparma.options.keys():
        resp = await set_config.prompt("是否确认进行修改(y/N)", timeout=15, block=True)
        if resp is None:
            await set_config.finish("响应超时，未确认修改，配置项修改已中止")
        elif resp.extract_plain_text().strip().lower() not in ("y", "yes", "是"):
            await set_config.finish("配置项修改已中止")
    
    t0, t1 = key.result, value.result

    try:
        value = json.loads(t1)
    except json.JSONDecodeError:
        pass

    if not hasattr(cfg.grapefruit, t0):
        await set_config.finish("配置项不存在")
    else:
        setattr(cfg.grapefruit, t0, t1)
        await set_config.finish(f"配置项已更新，{key.result}={cfg_dumps(value)}")


# =============================================

# function 1: 群请求自动处理

# =============================================

# 处理群请求
async def is_group_request(event: RequestEvent):
    return event.request_type == "group"
group_request = nonebot.on_request(rule=is_group_request)

@group_request.handle()
async def group_request_handle(bot: Bot, event: GroupRequestEvent):
    info = await bot.get_stranger_info(user_id=event.user_id)
    if info["qqLevel"] < cfg.grapefruit.limit_entry_level:
        await event.reject(bot, reason=cfg.grapefruit.message_reject_level)
        logger.success(str(info["user_id"]) + " - Rejected Request for level: " + str(info["qqLevel"]) + "<" + str(cfg.grapefruit.limit_entry_level))
        await group_request.finish()
    logger.success(str(info["user_id"]) + " - Level Passed: " + str(info["qqLevel"]))
    if cfg.grapefruit.limit_entry_comment and re.match(cfg.grapefruit.limit_entry_comment, str(event.comment)):
        await event.reject(bot, reason=cfg.grapefruit.message_reject_comment)
        logger.success(str(info["user_id"]) + " - Rejected Request for comment: " + str(event.comment))
        await group_request.finish()
    logger.success(str(info["user_id"]) + " - Comment Passed: " + str(event.comment))
    if cfg.grapefruit.toggle_auto_pass:
        await event.approve(bot)
        logger.success(str(info["user_id"]) + " has joined the group through GrapeFruit")
        await group_request.finish()

# =============================================

# function 2: 签到

# =============================================

async def signin_enabled():
    return cfg.grapefruit.toggle_enable_signin

async def signin_tome(bot: Bot, event: Event, state: T_State):
    return not cfg.grapefruit.toggle_sign_to_me or await rule.to_me()(bot, event, state)

signin = nonebot.on_command("signin" , aliases={"sign", "sn", "签到", "早"}, rule=rule.Rule(signin_tome, clock(), signin_enabled), block=True)

@signin.handle()
async def checkin_handle(bot: Bot, event: Event):
    finish_msg = None
    userid = event.get_user_id()
    session_id = event.get_session_id()
    session_type = "group" if session_id.startswith("group") else "private"
    session_id = int(session_id.split('_')[1] if session_type == "group" else session_id)
    userid = int(userid)

    assert(isinstance(db, sql.Connection))
    cursor = db.cursor()
    row = cursor.execute("SELECT * FROM members WHERE userid = ?", (userid,)).fetchone()
    if row is None:
        cursor.execute("INSERT INTO members VALUES (?)", (userid,))

    today = dt.datetime.now()
    row = cursor.execute("SELECT userid, total_days, continuous_days, total_points, last_sign_date FROM sign_stats WHERE userid = ?", (userid,)).fetchone()
    if row is None:
        cursor.execute("INSERT INTO sign_stats(userid) VALUES (?)", (userid,))
        row = (userid, 0, 0, 0, (today.date()-dt.timedelta(days=1)).isoformat())

    userid, total_days, continuous_days, total_points, last_signed = row
    last_signed = dt.datetime.fromisoformat(last_signed + "T04:00:00")
    if last_signed + dt.timedelta(days=1) <= today:
        if last_signed - today < dt.timedelta(days=2):
            continuous_days += 1
        else:
            continuous_days = 1
        total_days += 1
        points = random.randint(1, 100)
        total_points += points
        last_signed = today.date().isoformat()
        cursor.execute("INSERT INTO sign_records (userid, points) VALUES (?, ?)", (userid, points))
        cursor.execute("UPDATE sign_stats SET total_days = ?, continuous_days = ?, total_points = ?, last_sign_date = ? WHERE userid = ?", (total_days, continuous_days, total_points, last_signed, userid))
        finish_msg = render_msg(cfg.grapefruit.message_signin_success, points=points, total_points=total_points, last_signed=last_signed, total_days=total_days, continuous_days=continuous_days, userid=userid)
    else:
        finish_msg = render_msg(cfg.grapefruit.message_signin_failed, total_points=total_points, last_signed=last_signed, total_days=total_days, continuous_days=continuous_days, userid=userid)
        
    db.commit()
    cursor.close()
    
    await bot.send_msg(message_type=session_type, group_id=session_id, user_id=userid, message=finish_msg)
    await signin.finish()

# =============================================

# function 3: 定时消息

# =============================================

def gen_send_msg(botid: str, session_type: Literal["group", "private"], session_id: str, msg: Message):
    async def wrapped():
        nonlocal botid, session_type, session_id, msg
        bot = nonebot.get_bot(botid)
        if bot is None:
            return
        else:
            await bot.send_msg(message_type=session_type, user_id=int(session_id), group_id=int(session_id), message=msg)
    return wrapped

cron_jobs_command = Alconna(
    "cron_jobs",
    Subcommand(
        "list|ls",
    ),
    Subcommand(
        "add",
        Args["minute", str],
        Args["hour", str],
        Args["date", str],
        Args["month", str],
        Args["weekday", str],
        Args["session_type", str, Field(completion=lambda: "'group' or 'private'")],
        Args["session_id", str, Field(completion=lambda: "向谁(ID)发送")],
        Args["msg", str, Field(completion=lambda: "请输入消息体")],
        Option("--name|-n", Args["name", str]),
    ),
    Subcommand(
        "remove|rm",
        Args["name", str]
    )
)

job_list: list[tuple[str, str, str, str]] = []
cron_jobs = on_alconna(cron_jobs_command, rule=rule.to_me() & clock(), permission=SUPERUSER, block=True, aliases={"cron", "job"}, comp_config={"lite": True, "block": True})

@cron_jobs.assign("list")
async def cron_jobs_list_handle():
    msg = "以下是定时任务列表：\n"
    for tup in job_list:
        msg += " - " + ' '.join(map(repr, tup)) + '\n'
    await cron_jobs.finish(msg)

@cron_jobs.assign("add")
async def cron_jobs_add_handle(bot: Bot, minute: Match[str], hour: Match[str], date: Match[str], month: Match[str], weekday: Match[str], session_type: Match[str], session_id: Match[str], msg: Match[str], name: Match[str]):
    if not (minute.available and hour.available and date.available and month.available and weekday.available and session_type.available and session_id.available and msg.available):
        await cron_jobs.finish("参数不完整，或输入超时")
    if len(job_list) == 32:
        await cron_jobs.finish("job len maximum 32")
    realname = "job" + str(len(job_list)).rjust(2, '0')
    if name.available and name.result is not None:
        realname = name.result
    for item in job_list:
        if realname == item[0]:
            await cron_jobs.finish("job name already exists!")
    if session_type.result not in ("private", "group"):
        await cron_jobs.finish("session_type can only be 'private' or 'group'")
    try:
        job = scheduler.add_job(gen_send_msg(bot.self_id, session_type.result, session_id.result, render_msg(msg.result)), "cron", id=realname, name=realname, minute=minute.result, hour=hour.result, day=date.result, month=month.result, day_of_week=weekday.result);
    except:
        await cron_jobs.finish("添加任务失败，请检查语法错误")
    job_list.append((realname, session_type.result, session_id.result, msg.result if len(msg.result) < 16 else msg.result[:13]+"..."))
    realmsg = msg.result
    try:
        realmsg = json.loads(realmsg)
    except:
        pass
    former_jobs.append({"botid": bot.self_id, "name": realname, "session_type": session_type.result, "session_id": session_id.result, "msg": realmsg, "cron_str": ' '.join((minute.result, hour.result, date.result, month.result, weekday.result))})
    with open(former_jobs_path, "w+") as f:
        json.dump(former_jobs, f, indent=4)
        logger.success("added job to jobs.json")
    await cron_jobs.finish("job added: " + str(job_list[-1]))

@cron_jobs.assign("remove")
async def cron_jobs_remove_handle(name: str):
    length = len(job_list)
    idx = -1
    for i in range(length):
        if job_list[i][0] == name:
            scheduler.remove_job(job_list[i][0])
            idx = i
            break
    if idx == -1:
        await cron_jobs.finish(name + " not exists.")
    del job_list[idx]
    del former_jobs[idx]
    with open(former_jobs_path, "w+") as f:
        json.dump(former_jobs, f, indent=4)
    await cron_jobs.finish(name)

former_jobs_path = get_config_dir("grapefruit") / "jobs.json"
try:
    with open(former_jobs_path, "r+") as f:
        former_jobs = json.load(f)
    if not isinstance(former_jobs, list):
        raise RuntimeError("former_jobs dump failed.")
except:
    former_jobs = []
    with open(former_jobs_path, "w+") as f:
        json.dump(former_jobs, f, indent=4)

valid_former_jobs = []
for job in former_jobs:
    if not isinstance(job, dict) or not {"botid", "name", "session_type", "session_id", "msg", "cron_str"}.issubset(job.keys()):
        if not isinstance(job, dict):
            logger.warning("job not dict")
            continue
        logger.warning("failed to load one job in jobs: " + json.dumps(list({"botid", "name", "session_type", "session_id", "msg", "cron_str"}.difference(job.keys()))))
        continue
    valid_former_jobs.append(job)
    botid, name, session_type, session_id, msg, cron_str = job["botid"], job["name"], job["session_type"], job["session_id"], job["msg"], job["cron_str"]
    _msg = msg if isinstance(msg, str) else json.dumps(msg)
    _msg = _msg if len(_msg) < 16 else _msg[:13] + "..."
    job_list.append((name, session_type, session_id, _msg))
    minute, hour, month, date, weekday = cron_str.split()    
    scheduler.add_job(gen_send_msg(botid, session_type, session_id, render_msg(msg)), "cron", id=name, name=name, minute=minute, hour=hour, day=date, month=month, day_of_week=weekday)
    logger.success("job loaded: " + name)
with open(former_jobs_path, "w+") as f:
    json.dump(valid_former_jobs, f, indent=4)
    
