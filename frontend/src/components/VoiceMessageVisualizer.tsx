import { useEffect, useMemo, useRef, useState } from "react";
import { Pause, Play } from "lucide-react";

const WAVEFORM_BAR_COUNT = 32;
const waveformPeaksCache = new Map<string, number[]>();

function buildFallbackPeaks(seedSource: string, count = WAVEFORM_BAR_COUNT): number[] {
  let hash = 2166136261;
  for (let i = 0; i < seedSource.length; i += 1) {
    hash ^= seedSource.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  const bars: number[] = [];
  for (let i = 0; i < count; i += 1) {
    hash ^= (hash << 13) ^ (i * 31 + 7);
    hash = Math.imul(hash, 16777619);
    const norm = ((hash >>> 0) % 100) / 100;
    const envelope = Math.sin(((i + 0.5) / count) * Math.PI);
    bars.push(Math.max(0.18, Math.min(1, 0.22 + norm * 0.52 + envelope * 0.26)));
  }
  return bars;
}

async function decodeWaveformPeaks(
  src: string,
  count = WAVEFORM_BAR_COUNT
): Promise<number[]> {
  const cached = waveformPeaksCache.get(src);
  if (cached) return cached;

  const fallback = buildFallbackPeaks(src, count);
  const AudioCtx =
    window.AudioContext ||
    (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AudioCtx) {
    waveformPeaksCache.set(src, fallback);
    return fallback;
  }

  let ctx: AudioContext | null = null;
  try {
    const response = await fetch(src);
    const arrayBuffer = await response.arrayBuffer();
    ctx = new AudioCtx();
    const audioBuffer = await ctx.decodeAudioData(arrayBuffer);
    const channelData = audioBuffer.getChannelData(0);
    if (!channelData || channelData.length === 0) {
      waveformPeaksCache.set(src, fallback);
      return fallback;
    }

    const blockSize = Math.max(1, Math.floor(channelData.length / count));
    const rawPeaks: number[] = [];
    let maxPeak = 0;
    for (let i = 0; i < count; i += 1) {
      const start = i * blockSize;
      const end = Math.min(channelData.length, start + blockSize);
      let peak = 0;
      for (let j = start; j < end; j += 1) {
        const abs = Math.abs(channelData[j]);
        if (abs > peak) peak = abs;
      }
      rawPeaks.push(peak);
      if (peak > maxPeak) maxPeak = peak;
    }

    const normalized =
      maxPeak > 0.001
        ? rawPeaks.map((p) => Math.max(0.14, Math.min(1, p / maxPeak)))
        : fallback;
    waveformPeaksCache.set(src, normalized);
    return normalized;
  } catch {
    waveformPeaksCache.set(src, fallback);
    return fallback;
  } finally {
    if (ctx && ctx.state !== "closed") {
      void ctx.close().catch(() => undefined);
    }
  }
}

function formatAudioTime(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return "0:00";
  const rounded = Math.floor(seconds);
  const mins = Math.floor(rounded / 60);
  const secs = String(rounded % 60).padStart(2, "0");
  return `${mins}:${secs}`;
}

interface VoiceMessagePlayerProps {
  src: string;
  variant?: "mine" | "theirs" | "pending";
}

export function VoiceMessagePlayer({
  src,
  variant = "theirs",
}: VoiceMessagePlayerProps) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [peaks, setPeaks] = useState<number[]>(() => buildFallbackPeaks(src));
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [playbackRate, setPlaybackRate] = useState<1 | 1.5 | 2>(1);

  useEffect(() => {
    let cancelled = false;
    setIsPlaying(false);
    setCurrentTime(0);
    setDuration(0);
    setPeaks(buildFallbackPeaks(src));
    void decodeWaveformPeaks(src).then((decoded) => {
      if (!cancelled) setPeaks(decoded);
    });
    return () => {
      cancelled = true;
    };
  }, [src]);

  useEffect(() => {
    if (audioRef.current) {
      audioRef.current.playbackRate = playbackRate;
    }
  }, [playbackRate]);

  const progress = useMemo(() => {
    if (!duration || !Number.isFinite(duration)) return 0;
    return Math.max(0, Math.min(1, currentTime / duration));
  }, [currentTime, duration]);

  const togglePlayback = async () => {
    const audio = audioRef.current;
    if (!audio) return;
    if (isPlaying) {
      audio.pause();
      return;
    }
    try {
      audio.playbackRate = playbackRate;
      await audio.play();
    } catch {
      setIsPlaying(false);
    }
  };

  const handleSeekBar = (e: React.MouseEvent<HTMLDivElement>) => {
    const audio = audioRef.current;
    if (!audio || !duration || !Number.isFinite(duration)) return;
    const rect = e.currentTarget.getBoundingClientRect();
    if (rect.width <= 0) return;
    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    audio.currentTime = ratio * duration;
    setCurrentTime(audio.currentTime);
  };

  const cycleSpeed = () => {
    setPlaybackRate((prev) => (prev === 1 ? 1.5 : prev === 1.5 ? 2 : 1));
  };

  const activeBarsCount = Math.round(progress * peaks.length);

  return (
    <div
      className={`voice-viz-player voice-viz-${variant} ${isPlaying ? "playing" : ""}`}
      aria-label="Voice message waveform player"
    >
      <audio
        ref={audioRef}
        preload="metadata"
        src={src}
        onLoadedMetadata={(e) => {
          const d = e.currentTarget.duration;
          if (Number.isFinite(d) && d > 0) setDuration(d);
        }}
        onDurationChange={(e) => {
          const d = e.currentTarget.duration;
          if (Number.isFinite(d) && d > 0) setDuration(d);
        }}
        onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
        onPlay={() => setIsPlaying(true)}
        onPause={() => setIsPlaying(false)}
        onEnded={() => {
          setIsPlaying(false);
          setCurrentTime(0);
        }}
      />

      <button
        type="button"
        className="voice-viz-play-btn"
        onClick={() => void togglePlayback()}
        aria-label={isPlaying ? "Pause voice message" : "Play voice message"}
      >
        {isPlaying ? <Pause size={14} /> : <Play size={14} style={{ marginLeft: 1 }} />}
      </button>

      <div className="voice-viz-body">
        <div
          className="voice-viz-bars"
          role="slider"
          aria-label="Voice message waveform progress"
          aria-valuemin={0}
          aria-valuemax={Math.round(duration || 0)}
          aria-valuenow={Math.round(currentTime)}
          tabIndex={0}
          onClick={handleSeekBar}
          onKeyDown={(e) => {
            const audio = audioRef.current;
            if (!audio || !duration || !Number.isFinite(duration)) return;
            if (e.key === "ArrowRight") {
              audio.currentTime = Math.min(duration, audio.currentTime + 2);
            } else if (e.key === "ArrowLeft") {
              audio.currentTime = Math.max(0, audio.currentTime - 2);
            }
          }}
        >
          {peaks.map((amp, idx) => {
            const played = idx < activeBarsCount;
            const head = isPlaying && idx === activeBarsCount;
            return (
              <span
                key={idx}
                className={`voice-viz-bar ${played ? "played" : ""} ${head ? "head" : ""}`}
                style={{
                  height: `${Math.round(amp * 100)}%`,
                  animationDelay: isPlaying ? `${(idx % 6) * 80}ms` : undefined,
                }}
              />
            );
          })}
        </div>
        <div className="voice-viz-footer">
          <span className="voice-viz-time">
            {isPlaying || currentTime > 0
              ? `${formatAudioTime(currentTime)} / ${formatAudioTime(duration)}`
              : duration > 0
              ? formatAudioTime(duration)
              : "Voice note"}
          </span>
          <button
            type="button"
            className="voice-viz-speed-btn"
            onClick={cycleSpeed}
            title="Change playback speed"
          >
            {playbackRate}x
          </button>
        </div>
      </div>
    </div>
  );
}

interface LiveVoiceVisualizerProps {
  stream: MediaStream | null;
}

const LIVE_BAR_COUNT = 24;

export function LiveVoiceVisualizer({ stream }: LiveVoiceVisualizerProps) {
  const [levels, setLevels] = useState<number[]>(() =>
    Array.from({ length: LIVE_BAR_COUNT }, (_, i) =>
      0.22 + 0.16 * Math.abs(Math.sin(i * 0.55))
    )
  );

  useEffect(() => {
    if (!stream) return;
    const AudioCtx =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;

    let rafId = 0;
    let ctx: AudioContext | null = null;
    try {
      ctx = new AudioCtx();
      const source = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 64;
      analyser.smoothingTimeConstant = 0.72;
      source.connect(analyser);
      const bins = new Uint8Array(analyser.frequencyBinCount);

      const renderFrame = () => {
        analyser.getByteFrequencyData(bins);
        const next: number[] = [];
        for (let i = 0; i < LIVE_BAR_COUNT; i += 1) {
          const binIdx = Math.min(bins.length - 1, Math.floor((i / LIVE_BAR_COUNT) * bins.length));
          const val = bins[binIdx] / 255;
          next.push(Math.max(0.16, Math.min(1, val * 1.15 + 0.14)));
        }
        setLevels(next);
        rafId = window.requestAnimationFrame(renderFrame);
      };
      rafId = window.requestAnimationFrame(renderFrame);
    } catch {
      // Fallback to ambient animated bars in CSS
    }

    return () => {
      if (rafId) window.cancelAnimationFrame(rafId);
      if (ctx && ctx.state !== "closed") {
        void ctx.close().catch(() => undefined);
      }
    };
  }, [stream]);

  return (
    <div className="voice-live-viz" aria-label="Live microphone waveform">
      {levels.map((lvl, idx) => (
        <span
          key={idx}
          className="voice-live-bar"
          style={{ height: `${Math.round(lvl * 100)}%` }}
        />
      ))}
    </div>
  );
}
