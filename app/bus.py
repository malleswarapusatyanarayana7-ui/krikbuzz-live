"""Redis distributes live notifications. PostgreSQL remains the ordered ball log."""
import asyncio
import secrets
import redis.asyncio as redis
from redis.exceptions import RedisError
from .config import REDIS_URL, env
from .db import dumps, loads, balls_after

CHANNEL=env("BUS_PREFIX","krikbuzz")+":demo:events"
RATE_SCRIPT="""
local t=redis.call('TIME')
local now=t[1]*1000000+t[2]
redis.call('ZREMRANGEBYSCORE',KEYS[1],'-inf',now-10000000)
if redis.call('ZCARD',KEYS[1])>=5 then return 0 end
redis.call('ZADD',KEYS[1],now,ARGV[1])
redis.call('EXPIRE',KEYS[1],11)
return 1
"""

class Bus:
    def __init__(self,hub,db):
        self.hub,self.db=hub,db
        self.client=redis.from_url(REDIS_URL,decode_responses=True)
        self.outbox=asyncio.Queue()
        self.cursor=db.execute("SELECT COALESCE(MAX(seq),0) FROM balls").fetchone()[0]

    async def allow_chat(self,user):
        return await self.client.eval(RATE_SCRIPT,1,f"{CHANNEL}:chat:{user}",secrets.token_hex(12))

    async def start(self):
        self.sub=self.client.pubsub()
        await self.sub.subscribe(CHANNEL)
        self.tasks=[asyncio.create_task(f()) for f in (self.send,self.receive,self.recover)]

    def publish(self,event):
        self.outbox.put_nowait(dumps(event))

    async def send(self):
        while True:
            raw=await self.outbox.get()
            while True:
                try:
                    await self.client.publish(CHANNEL,raw)
                    break
                except RedisError:
                    await asyncio.sleep(.3)

    def catch_up(self):
        for event in balls_after(self.db,self.cursor):
            self.cursor=event["seq"]
            self.hub.publish(event)

    async def recover(self):
        while True:
            await asyncio.sleep(.5)
            self.catch_up()

    async def receive(self):
        while True:
            try:
                msg=await self.sub.get_message(ignore_subscribe_messages=True,timeout=1)
                if not msg: continue
                event=loads(msg["data"])
                if event["type"]=="ball":
                    if event["seq"]<=self.cursor: continue
                    if event["seq"]!=self.cursor+1:
                        self.catch_up()
                        continue
                    self.cursor=event["seq"]
                self.hub.publish(event)
            except RedisError:
                await asyncio.sleep(.3)

    async def close(self):
        for task in self.tasks: task.cancel()
        await asyncio.gather(*self.tasks,return_exceptions=True)
        await self.sub.aclose()
        await self.client.aclose()
