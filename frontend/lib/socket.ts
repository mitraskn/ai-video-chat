// The one WebSocket connection to the backend (/ws), shared by the whole app.
// It carries call messages: call requests, accept/reject/hang up, and the
// WebRTC setup messages (offer, answer, ICE candidates).

// Same server as the REST API: http://... becomes ws://... (https → wss)
const WS_URL = `${process.env.NEXT_PUBLIC_API_URL?.replace(/^http/, "ws")}/ws`;

export type CallType = "video" | "audio";
export type Peer = { id: number; name: string };

// Messages from the server. Which fields are set depends on "type".
export type ServerMessage = {
  type: string;
  call_id?: string;
  call_type?: CallType;
  to?: Peer; // call_ringing
  from?: Peer; // incoming_call
  message?: string; // call_failed, call_rejected, call_missed, error
  data?: unknown; // offer / answer / ice_candidate
  record_id?: number; // call_ended: id of the saved call (for the audio upload)
};

type Listener = (message: ServerMessage) => void;

let socket: WebSocket | null = null;
const listeners = new Set<Listener>();

function notify(message: ServerMessage) {
  listeners.forEach((listener) => listener(message));
}

// Open the connection (does nothing if already open or opening).
// The browser sends the login cookie automatically; if we're not logged in,
// the server refuses the connection.
export function connect() {
  if (socket && (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING)) {
    return;
  }
  const ws = new WebSocket(WS_URL);
  ws.onmessage = (event) => {
    try {
      notify(JSON.parse(event.data));
    } catch {
      console.warn("Ignored a message that is not JSON");
    }
  };
  ws.onclose = () => {
    if (socket === ws) {
      socket = null;
      // A made-up message type, so listeners can react (e.g. end a running call)
      notify({ type: "socket_closed" });
    }
  };
  socket = ws;
}

export function disconnect() {
  const ws = socket;
  socket = null; // set first, so onclose doesn't report it as unexpected
  ws?.close();
}

// Send a message. Returns false if we're not connected.
export function send(message: Record<string, unknown>): boolean {
  if (!socket || socket.readyState !== WebSocket.OPEN) return false;
  socket.send(JSON.stringify(message));
  return true;
}

// Listen to every message from the server. Returns a function that stops listening.
export function onMessage(listener: Listener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
