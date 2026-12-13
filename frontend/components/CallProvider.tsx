// Holds everything about calls for the WHOLE app: the WebSocket listener, the
// current call, the camera/mic streams and the peer connection.
// It wraps every page (see app/layout.tsx), so:
//   - the incoming call popup can appear on any page, and
//   - the call keeps running when we navigate from /friends to /call.
"use client";

import { usePathname, useRouter } from "next/navigation";
import { createContext, ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import IncomingCallPopup from "@/components/IncomingCallPopup";
import { uploadCallAudio } from "@/lib/api";
import { CallRecorder } from "@/lib/recorder";
import { CallType, connect, onMessage, Peer, send, ServerMessage } from "@/lib/socket";
import { CallConnection, getLocalMedia, setCameraEnabled, setMicEnabled, stopMedia } from "@/lib/webrtc";

// The current call. "phase" says which situation we are in.
// isCaller: only the caller records the call (for the AI summary) and uploads it.
export type CallState =
  | { phase: "idle" }
  | { phase: "outgoing"; peer: Peer; callType: CallType; callId?: string } // ringing at the friend
  | { phase: "incoming"; peer: Peer; callType: CallType; callId: string } // ringing here
  | { phase: "active"; peer: Peer; callType: CallType; callId: string; isCaller: boolean } // talking
  | { phase: "ended"; message: string }; // finished; message says why

// What happened to the recording of the last call (shown after the call)
export type UploadStatus = "idle" | "uploading" | "uploaded" | "failed";

type CallContextValue = {
  call: CallState;
  uploadStatus: UploadStatus;
  localStream: MediaStream | null;
  remoteStream: MediaStream | null;
  muted: boolean; // MY mic is off
  cameraOff: boolean; // MY camera is off
  remoteMuted: boolean; // the friend's mic is off (they told us via media_state)
  remoteCameraOff: boolean; // the friend's camera is off
  connectedAt: number | null; // when the call was answered (Date.now()), for the timer
  startCall: (peer: Peer, callType: CallType) => void;
  acceptCall: () => void;
  rejectCall: () => void;
  hangUp: () => void;
  toggleMute: () => void;
  toggleCamera: () => void;
  dismiss: () => void; // clear the "ended" message
};

const CallContext = createContext<CallContextValue | null>(null);

// Use this in any component inside the provider: const { call, startCall } = useCall();
export function useCall(): CallContextValue {
  const value = useContext(CallContext);
  if (!value) throw new Error("useCall must be used inside <CallProvider>");
  return value;
}

// Pages for logged-out visitors: no WebSocket there (the server would refuse it)
const PUBLIC_PAGES = ["/", "/login", "/signup"];

export default function CallProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();

  const [call, setCallState] = useState<CallState>({ phase: "idle" });
  const [localStream, setLocalStream] = useState<MediaStream | null>(null);
  const [remoteStream, setRemoteStream] = useState<MediaStream | null>(null);
  const [muted, setMuted] = useState(false);
  const [cameraOff, setCameraOff] = useState(false);
  const [remoteMuted, setRemoteMuted] = useState(false);
  const [remoteCameraOff, setRemoteCameraOff] = useState(false);
  const [connectedAt, setConnectedAt] = useState<number | null>(null);
  const [uploadStatus, setUploadStatus] = useState<UploadStatus>("idle");

  // Refs hold the latest values for the WebSocket listener, which is created once
  // (a normal state variable inside it would always show its first value).
  const callRef = useRef<CallState>({ phase: "idle" });
  const localStreamRef = useRef<MediaStream | null>(null);
  const connectionRef = useRef<CallConnection | null>(null);
  const recorderRef = useRef<CallRecorder | null>(null);
  // My mic/camera state, readable at any moment (for media_state messages)
  const mutedRef = useRef(false);
  const cameraOffRef = useRef(false);
  // A finished recording waiting for the call's database id (record_id) from the server
  const pendingUploadRef = useRef<{ callId: string; audio: Promise<Blob> } | null>(null);

  // Update the state AND the ref together
  const setCall = useCallback((next: CallState) => {
    callRef.current = next;
    setCallState(next);
  }, []);

  // Stop the camera and microphone and close the peer connection.
  // Called on EVERY way a call can end.
  const cleanup = useCallback(() => {
    connectionRef.current?.close();
    connectionRef.current = null;
    stopMedia(localStreamRef.current);
    localStreamRef.current = null;
    setLocalStream(null);
    setRemoteStream(null);
    mutedRef.current = false;
    cameraOffRef.current = false;
    setMuted(false);
    setCameraOff(false);
    setRemoteMuted(false);
    setRemoteCameraOff(false);
    setConnectedAt(null);
  }, []);

  // Tell the friend whether my camera/mic are on. track.enabled = false still
  // sends black video, so without this their browser couldn't know to show my
  // avatar. Only works once the call is answered (the server checks that).
  const sendMediaState = useCallback((callId: string) => {
    send({
      type: "media_state",
      call_id: callId,
      data: { camera_off: cameraOffRef.current, muted: mutedRef.current },
    });
  }, []);

  const endCall = useCallback(
    (message: string) => {
      // Stop recording FIRST (before the mic is turned off). The upload starts
      // when the server's call_ended message tells us the call's record_id.
      const current = callRef.current;
      if (recorderRef.current && current.phase === "active") {
        pendingUploadRef.current = { callId: current.callId, audio: recorderRef.current.stop() };
        setUploadStatus("uploading");
      }
      recorderRef.current = null;
      cleanup();
      setCall({ phase: "ended", message });
    },
    [cleanup, setCall],
  );

  // Create the peer connection; its ICE candidates are sent through the socket
  const createConnection = useCallback((stream: MediaStream, callId: string) => {
    const connection = new CallConnection(
      stream,
      (candidate) => send({ type: "ice_candidate", call_id: callId, data: candidate }),
      (remote) => setRemoteStream(remote),
    );
    connectionRef.current = connection;
    return connection;
  }, []);

  // Connect the WebSocket when we're on a page for logged-in users.
  // (Runs on every page change, so it also connects right after logging in.)
  useEffect(() => {
    if (!PUBLIC_PAGES.includes(pathname)) connect();
  }, [pathname]);

  // The caller starts recording once the call is active and the friend's audio
  // has arrived. (Both users are told about the recording on screen.)
  useEffect(() => {
    if (
      call.phase === "active" &&
      call.isCaller &&
      !recorderRef.current &&
      localStream &&
      remoteStream &&
      remoteStream.getAudioTracks().length > 0
    ) {
      try {
        recorderRef.current = new CallRecorder(localStream, remoteStream);
      } catch (err) {
        console.error("Could not start recording", err); // the call itself goes on
      }
    }
  }, [call, localStream, remoteStream]);

  // Upload the recording of a finished call, using the record_id from call_ended
  const uploadPending = useCallback((msg: ServerMessage) => {
    const pending = pendingUploadRef.current;
    if (!pending || pending.callId !== msg.call_id || !msg.record_id) return;
    pendingUploadRef.current = null;
    const recordId = msg.record_id;
    pending.audio
      .then((audio) => uploadCallAudio(recordId, audio))
      .then(() => setUploadStatus("uploaded"))
      .catch((err) => {
        console.error("Recording upload failed", err);
        setUploadStatus("failed");
      });
  }, []);

  // Handle every message from the server
  useEffect(() => {
    async function handle(msg: ServerMessage) {
      const current = callRef.current;
      // Most messages only matter for the call we are in
      const isMyCall = "callId" in current && current.callId === msg.call_id;

      switch (msg.type) {
        case "call_ringing": // the server accepted our call request
          if (current.phase === "outgoing") setCall({ ...current, callId: msg.call_id });
          break;

        case "incoming_call":
          if (current.phase === "idle" || current.phase === "ended") {
            setCall({ phase: "incoming", peer: msg.from!, callType: msg.call_type!, callId: msg.call_id! });
          }
          break;

        case "call_failed": // "<name> is offline", "You can only call friends", ...
          if (current.phase === "outgoing") endCall(msg.message ?? "The call failed");
          break;

        case "call_accepted": // the friend accepted: start WebRTC by sending the offer
          if (current.phase === "outgoing" && isMyCall && localStreamRef.current) {
            setCall({ phase: "active", peer: current.peer, callType: current.callType, callId: current.callId!, isCaller: true });
            setConnectedAt(Date.now());
            sendMediaState(current.callId!); // e.g. I muted while it was ringing
            const connection = createConnection(localStreamRef.current, current.callId!);
            const offer = await connection.makeOffer();
            send({ type: "offer", call_id: current.callId, data: offer });
          }
          break;

        case "offer": // callee: answer the caller's offer
          if (current.phase === "active" && isMyCall && connectionRef.current) {
            const answer = await connectionRef.current.answerOffer(msg.data as RTCSessionDescriptionInit);
            send({ type: "answer", call_id: current.callId, data: answer });
          }
          break;

        case "answer": // caller: the connection setup is complete
          if (isMyCall) await connectionRef.current?.applyAnswer(msg.data as RTCSessionDescriptionInit);
          break;

        case "ice_candidate":
          if (isMyCall) await connectionRef.current?.addCandidate(msg.data as RTCIceCandidateInit);
          break;

        case "media_state": // the friend turned their camera or mic on/off
          if (isMyCall && current.phase === "active") {
            const state = msg.data as { camera_off?: unknown; muted?: unknown } | undefined;
            setRemoteCameraOff(state?.camera_off === true);
            setRemoteMuted(state?.muted === true);
          }
          break;

        case "call_rejected": // "<name> declined the call"
          if (isMyCall) endCall(msg.message ?? "The call was declined");
          break;

        case "call_missed": // nobody answered in time (CALL_TIMEOUT_SECONDS in the backend)
          if (isMyCall) endCall(msg.message ?? "No answer");
          break;

        case "call_ended": // the other person hung up, or the call timed out / was cancelled
          if (isMyCall) {
            if (current.phase === "incoming") {
              setCall({ phase: "idle" }); // just close the popup
            } else {
              endCall("Call ended");
            }
          }
          uploadPending(msg); // runs both when they hung up and when I did
          break;

        case "socket_closed": // lost the connection to the server
          if (pendingUploadRef.current) {
            pendingUploadRef.current = null; // the record_id will never arrive
            setUploadStatus("failed");
          }
          if (current.phase === "incoming") setCall({ phase: "idle" });
          else if (current.phase === "outgoing" || current.phase === "active") endCall("Connection lost");
          break;

        case "error":
          console.warn("Call error from server:", msg.message);
          break;
      }
    }

    return onMessage((msg) => {
      handle(msg).catch((err) => {
        console.error("Call setup failed", err);
        endCall("The call could not be connected");
      });
    });
  }, [createConnection, endCall, sendMediaState, setCall, uploadPending]);

  // ---------- Actions for the pages ----------

  const startCall = useCallback(
    async (peer: Peer, callType: CallType) => {
      const phase = callRef.current.phase;
      if (phase !== "idle" && phase !== "ended") return; // already in a call
      const attempt: CallState = { phase: "outgoing", peer, callType };
      setCall(attempt);
      setUploadStatus("idle");
      router.push("/call");

      let stream: MediaStream;
      try {
        stream = await getLocalMedia(callType);
      } catch {
        endCall("Could not access your camera or microphone");
        return;
      }
      // (The cast tells TypeScript that callRef.current may have changed during the await.)
      if ((callRef.current as CallState) !== attempt) {
        stopMedia(stream); // hung up while we were waiting for the camera
        return;
      }
      localStreamRef.current = stream;
      setLocalStream(stream);
      if (!send({ type: "call_request", to: peer.id, call_type: callType })) {
        endCall("Not connected to the server. Please reload the page.");
      }
    },
    [endCall, router, setCall],
  );

  const acceptCall = useCallback(async () => {
    const current = callRef.current;
    if (current.phase !== "incoming") return;
    let stream: MediaStream;
    try {
      stream = await getLocalMedia(current.callType);
    } catch {
      send({ type: "call_reject", call_id: current.callId });
      endCall("Could not access your camera or microphone");
      return;
    }
    if (callRef.current !== current) {
      stopMedia(stream); // the caller gave up while we were waiting for the camera
      return;
    }
    localStreamRef.current = stream;
    setLocalStream(stream);
    // Create the connection BEFORE accepting, so it's ready when the offer arrives
    createConnection(stream, current.callId);
    setCall({ phase: "active", peer: current.peer, callType: current.callType, callId: current.callId, isCaller: false });
    setUploadStatus("idle");
    setConnectedAt(Date.now());
    send({ type: "call_accept", call_id: current.callId });
    sendMediaState(current.callId); // after call_accept: the server needs the call answered first
    router.push("/call");
  }, [createConnection, endCall, router, sendMediaState, setCall]);

  const rejectCall = useCallback(() => {
    const current = callRef.current;
    if (current.phase !== "incoming") return;
    send({ type: "call_reject", call_id: current.callId });
    setCall({ phase: "idle" });
  }, [setCall]);

  const hangUp = useCallback(() => {
    const current = callRef.current;
    if ((current.phase === "outgoing" || current.phase === "active") && current.callId) {
      send({ type: "hang_up", call_id: current.callId });
    }
    endCall("Call ended");
  }, [endCall]);

  // Tell the friend about a change, if we're in an answered call
  const shareMediaState = useCallback(() => {
    const current = callRef.current;
    if (current.phase === "active") sendMediaState(current.callId);
  }, [sendMediaState]);

  // Mute: the mic track is disabled, so it really sends silence to the friend
  const toggleMute = useCallback(() => {
    const nowMuted = !mutedRef.current;
    mutedRef.current = nowMuted;
    setMicEnabled(localStreamRef.current, !nowMuted);
    setMuted(nowMuted);
    shareMediaState();
  }, [shareMediaState]);

  // Camera off: the video track is disabled, so it really sends only black frames
  const toggleCamera = useCallback(() => {
    const nowOff = !cameraOffRef.current;
    cameraOffRef.current = nowOff;
    setCameraEnabled(localStreamRef.current, !nowOff);
    setCameraOff(nowOff);
    shareMediaState();
  }, [shareMediaState]);

  const dismiss = useCallback(() => {
    if (callRef.current.phase === "ended") setCall({ phase: "idle" });
  }, [setCall]);

  const value: CallContextValue = {
    call,
    uploadStatus,
    localStream,
    remoteStream,
    muted,
    cameraOff,
    remoteMuted,
    remoteCameraOff,
    connectedAt,
    startCall,
    acceptCall,
    rejectCall,
    hangUp,
    toggleMute,
    toggleCamera,
    dismiss,
  };

  return (
    <CallContext.Provider value={value}>
      {children}
      {call.phase === "incoming" && (
        <IncomingCallPopup name={call.peer.name} callType={call.callType} onAccept={acceptCall} onReject={rejectCall} />
      )}
    </CallContext.Provider>
  );
}
