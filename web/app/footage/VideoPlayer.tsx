import {
  useEffect,
  useRef,
  useState,
  type ReactNode,
  type RefObject,
} from "react";
import {
  Layers,
  Maximize,
  Minimize,
  Pause,
  Play,
  RotateCcw,
  RotateCw,
} from "lucide-react";

import type { Kits } from "./kits";
import { KitLegend } from "./VisionReview";

type Props = {
  video: RefObject<HTMLVideoElement | null>;
  source: string;
  label: string;
  width: number;
  height: number;
  duration: number;
  overlay: ReactNode;
  analyzed: boolean;
  kits: Kits;
  onError: () => void;
};

function clock(seconds: number) {
  return [Math.floor(seconds / 60), Math.floor(seconds % 60)]
    .map((unit) => String(unit).padStart(2, "0"))
    .join(":");
}

// The stage (video + SVG) stays mounted across fullscreen changes. A browser's
// native video-only fullscreen drops sibling overlays and replaces our controls.
export function VideoPlayer({
  video,
  source,
  label,
  width,
  height,
  duration,
  overlay,
  analyzed,
  kits,
  onError,
}: Props) {
  const wrapper = useRef<HTMLDivElement>(null);
  const expandButton = useRef<HTMLButtonElement>(null);
  const [mode, setMode] = useState<"inline" | "screen" | "window">("inline");
  const [show, setShow] = useState(true);
  const [playing, setPlaying] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [speed, setSpeed] = useState(1);
  const expanded = mode !== "inline";
  const fullscreenLabel = expanded ? "Exit fullscreen" : "Enter fullscreen";

  useEffect(() => {
    const node = wrapper.current;
    function changed() {
      if (document.fullscreenElement === node) setMode("screen");
      else setMode((current) => (current === "screen" ? "inline" : current));
    }
    document.addEventListener("fullscreenchange", changed);
    return () => document.removeEventListener("fullscreenchange", changed);
  }, []);

  useEffect(() => {
    if (mode !== "window") return;
    const node = wrapper.current!;
    // Keep tab navigation in the fallback view, just as native fullscreen does.
    const outside: HTMLElement[] = [];
    for (
      let parent: HTMLElement | null = node;
      parent && parent !== document.body;
      parent = parent.parentElement
    ) {
      for (const sibling of Array.from(parent.parentElement?.children ?? [])) {
        if (
          sibling instanceof HTMLElement &&
          sibling !== parent &&
          !sibling.inert
        ) {
          outside.push(sibling);
          sibling.inert = true;
        }
      }
    }
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setMode("inline");
        expandButton.current?.focus({ preventScroll: true });
      }
    }
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("keydown", escape);
      for (const el of outside) el.inert = false;
    };
  }, [mode]);

  async function toggleFullscreen() {
    const node = wrapper.current;
    if (!node) return;
    expandButton.current?.focus({ preventScroll: true });
    if (document.fullscreenElement === node) {
      await document.exitFullscreen().catch(() => {});
    } else if (expanded) {
      setMode("inline");
    } else {
      if (document.fullscreenEnabled && node.requestFullscreen) {
        try {
          await node.requestFullscreen();
          return;
        } catch {
          // Embedded browsers and some phones deny element fullscreen.
        }
      }
      if (node.isConnected) setMode("window");
    }
  }

  function togglePlay() {
    const media = video.current;
    if (!media) return;
    if (media.paused) {
      media.play().catch(() => setPlaying(!media.paused));
    } else media.pause();
  }

  function seek(seconds: number) {
    const media = video.current;
    if (!media || !Number.isFinite(media.duration)) return;
    media.currentTime = Math.min(media.duration, Math.max(0, seconds));
    setElapsed(media.currentTime);
  }

  return (
    <div
      className={"vision-player" + (expanded ? " is-expanded" : "")}
      ref={wrapper}
      role="group"
      aria-label="Footage playback"
      onKeyDown={(event) => {
        if (
          event.altKey ||
          event.metaKey ||
          event.ctrlKey ||
          event.target instanceof HTMLSelectElement
        )
          return;
        if (event.key.toLowerCase() === "f" && !event.repeat) {
          event.preventDefault();
          void toggleFullscreen();
        } else if (event.target === video.current) {
          if (event.key === " " || event.key === "Enter") {
            event.preventDefault();
            if (!event.repeat) togglePlay();
          } else if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
            event.preventDefault();
            seek(
              video.current.currentTime + (event.key === "ArrowRight" ? 5 : -5),
            );
          }
        }
      }}
    >
      <div className="vision-stage">
        <video
          style={{ aspectRatio: width + " / " + height }}
          ref={video}
          tabIndex={0}
          playsInline
          disablePictureInPicture
          preload="auto"
          aria-label={label}
          aria-keyshortcuts="Space Enter F ArrowLeft ArrowRight"
          src={source}
          onTimeUpdate={(event) => setElapsed(event.currentTarget.currentTime)}
          onSeeked={(event) => setElapsed(event.currentTarget.currentTime)}
          onPlay={() => setPlaying(true)}
          onPause={() => setPlaying(false)}
          onEnded={() => setPlaying(false)}
          onError={onError}
          onClick={togglePlay}
          onDoubleClick={toggleFullscreen}
        />
        {show && overlay}
      </div>
      <div className="vision-controls">
        <input
          type="range"
          aria-label="Seek video"
          min={0}
          max={duration}
          step={0.01}
          value={elapsed}
          aria-valuetext={clock(elapsed) + " of " + clock(duration)}
          onChange={(e) => seek(e.target.valueAsNumber)}
        />
        <div className="clip-transport">
          <button
            className="vision-play"
            aria-label={playing ? "Pause" : "Play"}
            onClick={togglePlay}
          >
            {playing ? <Pause /> : <Play />}
          </button>
          <button
            aria-label="Back 5 seconds"
            title="Back 5 seconds"
            onClick={() => seek((video.current?.currentTime ?? elapsed) - 5)}
          >
            <RotateCcw />
          </button>
          <button
            aria-label="Forward 5 seconds"
            title="Forward 5 seconds"
            onClick={() => seek((video.current?.currentTime ?? elapsed) + 5)}
          >
            <RotateCw />
          </button>
          <span className="vision-clock">
            <strong>{clock(elapsed)}</strong> / {clock(duration)}
          </span>
          {expanded && analyzed && show && <KitLegend kits={kits} />}
          <select
            aria-label="Playback speed"
            value={speed}
            onChange={(event) => {
              const value = Number(event.target.value);
              if (video.current) video.current.playbackRate = value;
              setSpeed(value);
            }}
          >
            {[0.25, 0.5, 0.75, 1, 1.25, 1.5, 2].map((value) => (
              <option key={value} value={value}>
                {value}×
              </option>
            ))}
          </select>
          {analyzed && (
            <button
              className="vision-layers"
              title="Overlay"
              aria-label="Overlay"
              aria-pressed={show}
              onClick={() => setShow(!show)}
            >
              <Layers />
              <span>Overlay</span>
            </button>
          )}
          <button
            ref={expandButton}
            title={fullscreenLabel + " (F)"}
            aria-label={fullscreenLabel}
            aria-keyshortcuts="F"
            onClick={toggleFullscreen}
          >
            {expanded ? <Minimize /> : <Maximize />}
          </button>
        </div>
      </div>
    </div>
  );
}
