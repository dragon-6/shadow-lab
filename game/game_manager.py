import asyncio
from concurrent.futures import ThreadPoolExecutor
import math
import random
import time
import uuid
from typing import Any, Callable, Dict, List, Optional
from enum import Enum

from game import Player 
from .scheduler import scheduler
from cv_module import CVModule
from network import ws_module

score_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="hand-score")


class GameManager:
    class GameState(Enum):
        IN_LOBBY = "IN_LOBBY"
        IN_GAME = "IN_GAME"

    class RoundPhase(Enum):
        WAITING = "WAITING"
        TOPIC_SHOW = "TOPIC_SHOW"
        STREAMING = "STREAMING"
        SCORING = "SCORING"
        RESULT = "RESULT"
        TRANSITIONING = "TRANSITIONING"

    class Error(Enum):
        ROOM_FULL = "방 정원이 가득 찼습니다."
        GAME_IN_PROGRESS = "이미 게임이 진행 중입니다."
        ROOM_NOT_FOUND = "존재하지 않는 방 코드입니다."
        INVALID_ROOM_CODE = "방 코드는 영문 대문자와 숫자 6자리여야 합니다."
        PREV_UUID_IS_NONE = "이전 세션 정보가 없습니다."
        EXPIRED_SESSION = "만료되었거나 존재하지 않는 세션입니다."
        NOT_READY = "모든 플레이어가 준비되지 않았거나 인원이 부족합니다."
        NOT_PERMISSION = "권한이 부족합니다. 방장이 맞는지 확인해주세요."
        DENIED = "비정상적인 접근입니다. 새로고침을 권장합니다."

    MIN_PLAYERS = 1
    MAX_PLAYERS = 4

    MIN_ROUND = 1
    MAX_ROUND = 10

    MIN_PLAY_TIME = 1
    MAX_PLAY_TIME = 300

    LOBBY_TIMEOUT_SECONDS = 10
    FINAL_FRAME_WINDOW_SECONDS = 0.5
    SCORE_TIMEOUT_SECONDS = 5
    MAX_FRAME_LENGTH = 512 * 1024

    def __init__(
        self,
        room_id: str,
        on_empty: Optional[Callable[["GameManager"], None]] = None,
        on_player_removed: Optional[Callable[[str], None]] = None,
    ):
        self.room_id = room_id
        self.on_empty = on_empty
        self.on_player_removed = on_player_removed
        self.players: Dict[str, Player] = {}
        self.round_scores: Dict[str, float] = {}
        self.round_details: Dict[str, dict] = {}
        self.accumulated_scores: Dict[str, float] = {}

        self.Topic = Enum("Topic", CVModule.get_topics())
        self.topic = next(iter(self.Topic))
        self.topic_queue: List = []

        self.game_state = self.GameState.IN_LOBBY
        self.round_phase = self.RoundPhase.WAITING
        self.current_round = 0
        self.streaming_deadline = 0.0
        self.topic_frame_image = None

        ## GAME SETTING
        self.total_rounds = 5
        self.play_time_seconds = 20

        ## FRAME SEIITNG
        self.target_fps = 10
        self.width = 320
        self.height = 240

    def _task_key(self, key: str) -> str:
        return f"room:{self.room_id}:{key}"

    def _notify_if_empty(self):
        if not self.players and self.on_empty:
            self.on_empty(self)

    def get_users_list(self) -> List[dict]:
        return [p.to_dict() for p in self.players.values()]

    def update_host(self): # 접속상태에 따른 Host 최신화 (가장 빠른 접속)
        connected = [p for p in self.players.values() if p.is_connected]
        if connected and not any(p.is_host for p in connected):
            connected[0].is_host = True

    def _remove_player(self, uuid_str: str):
        scheduler.cancel(self._task_key(f"disconnect:{uuid_str}"))
        self.players.pop(uuid_str, None)
        self.accumulated_scores.pop(uuid_str, None)
        if self.on_player_removed:
            self.on_player_removed(uuid_str)
        self._notify_if_empty()

    def _pick_next_topic(self):
        if not self.topic_queue: # 큐 리셋
            pool = list(self.Topic)
            random.shuffle(pool)
            # 주제가 2개 이상일 때 이전 라운드 주제와 연속으로 겹치는 경우 순서 교체
            if len(pool) > 1 and pool[0] == self.topic:
                pool[0], pool[-1] = pool[-1], pool[0]
            self.topic_queue = pool

        return self.topic_queue.pop(0)

    def _reset_room(self):
        scheduler.cancel_prefix(self._task_key(""))
        self.players.clear()
        self.accumulated_scores.clear()
        self.round_scores.clear()
        self.round_details.clear()
        self.topic_frame_image = None
        self.game_state = self.GameState.IN_LOBBY
        self.round_phase = self.RoundPhase.WAITING
        self.current_round = 0
        self._notify_if_empty()

    # --- 세션 입장 / 재접속 / 퇴장 ---
    async def register_new_player(self, websocket: Any):
        if ws_module.get_uuid_by_ws(websocket):
            return 

        if len(self.players) >= self.MAX_PLAYERS:
            await ws_module.send_error(websocket, self.Error.ROOM_FULL)
            return
        if self.game_state == self.GameState.IN_GAME:
            await ws_module.send_error(websocket, self.Error.GAME_IN_PROGRESS)
            return

        scheduler.cancel(self._task_key("empty_room"))

        new_uuid = f"u-{uuid.uuid4().hex}"
        is_host = len(self.players) == 0
        player = Player(new_uuid, is_host)

        self.players[new_uuid] = player
        self.accumulated_scores[new_uuid] = 0.0
        ws_module.register(new_uuid, websocket, self.room_id)

        await ws_module.send(new_uuid, "CONNECTED", {
            "myUuid": new_uuid,
            "isHost": is_host,
            "roomCode": self.room_id,
        })
        await ws_module.send(new_uuid, "GAME_OPTIONS_UPDATED", {
            "totalRounds": self.total_rounds,
            "playTimeSeconds": self.play_time_seconds
        })

    async def handle_reconnect(self, websocket: Any, prev_uuid: Optional[str]):
        if not prev_uuid:
            await ws_module.send_error(websocket, self.Error.PREV_UUID_IS_NONE)
            return
        if prev_uuid not in self.players:
            await ws_module.send_error(websocket, self.Error.EXPIRED_SESSION)
            return

        scheduler.cancel(self._task_key(f"disconnect:{prev_uuid}"))
        scheduler.cancel(self._task_key("empty_room"))

        player = self.players[prev_uuid]
        player.is_connected = True
        ws_module.register(player.uuid, websocket, self.room_id)

        remaining = 0
        if self.round_phase == self.RoundPhase.STREAMING:
            remaining = max(0, math.ceil(self.streaming_deadline - time.monotonic()))

        await ws_module.send(player.uuid, "RECONNECT_SUCCESS", {
            "myUuid": player.uuid,
            "isHost": player.is_host,
            "roomCode": self.room_id,
            "gameState": self.game_state.name,
            "currentRound": self.current_round,
            "totalRounds": self.total_rounds,
            "playTimeSeconds": self.play_time_seconds,
            "topic": self.topic.name,
            "roundPhase": self.round_phase.name,
            "remainingSeconds": remaining,
            "targetFps": self.target_fps,
            "width": self.width,
            "height": self.height,
            "topicFrameImageBase64": self.topic_frame_image,
            "users": self.get_users_list(),
            "roundScores": self.round_scores,
            "roundDetails": self.round_details,
            "accumulatedScores": self.accumulated_scores
        })

        await ws_module.broadcast("ROOM_USERS_UPDATE", {
            "users": self.get_users_list()
        }, exclude_uuid=player.uuid, room_id=self.room_id)

    async def handle_disconnect_by_ws(self, websocket: Any):
        disconnected_uuid = ws_module.get_uuid_by_ws(websocket)
        if not disconnected_uuid:
            return

        ws_module.unregister(disconnected_uuid)
        player = self.players.get(disconnected_uuid)
        if not player:
            return

        player.is_connected = False

        if self.game_state == self.GameState.IN_LOBBY:
            scheduler.schedule_once(
                self._task_key(f"disconnect:{player.uuid}"),
                self.LOBBY_TIMEOUT_SECONDS,
                self._on_lobby_disconnect_timeout,
                player.uuid
            )

        await ws_module.broadcast("ROOM_USERS_UPDATE", {
            "users": self.get_users_list()
        }, room_id=self.room_id)
        await self._check_all_round_acked()

        if not any(p.is_connected for p in self.players.values()):
            scheduler.schedule_once(
                self._task_key("empty_room"),
                self.LOBBY_TIMEOUT_SECONDS,
                self._on_empty_room_timeout
            )

    # --- 플레이어 액션 및 게임 설정 ---
    async def set_nickname(self, player: Player, nickname: str):
        player.nickname = nickname[:12] if nickname else "Player"
        await ws_module.broadcast("ROOM_USERS_UPDATE", {
            "users": self.get_users_list()
        }, room_id=self.room_id)
        await ws_module.send(player.uuid, "CHECK_WEBCAM_REQ", {})

    async def send_chat(self, player: Player, text: str):
        text = text.strip()[:200]
        if not text or not player.nickname:
            return
        await ws_module.broadcast("CHAT_MESSAGE", {
            "uuid": player.uuid,
            "nickname": player.nickname,
            "text": text,
        }, room_id=self.room_id)

    async def set_webcam_ready(self, player: Player, webcam_ready: bool):
        player.webcam_ready = webcam_ready
        await ws_module.broadcast("ROOM_USERS_UPDATE", {
            "users": self.get_users_list()
        }, room_id=self.room_id)

    async def update_game_options(self, player: Player, total_rounds: Optional[int], play_time_seconds: Optional[int]):
        if not player.is_host:
            await ws_module.send_error(player.uuid, self.Error.NOT_PERMISSION)
            return
        if self.game_state != self.GameState.IN_LOBBY:
            await ws_module.send_error(player.uuid, self.Error.DENIED)
            return
        if total_rounds is None and play_time_seconds is None:
            await ws_module.send_error(player.uuid, self.Error.DENIED, "변경할 옵션이 없습니다.")
            return

        if total_rounds is not None:
            if not isinstance(total_rounds, int) or isinstance(total_rounds, bool) or not (self.MIN_ROUND <= total_rounds <= self.MAX_ROUND):
                await ws_module.send_error(player.uuid, self.Error.DENIED, f"라운드는 {self.MIN_ROUND}부터 {self.MAX_ROUND}까지 지정 가능합니다.")
                return

        if play_time_seconds is not None:
            if not isinstance(play_time_seconds, int) or isinstance(play_time_seconds, bool) or not (self.MIN_PLAY_TIME <= play_time_seconds <= self.MAX_PLAY_TIME):
                await ws_module.send_error(player.uuid, self.Error.DENIED, f"시간은 {self.MIN_PLAY_TIME}초부터 {self.MAX_PLAY_TIME}초까지 지정 가능합니다.")
                return

        if total_rounds is not None:
            self.total_rounds = total_rounds
        if play_time_seconds is not None:
            self.play_time_seconds = play_time_seconds

        await ws_module.broadcast("GAME_OPTIONS_UPDATED", {
            "totalRounds": self.total_rounds,
            "playTimeSeconds": self.play_time_seconds
        }, room_id=self.room_id)

    async def start_game(self, player: Player):
        if not player.is_host or self.game_state == self.GameState.IN_GAME:
            return

        connected = [p for p in self.players.values() if p.is_connected]
        # if len(connected) < self.MIN_PLAYERS or not all(p.nickname and p.webcam_ready for p in connected):
        if len(connected) < self.MIN_PLAYERS:
            await ws_module.send_error(player.uuid,self.Error.NOT_READY)
            return

        scheduler.cancel_prefix(self._task_key("disconnect:"))
        self.game_state = self.GameState.IN_GAME
        self.current_round = 0
        self.round_scores = {}
        self.topic_queue.clear()
        for uid in self.accumulated_scores:
            self.accumulated_scores[uid] = 0.0

        scheduler.run_task(self._task_key("round_loop"), self.run_next_round())

    async def process_player_frame(self, player: Player, current_round: int, image_base64: str):
        received_at = time.monotonic()
        if (
            self.round_phase != self.RoundPhase.STREAMING
            or current_round != self.current_round
            or received_at >= self.streaming_deadline
            or not image_base64
            or len(image_base64) > self.MAX_FRAME_LENGTH
        ):
            return

        player.last_frame = image_base64
        player.last_frame_received_at = received_at

        if player.is_processing:
            return

        player.is_processing = True
        try:
            masked_image = await asyncio.to_thread(CVModule.process_mask, image_base64)
            if self.round_phase == self.RoundPhase.STREAMING and current_round == self.current_round:
                await ws_module.broadcast("BROADCAST_MASKED_STREAM", {
                    "currentRound": current_round,
                    "targetUuid": player.uuid,
                    "maskedImageBase64": masked_image
                }, room_id=self.room_id)
        finally:
            player.is_processing = False

    async def ack_round_end(self, player: Player, current_round: int):
        if self.round_phase != self.RoundPhase.RESULT or current_round != self.current_round:
            return
        player.round_ack = True
        await self._check_all_round_acked()

    # --- 라운드 루프 및 채점 ---
    async def _check_all_round_acked(self):
        if self.round_phase != self.RoundPhase.RESULT:
            return

        connected = [p for p in self.players.values() if p.is_connected]
        if connected and all(p.round_ack for p in connected):
            self.round_phase = self.RoundPhase.TRANSITIONING
            if self.current_round >= self.total_rounds:
                scheduler.run_task(self._task_key("round_loop"), self.finish_game())
            else:
                scheduler.run_task(self._task_key("round_loop"), self.run_next_round())

    async def _evaluate_frame(self, frame: str, topic_id: int) -> dict:
        if not frame:
            return {"status": "no_frame", "score": None}
        try:
            job = asyncio.get_running_loop().run_in_executor(
                score_executor, CVModule.evaluate_frame, frame, topic_id
            )
            return await asyncio.wait_for(job, self.SCORE_TIMEOUT_SECONDS)
        except TimeoutError:
            return {"status": "timeout", "score": None}
        except Exception as e:
            print(f"[CV Score Error] {e}")
            return {"status": "processing_error", "score": None}

    async def run_next_round(self):
        self.current_round += 1
        self.round_phase = self.RoundPhase.TOPIC_SHOW
        self.topic = self._pick_next_topic()
        self.topic_frame_image = None
        self.round_scores = {}
        self.round_details = {}

        for p in self.players.values():
            p.round_ack = False
            p.last_frame = ""
            p.last_frame_received_at = 0.0

        await ws_module.broadcast("ROUND_START", {
            "currentRound": self.current_round,
            "totalRounds": self.total_rounds,
            "topic": self.topic.name
        }, room_id=self.room_id)
        self.topic_frame_image = await asyncio.to_thread(
            CVModule.get_topic_frame_image,
            self.topic.value,
            self.width,
            self.height
        )
        await asyncio.sleep(3)

        self.round_phase = self.RoundPhase.STREAMING
        self.streaming_deadline = time.monotonic() + self.play_time_seconds
        await ws_module.broadcast("START_STREAMING", {
            "currentRound": self.current_round,
            "playTimeSeconds": self.play_time_seconds,
            "targetFps": self.target_fps,
            "width": self.width,
            "height": self.height,
            "topicFrameImageBase64": self.topic_frame_image
        }, room_id=self.room_id)
        await asyncio.sleep(max(0.0, self.streaming_deadline - time.monotonic()))

        self.round_phase = self.RoundPhase.SCORING
        window_start = self.streaming_deadline - self.FINAL_FRAME_WINDOW_SECONDS
        frames = {
            uid: player.last_frame if player.last_frame_received_at >= window_start else ""
            for uid, player in self.players.items()
        }
        await ws_module.broadcast("FRAME_RECEIVED_WAIT", {
            "currentRound": self.current_round,
            "message": "영상 분석 진행 중입니다."
        }, room_id=self.room_id)

        results = await asyncio.gather(*(
            self._evaluate_frame(frame, self.topic.value) for frame in frames.values()
        ))
        self.round_details = dict(zip(frames, results))
        for uid, result in self.round_details.items():
            score = result["score"]
            self.round_scores[uid] = score if score is not None else 0.0
            if score is not None:
                self.accumulated_scores[uid] = round(self.accumulated_scores.get(uid, 0.0) + score, 1)

        self.round_phase = self.RoundPhase.RESULT
        await ws_module.broadcast("ROUND_RESULT", {
            "currentRound": self.current_round,
            "roundScores": self.round_scores,
            "roundDetails": self.round_details
        }, room_id=self.room_id)

    async def finish_game(self):
        sorted_scores = sorted(self.accumulated_scores.items(), key=lambda x: x[1], reverse=True)
        rankings = [
            {
                "rank": rank,
                "uuid": uid,
                "nickname": self.players[uid].nickname if uid in self.players else "알 수 없음",
                "score": score
            }
            for rank, (uid, score) in enumerate(sorted_scores, 1)
        ]
        await ws_module.broadcast("GAME_OVER", {
            "finalScores": self.accumulated_scores,
            "rankings": rankings
        }, room_id=self.room_id)

        offline_uids = [uid for uid, p in self.players.items() if not p.is_connected]
        for uid in offline_uids:
            self._remove_player(uid)
        self.update_host()

        self.game_state = self.GameState.IN_LOBBY
        self.round_phase = self.RoundPhase.WAITING
        self.current_round = 0
        self.round_scores.clear()
        self.round_details.clear()
        self.topic_frame_image = None

        for uid in self.accumulated_scores:
            self.accumulated_scores[uid] = 0.0
        for p in self.players.values():
            p.round_ack = False
            p.last_frame = ""
            p.last_frame_received_at = 0.0

        if self.players:
            await ws_module.broadcast("ROOM_USERS_UPDATE", {
                "users": self.get_users_list()
            }, room_id=self.room_id)

    # --- 스케줄러 콜백 ---
    async def _on_lobby_disconnect_timeout(self, uuid_str: str):
        player = self.players.get(uuid_str)
        if player and not player.is_connected and self.game_state == self.GameState.IN_LOBBY:
            self._remove_player(uuid_str)
            self.update_host()
            await ws_module.broadcast("ROOM_USERS_UPDATE", {
                "users": self.get_users_list()
            }, room_id=self.room_id)

    async def _on_empty_room_timeout(self):
        if not any(p.is_connected for p in self.players.values()):
            self._reset_room()
