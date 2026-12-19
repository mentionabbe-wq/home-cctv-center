import { useEffect, useRef, useState } from "react";
import { MseSession, mseSupported, type PlayerState } from "../services/mse";

interface Props {
  stream: string;
  /** Snapshot JPEG: poster saat menyambung & fallback bila browser tanpa MSE. */
  snapshotUrl: string;
  /** false = putuskan koneksi (tile tidak terlihat / tab disembunyikan). */
  active: boolean;
  onState?: (state: PlayerState, detail?: string) => void;
  className?: string;
}

const SNAPSHOT_FALLBACK_MS = 2_000;

export function LivePlayer({ stream, snapshotUrl, active, onState, className = "" }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [state, setState] = useState<PlayerState>("idle");
  const [snapTick, setSnapTick] = useState(() => Date.now());
  const onStateRef = useRef(onState);
  onStateRef.current = onState;
  const supported = mseSupported();

  useEffect(() => {
    const video = videoRef.current;
    if (!video || !active || !supported) return;
    const session = new MseSession(video, stream, (s, detail) => {
      setState(s);
      onStateRef.current?.(s, detail);
    });
    session.start();
    return () => session.stop();
  }, [stream, active, supported]);

  // Browser tanpa MSE (iOS < 17.1): perbarui snapshot berkala.
  useEffect(() => {
    if (supported || !active) return;
    onStateRef.current?.("unsupported");
    const t = window.setInterval(() => setSnapTick(Date.now()), SNAPSHOT_FALLBACK_MS);
    return () => window.clearInterval(t);
  }, [supported, active]);

  const showSnapshot = !supported || state !== "live";
  const snapSrc = `${snapshotUrl}${snapshotUrl.includes("?") ? "&" : "?"}t=${supported ? "poster" : snapTick}`;

  return (
    <div className={`relative h-full w-full bg-black ${className}`}>
      {supported && (
        <video
          ref={videoRef}
          className="h-full w-full object-contain"
          muted
          autoPlay
          playsInline
          disablePictureInPicture
        />
      )}
      {showSnapshot && active && (
        <img
          src={snapSrc}
          alt=""
          className="absolute inset-0 h-full w-full object-contain opacity-80"
          onError={(e) => ((e.target as HTMLImageElement).style.visibility = "hidden")}
          onLoad={(e) => ((e.target as HTMLImageElement).style.visibility = "visible")}
        />
      )}
    </div>
  );
}
