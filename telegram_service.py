from telethon import TelegramClient, events
from telethon.tl.types import Channel, Chat, User
from telethon.sessions import StringSession
from config import PROXY_HOST, PROXY_PORT, PROXY_SECRET, TELEGRAM_API_ID, TELEGRAM_API_HASH
import asyncio

class TelegramService:
    def __init__(self):
        self.client = None
        self.session_string = None
        self.user = None
        
    def _get_proxy(self):
        if PROXY_HOST and PROXY_PORT and PROXY_SECRET:
            from telethon.network.connection.tcpmtproxy import ConnectionTcpMTProxy
            return {
                'connection': ConnectionTcpMTProxy,
                'proxy': (PROXY_HOST, int(PROXY_PORT), PROXY_SECRET)
            }
        return {}
    
    async def create_client(self, session_string=None):
        proxy_settings = self._get_proxy()
        
        if session_string:
            self.client = TelegramClient(StringSession(session_string), TELEGRAM_API_ID, TELEGRAM_API_HASH, **proxy_settings)
        else:
            self.client = TelegramClient(StringSession(), TELEGRAM_API_ID, TELEGRAM_API_HASH, **proxy_settings)
        
        await self.client.connect()
        return self.client
    
    async def send_code(self, phone: str) -> bool:
        try:
            await self.client.send_code_request(phone)
            return True
        except Exception as e:
            print(f"Error sending code: {e}")
            return False
    
    async def login_with_code(self, phone: str, code: str) -> dict:
        try:
            auth = await self.client.sign_in(phone, code)
            self.user = auth
            self.session_string = await self.client.session.save()
            return {"success": True, "session": self.session_string}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    async def get_dialogs(self) -> list:
        dialogs = []
        async for dialog in self.client.iter_dialogs():
            if isinstance(dialog.entity, (Channel, Chat)) and not dialog.is_user:
                dialogs.append({
                    "id": dialog.id,
                    "title": dialog.title,
                    "username": getattr(dialog.entity, "username", None),
                    "participants_count": getattr(dialog.entity, "participants_count", 0)
                })
        return dialogs
    
    async def get_channel_posts(self, channel_id: str, limit: int = 100, hours: int = 24) -> list:
        posts = []
        from datetime import datetime, timedelta
        
        cutoff_date = datetime.utcnow() - timedelta(hours=hours)
        
        entity = await self.client.get_entity(channel_id)
        participants_count = getattr(entity, "participants_count", 1)
        
        async for message in self.client.iter_messages(entity, limit=limit):
            if message.date < cutoff_date:
                break
            
            if message.text and not message.media:
                views = message.views or 0
                hype_score = views / participants_count if participants_count > 0 else 0
                
                posts.append({
                    "id": message.id,
                    "text": message.text[:500],
                    "date": message.date.isoformat(),
                    "views": views,
                    "hype_score": round(hype_score, 4),
                    "channel": entity.title,
                    "channel_id": str(entity.id)
                })
        
        return posts
    
    def get_session_string(self) -> str:
        return self.session_string
    
    async def disconnect(self):
        if self.client:
            await self.client.disconnect()

telegram_service = TelegramService()
