import { Fragment, useMemo } from "react";

interface TextSegment {
  text: string;
  color?: string;
  bgColor?: string;
  bold?: boolean;
  dim?: boolean;
  underline?: boolean;
}

const ANSI_FG_COLORS: Record<number, string> = {
  30: "#475569",
  31: "#f87171",
  32: "#34d399",
  33: "#fbbf24",
  34: "#60a5fa",
  35: "#c084fc",
  36: "#22d3ee",
  37: "#e2e8f0",
  90: "#64748b",
  91: "#fca5a5",
  92: "#6ee7b7",
  93: "#fde047",
  94: "#93c5fd",
  95: "#d8b4fe",
  96: "#67e8f9",
  97: "#ffffff",
};

const ANSI_BG_COLORS: Record<number, string> = {
  40: "rgba(15, 23, 42, 0.8)",
  41: "rgba(239, 68, 68, 0.25)",
  42: "rgba(16, 185, 129, 0.22)",
  43: "rgba(245, 158, 11, 0.22)",
  44: "rgba(59, 130, 246, 0.25)",
  45: "rgba(168, 85, 247, 0.25)",
  46: "rgba(6, 182, 212, 0.22)",
  47: "rgba(226, 232, 240, 0.18)",
};

/**
 * Normalize terminal control characters (\r progress overwrites, \b backspaces,
 * screen clears) so loops, spinners, and progress bars render like a real terminal.
 */
function applyTerminalControlChars(raw: string): string {
  const normalized = raw.replace(/\r\n/g, "\n");
  // Handle clear-screen ANSI sequences (keep only content after last screen clear)
  const screenChunks = normalized.split(/\x1b\[(?:2J|3J|H\x1b\[2J)/);
  const activeText = screenChunks[screenChunks.length - 1] ?? "";

  const lines: string[] = [""];
  let cursor = 0;

  for (let i = 0; i < activeText.length; i++) {
    const ch = activeText[i];
    if (ch === "\n") {
      lines.push("");
      cursor = 0;
    } else if (ch === "\r") {
      cursor = 0;
    } else if (ch === "\b") {
      if (cursor > 0) cursor -= 1;
    } else if (ch === "\x1b" && activeText[i + 1] === "[") {
      // Preserve valid ANSI SGR codes verbatim so the style pass handles them
      const endIdx = activeText.indexOf("m", i + 2);
      const seqLimit = Math.min(activeText.length, i + 24);
      if (endIdx !== -1 && endIdx < seqLimit && /^[\x1b\[0-9;]*m$/.test(activeText.slice(i, endIdx + 1))) {
        const seq = activeText.slice(i, endIdx + 1);
        lines[lines.length - 1] += seq;
        i = endIdx;
        continue;
      }
      // Strip unknown CSI control codes (cursor movement etc.) cleanly
      let j = i + 2;
      while (j < activeText.length && !/[A-Za-z]/.test(activeText[j])) j++;
      i = j;
    } else {
      const current = lines[lines.length - 1];
      // Overwrite visible characters when cursor sits inside existing line (simplified \r overwrite)
      if (cursor >= current.length) {
        lines[lines.length - 1] = current + ch;
        cursor = lines[lines.length - 1].length;
      } else {
        // Check if current line has no ANSI escapes; overwrite cleanly
        if (!current.includes("\x1b")) {
          lines[lines.length - 1] = current.slice(0, cursor) + ch + current.slice(cursor + 1);
        } else {
          lines[lines.length - 1] = current + ch;
        }
        cursor += 1;
      }
    }
  }

  return lines.join("\n");
}

function parseAnsiSegments(input: string): TextSegment[] {
  const prepared = applyTerminalControlChars(input);
  const segments: TextSegment[] = [];
  const regex = /\x1b\[([0-9;]*)m/g;
  let lastIndex = 0;
  let style: Omit<TextSegment, "text"> = {};

  for (const match of prepared.matchAll(regex)) {
    const idx = match.index ?? 0;
    if (idx > lastIndex) {
      segments.push({ text: prepared.slice(lastIndex, idx), ...style });
    }
    const codes = (match[1] || "0")
      .split(";")
      .filter(Boolean)
      .map((n) => Number.parseInt(n, 10));
    if (codes.length === 0) codes.push(0);

    for (const code of codes) {
      if (code === 0) {
        style = {};
      } else if (code === 1) {
        style = { ...style, bold: true };
      } else if (code === 2) {
        style = { ...style, dim: true };
      } else if (code === 4) {
        style = { ...style, underline: true };
      } else if (code === 22) {
        style = { ...style, bold: false, dim: false };
      } else if (code === 39) {
        style = { ...style, color: undefined };
      } else if (code === 49) {
        style = { ...style, bgColor: undefined };
      } else if (ANSI_FG_COLORS[code]) {
        style = { ...style, color: ANSI_FG_COLORS[code] };
      } else if (ANSI_BG_COLORS[code]) {
        style = { ...style, bgColor: ANSI_BG_COLORS[code] };
      }
    }
    lastIndex = idx + match[0].length;
  }

  if (lastIndex < prepared.length) {
    segments.push({ text: prepared.slice(lastIndex), ...style });
  }
  return segments;
}

interface TerminalOutputProps {
  text: string;
  className?: string;
}

export function TerminalOutput({ text, className = "console-pre" }: TerminalOutputProps) {
  const segments = useMemo(() => parseAnsiSegments(text), [text]);

  return (
    <pre className={className}>
      {segments.map((seg, idx) => {
        const hasStyle = seg.color || seg.bgColor || seg.bold || seg.dim || seg.underline;
        if (!hasStyle) {
          return <Fragment key={idx}>{seg.text}</Fragment>;
        }
        return (
          <span
            key={idx}
            style={{
              color: seg.color,
              backgroundColor: seg.bgColor,
              fontWeight: seg.bold ? 700 : undefined,
              opacity: seg.dim ? 0.7 : undefined,
              textDecoration: seg.underline ? "underline" : undefined,
            }}
          >
            {seg.text}
          </span>
        );
      })}
    </pre>
  );
}
