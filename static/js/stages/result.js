// ============================================================
// result.js - 3-3 결과 대기 / 라운드 점수, 3-4 라운드 종료 Ack
// ============================================================
import { state, nicknameOf } from "../core/state.js?v=8";
import { sendMessage } from "../core/socket.js?v=8";
import { stopStreaming } from "../media/streaming.js?v=8";
import { showScreen, setText, formatScore } from "./screens.js?v=8";
import { renderRoomUsers } from "./lobby.js?v=8";

const RESULT_DISPLAY_MS = 4000; // 결과 화면을 보여준 뒤 Ack를 보내는 시간
const ACK_RETRY_MS = 1000;      // 연결 끊김으로 Ack 전송에 실패했을 때 재시도 간격
const ACK_MAX_RETRY = 10;
const FAILURE_LABELS = {
  no_frame: "마감 직전 프레임 미수신",
  no_hand: "손 미검출",
  invalid_image: "프레임을 읽을 수 없음",
  invalid_mask: "손 영역을 추출할 수 없음",
  invalid_topic: "제시어 채점 마스크 없음",
  timeout: "채점 시간 초과",
  processing_error: "영상 처리 실패",
};

let ackTimer = null;

// 3-3 ① [서버 ➔ 클라이언트] 프레임 수신 완료 및 대기 안내 (FRAME_RECEIVED_WAIT)
export function handleFrameReceivedWait(payload) {
  if (Number.isInteger(payload?.currentRound) && payload.currentRound !== state.currentRound) return;
  stopStreaming(); // 서버가 수신을 마쳤으므로 남은 프레임 송신 중단
  state.roundPhase = "SCORING";
  setText("statusMessage", payload?.message || "영상 수신 완료. OpenCV 분석 진행 중입니다.");
}

// 3-3 ② [서버 ➔ 전체] 라운드 결과 및 점수 (ROUND_RESULT)
// payload: { currentRound, roundScores, roundDetails }
export function handleRoundResult(payload) {
  if (!payload || typeof payload.roundScores !== "object" || !payload.roundScores) {
    console.warn("유효하지 않은 ROUND_RESULT:", payload);
    return;
  }

  const round = Number.isInteger(payload.currentRound)
    ? payload.currentRound
    : state.currentRound;
  if (round !== state.currentRound) return;

  stopStreaming();
  state.roundPhase = "RESULT";
  state.roundScores = payload.roundScores;
  state.roundDetails = payload.roundDetails ?? {};
  addToTotals(round, payload.roundScores);
  renderRoomUsers(); // 플레이어 목록의 실시간 누적 점수 즉시 갱신

  showRoundResult(round);
}

// 결과 화면 표시 + 연출 시간이 지나면 ROUND_END_ACK 전송 (재접속 복구에서도 사용)
export function showRoundResult(round) {
  renderRoundResult(round);
  showScreen("result");
  setText("resultStatus", "라운드 분석 결과를 확인하고 있습니다...");
  scheduleRoundEndAck(round);
}

// 예약된 Ack 취소 (다음 라운드 시작, 세션 초기화 등)
export function cancelRoundEndAck() {
  clearTimeout(ackTimer);
  ackTimer = null;
}

// ---------- 내부 함수 ----------

// 3-4 [클라이언트 ➔ 서버] 라운드 결과 연출 완료 알림 (ROUND_END_ACK)
// 연결이 끊겨 전송에 실패하면 잠시 후 재시도
function scheduleRoundEndAck(round, delay = RESULT_DISPLAY_MS, retries = ACK_MAX_RETRY) {
  cancelRoundEndAck();
  ackTimer = setTimeout(() => {
    ackTimer = null;
    if (sendMessage("ROUND_END_ACK", { currentRound: round })) {
      setText("resultStatus", "다른 연구원의 확인 신호(ACK)를 기다리는 중...");
    } else if (retries > 0) {
      scheduleRoundEndAck(round, ACK_RETRY_MS, retries - 1);
    }
  }, delay);
}

// 라운드 점수를 누적 점수에 합산 (같은 라운드가 다시 와도 이중 합산하지 않음)
function addToTotals(round, scores) {
  if (round <= state.lastScoredRound) return;
  for (const [uuid, score] of Object.entries(scores)) {
    state.totalScores[uuid] = (state.totalScores[uuid] ?? 0) + (Number(score) || 0);
  }
  state.lastScoredRound = round;
}

// 결과 목록 렌더링 (#roundResultTitle, #roundResultList)
function renderRoundResult(round) {
  setText("roundResultTitle", `ROUND ${round} / ${state.gameOptions.totalRounds} 유사도 분석 결과`);

  const listEl = document.getElementById("roundResultList");
  if (!listEl) return;

  // 이번 라운드 점수(없으면 누적 점수) 높은 순
  const sortKey = (uuid) => state.roundScores[uuid] ?? state.totalScores[uuid] ?? 0;
  const scoreKeys = [...Object.keys(state.roundScores), ...Object.keys(state.totalScores)];
  const baseUuids = scoreKeys.length > 0 ? scoreKeys : state.users.map((u) => u.uuid);
  const uuids = [...new Set(baseUuids)].sort((a, b) => sortKey(b) - sortKey(a));

  const topScore = uuids.length ? sortKey(uuids[0]) : 0;

  listEl.replaceChildren();
  let hasComparison = false;
  uuids.forEach((uuid) => {
    const roundScore = state.roundScores[uuid];
    const details = state.roundDetails[uuid];
    const parts = [];
    if (details?.status && details.status !== "ok") {
      parts.push(FAILURE_LABELS[details.status] ?? "채점 불가");
    } else if (roundScore !== undefined) {
      parts.push(`이번 라운드 +${formatScore(roundScore)}점`);
    }
    parts.push(`누적 ${formatScore(state.totalScores[uuid] ?? 0)}점`);

    const me = uuid === state.myUuid ? " (나)" : "";
    const li = document.createElement("li");
    li.className = "score-item";
    if (uuid === state.myUuid) li.classList.add("is-me");
    if (topScore > 0 && sortKey(uuid) === topScore) li.classList.add("is-top"); // 동점은 모두 1위 강조
    const label = document.createElement("span");
    label.textContent = `${nicknameOf(uuid)}${me} — ${parts.join("  ·  ")}`;
    li.appendChild(label);

    const comparison = details?.comparisonImageBase64;
    if (typeof comparison === "string" && comparison.startsWith("data:image/png;base64,")) {
      const image = document.createElement("img");
      image.className = "score-comparison";
      image.src = comparison;
      image.alt = `${nicknameOf(uuid)}의 손 모양과 목표 마스크 비교`;
      li.appendChild(image);
      hasComparison = true;
    }
    listEl.appendChild(li);
  });
  const legend = document.getElementById("scoreComparisonLegend");
  if (legend) legend.hidden = !hasComparison;
}
