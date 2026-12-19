// Pemutar live MSE untuk go2rtc (bawaan Frigate) lewat websocket
// /live/mse/api/ws?src=<nama-stream>. nginx memverifikasi sesi ke backend
// untuk setiap koneksi; frontend hanya mengenal NAMA stream, bukan URL kamera.
//
// Protokol go2rtc: klien mengirim {"type":"mse","value":"<codec yang didukung>"},
// server membalas {"type":"mse","value":"video/mp4; codecs=..."} lalu potongan
// fMP4 biner. iPhone (Safari 17.1+) memakai ManagedMediaSource.

export type PlayerState = "idle" | "connecting" | "live" | "reconnecting" | "unsupported";

const CODECS = [
  "avc1.640029",
  "avc1.64002A",
  "avc1.640033",
  "hvc1.1.6.L153.B0",
  "mp4a.40.2",
  "mp4a.40.5",
  "flac",
  "opus",
];

interface MediaSourceCtor {
  new (): MediaSource;
  isTypeSupported(type: string): boolean;
}

function mediaSourceCtor(): { Ctor: MediaSourceCtor; managed: boolean } | null {
  const w = window as unknown as { ManagedMediaSource?: MediaSourceCtor; MediaSource?: MediaSourceCtor };
  if (w.ManagedMediaSource) return { Ctor: w.ManagedMediaSource, managed: true };
  if (w.MediaSource) return { Ctor: w.MediaSource, managed: false };
  return null;
}

export function mseSupported(): boolean {
  return mediaSourceCtor() !== null;
}

const MAX_BUFFER_SECONDS = 10;
const STALL_TIMEOUT_MS = 10_000;

export class MseSession {
  private ws: WebSocket | null = null;
  private ms: MediaSource | null = null;
  private sb: SourceBuffer | null = null;
  private queue: ArrayBuffer[] = [];
  private objectUrl: string | null = null;
  private retryTimer: number | undefined;
  private stallTimer: number | undefined;
  private attempt = 0;
  private stopped = true;
  private lastData = 0;

  constructor(
    private readonly video: HTMLVideoElement,
    private readonly stream: string,
    private readonly onState: (state: PlayerState, detail?: string) => void,
  ) {}

  start(): void {
    if (!mseSupported()) {
      this.onState("unsupported");
      return;
    }
    this.stopped = false;
    this.attempt = 0;
    this.connect();
  }

  stop(): void {
    this.stopped = true;
    window.clearTimeout(this.retryTimer);
    window.clearInterval(this.stallTimer);
    this.teardown();
    this.onState("idle");
  }

  private connect(): void {
    const found = mediaSourceCtor();
    if (!found) return;
    this.teardown();
    this.onState(this.attempt === 0 ? "connecting" : "reconnecting");

    const { Ctor, managed } = found;
    const ms = new Ctor();
    this.ms = ms;
    if (managed) {
      this.video.disableRemotePlayback = true;
      this.video.srcObject = ms as unknown as MediaProvider;
    } else {
      this.objectUrl = URL.createObjectURL(ms);
      this.video.src = this.objectUrl;
    }
    ms.addEventListener("sourceopen", () => this.openSocket(Ctor), { once: true });
  }

  private openSocket(Ctor: MediaSourceCtor): void {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${location.host}/live/mse/api/ws?src=${encodeURIComponent(this.stream)}`);
    ws.binaryType = "arraybuffer";
    this.ws = ws;

    ws.onopen = () => {
      const supported = CODECS.filter((c) => Ctor.isTypeSupported(`video/mp4; codecs="${c}"`));
      ws.send(JSON.stringify({ type: "mse", value: supported.join(",") }));
      this.lastData = Date.now();
      window.clearInterval(this.stallTimer);
      this.stallTimer = window.setInterval(() => {
        if (Date.now() - this.lastData > STALL_TIMEOUT_MS) this.scheduleReconnect("Tidak ada data");
      }, 2_000);
    };

    ws.onmessage = (ev: MessageEvent) => {
      if (typeof ev.data === "string") {
        let msg: { type?: string; value?: string };
        try {
          msg = JSON.parse(ev.data);
        } catch {
          return;
        }
        if (msg.type === "mse" && msg.value && this.ms?.readyState === "open") {
          try {
            this.sb = this.ms.addSourceBuffer(msg.value);
            this.sb.mode = "segments";
            this.sb.addEventListener("updateend", () => this.afterUpdate());
          } catch {
            this.scheduleReconnect("Codec tidak didukung browser");
          }
        } else if (msg.type === "error") {
          this.scheduleReconnect(msg.value ?? "Stream error");
        }
        return;
      }
      this.lastData = Date.now();
      this.queue.push(ev.data as ArrayBuffer);
      this.flush();
    };

    ws.onclose = () => this.scheduleReconnect("Koneksi terputus");
    ws.onerror = () => this.scheduleReconnect("Koneksi gagal");
  }

  private flush(): void {
    const sb = this.sb;
    if (!sb || sb.updating || this.queue.length === 0 || this.ms?.readyState !== "open") return;
    const total = this.queue.reduce((n, b) => n + b.byteLength, 0);
    const data = new Uint8Array(total);
    let offset = 0;
    for (const chunk of this.queue) {
      data.set(new Uint8Array(chunk), offset);
      offset += chunk.byteLength;
    }
    this.queue = [];
    try {
      sb.appendBuffer(data);
    } catch {
      // QuotaExceeded: buang buffer lama lalu coba lagi pada updateend berikutnya.
      this.trim(true);
    }
  }

  private afterUpdate(): void {
    const sb = this.sb;
    if (!sb || sb.updating) return;
    if (sb.buffered.length) {
      const end = sb.buffered.end(sb.buffered.length - 1);
      if (this.attempt !== -1) {
        this.attempt = -1; // tanda: sudah pernah live pada koneksi ini
        this.onState("live");
      }
      // Tetap di tepi live: lompat bila tertinggal (mis. setelah tab kembali aktif).
      if (this.video.currentTime < end - 1.5 || this.video.currentTime > end) {
        this.video.currentTime = Math.max(end - 0.3, 0);
      }
      if (this.video.paused) void this.video.play().catch(() => undefined);
      if (this.trim(false)) return;
    }
    this.flush();
  }

  /** Batasi buffer agar memori HP tidak terus bertambah. True bila remove dijalankan. */
  private trim(force: boolean): boolean {
    const sb = this.sb;
    if (!sb || sb.updating || !sb.buffered.length) return false;
    const start = sb.buffered.start(0);
    const end = sb.buffered.end(sb.buffered.length - 1);
    if (force || end - start > MAX_BUFFER_SECONDS) {
      const until = force ? end - 1 : end - 5;
      if (until > start) {
        sb.remove(start, until);
        return true;
      }
    }
    return false;
  }

  private scheduleReconnect(reason: string): void {
    if (this.stopped) return;
    window.clearInterval(this.stallTimer);
    window.clearTimeout(this.retryTimer);
    this.teardown();
    const n = this.attempt < 0 ? 1 : this.attempt + 1;
    this.attempt = n;
    this.onState("reconnecting", reason);
    // 2s, 4s, 8s … maks 30s
    const delay = Math.min(30_000, 1_000 * 2 ** Math.min(n, 5));
    this.retryTimer = window.setTimeout(() => this.connect(), delay);
  }

  private teardown(): void {
    if (this.ws) {
      this.ws.onopen = this.ws.onmessage = this.ws.onclose = this.ws.onerror = null;
      try {
        this.ws.close();
      } catch {
        /* abaikan */
      }
      this.ws = null;
    }
    this.sb = null;
    this.queue = [];
    if (this.ms && this.ms.readyState === "open") {
      try {
        this.ms.endOfStream();
      } catch {
        /* abaikan */
      }
    }
    this.ms = null;
    this.video.removeAttribute("src");
    this.video.srcObject = null;
    if (this.objectUrl) {
      URL.revokeObjectURL(this.objectUrl);
      this.objectUrl = null;
    }
  }
}
