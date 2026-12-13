// Records the audio of BOTH people in a call (my mic + my friend's audio)
// into one file, for the AI summary.
//
// MediaRecorder can only record one stream, so the Web Audio API first mixes
// the two audio streams together into a single stream.
export class CallRecorder {
  private context: AudioContext;
  private recorder: MediaRecorder;
  private chunks: Blob[] = [];

  constructor(localStream: MediaStream, remoteStream: MediaStream) {
    this.context = new AudioContext();
    const mix = this.context.createMediaStreamDestination();
    for (const stream of [localStream, remoteStream]) {
      const audioTracks = stream.getAudioTracks();
      if (audioTracks.length > 0) {
        // Only the audio tracks: the video isn't recorded
        this.context.createMediaStreamSource(new MediaStream(audioTracks)).connect(mix);
      }
    }
    // Chrome may start the AudioContext paused; make sure it runs
    void this.context.resume();

    const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus") ? "audio/webm;codecs=opus" : "";
    this.recorder = new MediaRecorder(mix.stream, mimeType ? { mimeType } : undefined);
    this.recorder.ondataavailable = (event) => {
      if (event.data.size > 0) this.chunks.push(event.data);
    };
    this.recorder.start(1000); // hand over a piece every second
  }

  // Stop recording and get the whole recording as one file
  stop(): Promise<Blob> {
    return new Promise((resolve) => {
      const finish = () => {
        void this.context.close(); // free the audio mixer
        resolve(new Blob(this.chunks, { type: this.recorder.mimeType || "audio/webm" }));
      };
      if (this.recorder.state === "inactive") {
        finish();
      } else {
        this.recorder.onstop = finish; // fires after the last piece was delivered
        this.recorder.stop();
      }
    });
  }
}
