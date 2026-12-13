// WebRTC helpers: camera/microphone and the peer-to-peer connection.
// Video and audio go DIRECTLY between the two browsers; the server only passes
// the setup messages (offer, answer, ICE candidates) along.
import type { CallType } from "@/lib/socket";

// A STUN server tells each browser its public address, so the two can find each other
const ICE_SERVERS: RTCIceServer[] = [{ urls: "stun:stun.l.google.com:19302" }];

// Ask for the microphone, plus the camera for video calls.
// Throws if the user blocks access or has no device.
export function getLocalMedia(callType: CallType): Promise<MediaStream> {
  return navigator.mediaDevices.getUserMedia({ audio: true, video: callType === "video" });
}

// Turn the camera and microphone OFF (the browser's "recording" light goes out).
export function stopMedia(stream: MediaStream | null) {
  stream?.getTracks().forEach((track) => track.stop());
}

// Mute/unmute: a disabled track sends silence (or black video) instead of stopping.
export function setMicEnabled(stream: MediaStream | null, enabled: boolean) {
  stream?.getAudioTracks().forEach((track) => (track.enabled = enabled));
}

export function setCameraEnabled(stream: MediaStream | null, enabled: boolean) {
  stream?.getVideoTracks().forEach((track) => (track.enabled = enabled));
}

// One peer-to-peer connection for one call.
export class CallConnection {
  private pc: RTCPeerConnection;
  // ICE candidates can arrive before the offer/answer is applied; keep them until then
  private pendingCandidates: RTCIceCandidateInit[] = [];

  constructor(
    localStream: MediaStream,
    onIceCandidate: (candidate: RTCIceCandidateInit) => void,
    onRemoteStream: (stream: MediaStream) => void,
  ) {
    this.pc = new RTCPeerConnection({ iceServers: ICE_SERVERS });
    // Send our camera/mic tracks to the other person
    localStream.getTracks().forEach((track) => this.pc.addTrack(track, localStream));
    // Each possible network route the browser finds is sent to the other side
    this.pc.onicecandidate = (event) => {
      if (event.candidate) onIceCandidate(event.candidate.toJSON());
    };
    // The other person's video/audio arrives here
    this.pc.ontrack = (event) => onRemoteStream(event.streams[0]);
  }

  // Caller: create the offer (what we can send/receive) to send to the callee
  async makeOffer(): Promise<RTCSessionDescriptionInit> {
    const offer = await this.pc.createOffer();
    await this.pc.setLocalDescription(offer);
    return offer;
  }

  // Callee: apply the caller's offer and create our answer
  async answerOffer(offer: RTCSessionDescriptionInit): Promise<RTCSessionDescriptionInit> {
    await this.pc.setRemoteDescription(offer);
    await this.flushCandidates();
    const answer = await this.pc.createAnswer();
    await this.pc.setLocalDescription(answer);
    return answer;
  }

  // Caller: apply the callee's answer
  async applyAnswer(answer: RTCSessionDescriptionInit) {
    await this.pc.setRemoteDescription(answer);
    await this.flushCandidates();
  }

  async addCandidate(candidate: RTCIceCandidateInit) {
    if (this.pc.remoteDescription) {
      await this.pc.addIceCandidate(candidate);
    } else {
      this.pendingCandidates.push(candidate);
    }
  }

  private async flushCandidates() {
    for (const candidate of this.pendingCandidates) {
      await this.pc.addIceCandidate(candidate);
    }
    this.pendingCandidates = [];
  }

  close() {
    this.pc.close();
  }
}
