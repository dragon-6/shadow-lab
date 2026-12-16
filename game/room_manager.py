import re
import secrets
from typing import Dict, Optional

from fastapi import WebSocket

from .game_manager import GameManager
from network import ws_module


class RoomManager:
    ROOM_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
    ROOM_CODE_LENGTH = 6

    def __init__(self):
        self.rooms: Dict[str, GameManager] = {}
        self.player_rooms: Dict[str, str] = {}

    def _create_room_code(self) -> str:
        while True:
            code = "".join(
                secrets.choice(self.ROOM_CODE_ALPHABET)
                for _ in range(self.ROOM_CODE_LENGTH)
            )
            if code not in self.rooms:
                return code

    def _on_room_empty(self, room: GameManager):
        if room.players or self.rooms.get(room.room_id) is not room:
            return
        self.rooms.pop(room.room_id, None)
        self.player_rooms = {
            player_uuid: room_id
            for player_uuid, room_id in self.player_rooms.items()
            if room_id != room.room_id
        }

    def _on_player_removed(self, player_uuid: str):
        self.player_rooms.pop(player_uuid, None)

    async def create_room(self, websocket: WebSocket):
        if ws_module.get_uuid_by_ws(websocket):
            return

        room_code = self._create_room_code()
        room = GameManager(room_code, self._on_room_empty, self._on_player_removed)
        self.rooms[room_code] = room
        await room.register_new_player(websocket)

        player_uuid = ws_module.get_uuid_by_ws(websocket)
        if player_uuid:
            self.player_rooms[player_uuid] = room_code

    async def join_room(self, websocket: WebSocket, raw_room_code: object):
        if ws_module.get_uuid_by_ws(websocket):
            return

        room_code = raw_room_code.strip().upper() if isinstance(raw_room_code, str) else ""
        if not re.fullmatch(r"[A-Z0-9]{6}", room_code):
            await ws_module.send_error(websocket, GameManager.Error.INVALID_ROOM_CODE)
            return

        room = self.rooms.get(room_code)
        if not room:
            await ws_module.send_error(websocket, GameManager.Error.ROOM_NOT_FOUND)
            return

        await room.register_new_player(websocket)
        player_uuid = ws_module.get_uuid_by_ws(websocket)
        if player_uuid:
            self.player_rooms[player_uuid] = room_code

    def get_room_for_player(self, player_uuid: str) -> Optional[GameManager]:
        room_code = self.player_rooms.get(player_uuid) or ws_module.connection_rooms.get(player_uuid)
        room = self.rooms.get(room_code) if room_code else None
        if room and player_uuid in room.players:
            return room
        return None

    async def handle_reconnect(self, websocket: WebSocket, prev_uuid: Optional[str]):
        if not prev_uuid:
            await ws_module.send_error(websocket, GameManager.Error.PREV_UUID_IS_NONE)
            return
        if not isinstance(prev_uuid, str):
            await ws_module.send_error(websocket, GameManager.Error.EXPIRED_SESSION)
            return

        room = self.get_room_for_player(prev_uuid)
        if not room:
            await ws_module.send_error(websocket, GameManager.Error.EXPIRED_SESSION)
            return

        await room.handle_reconnect(websocket, prev_uuid)

    async def handle_disconnect_by_ws(self, websocket: WebSocket):
        player_uuid = ws_module.get_uuid_by_ws(websocket)
        if not player_uuid:
            return

        room = self.get_room_for_player(player_uuid)
        if room:
            await room.handle_disconnect_by_ws(websocket)
        else:
            ws_module.unregister(player_uuid)
            self.player_rooms.pop(player_uuid, None)


room_manager = RoomManager()
