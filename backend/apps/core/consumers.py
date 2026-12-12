"""Authenticated WebSocket for lightweight application change notifications."""
from channels.generic.websocket import AsyncJsonWebsocketConsumer


class DataChangesConsumer(AsyncJsonWebsocketConsumer):
    group_name = "hospital-data-changes"

    async def connect(self):
        user = self.scope.get("user")
        if not user or not user.is_authenticated:
            await self.close(code=4401)
            return

        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        if self.scope.get("user") and self.scope["user"].is_authenticated:
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def data_changed(self, event):
        # No patient data is sent over the socket. Clients fetch the authorized view
        # they already have open after receiving this invalidation event.
        await self.send_json({"type": "data.changed", "domain": event.get("domain", "system")})
