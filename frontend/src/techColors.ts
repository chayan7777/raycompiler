export interface TechTagStyle {
  accent: string;
  bg: string;
  border: string;
  tag: string;
}

const TECH_COLORS: Record<string, TechTagStyle> = {
  python: {
    accent: "#60a5fa",
    bg: "rgba(59, 130, 246, 0.14)",
    border: "rgba(59, 130, 246, 0.42)",
    tag: ".py",
  },
  cpp: {
    accent: "#818cf8",
    bg: "rgba(129, 140, 248, 0.14)",
    border: "rgba(129, 140, 248, 0.42)",
    tag: ".cpp",
  },
  c: {
    accent: "#38bdf8",
    bg: "rgba(56, 189, 248, 0.14)",
    border: "rgba(56, 189, 248, 0.42)",
    tag: ".c",
  },
  java: {
    accent: "#fb923c",
    bg: "rgba(251, 146, 60, 0.14)",
    border: "rgba(251, 146, 60, 0.42)",
    tag: ".java",
  },
  javascript: {
    accent: "#facc15",
    bg: "rgba(250, 204, 21, 0.13)",
    border: "rgba(250, 204, 21, 0.42)",
    tag: ".js",
  },
  typescript: {
    accent: "#22d3ee",
    bg: "rgba(34, 211, 238, 0.14)",
    border: "rgba(34, 211, 238, 0.42)",
    tag: ".ts",
  },
  bash: {
    accent: "#4ade80",
    bg: "rgba(74, 222, 128, 0.14)",
    border: "rgba(74, 222, 128, 0.42)",
    tag: ".sh",
  },
  go: {
    accent: "#2dd4bf",
    bg: "rgba(45, 212, 191, 0.14)",
    border: "rgba(45, 212, 191, 0.42)",
    tag: ".go",
  },
  rust: {
    accent: "#f472b6",
    bg: "rgba(244, 114, 182, 0.14)",
    border: "rgba(244, 114, 182, 0.42)",
    tag: ".rs",
  },
  ruby: {
    accent: "#fb7185",
    bg: "rgba(251, 113, 133, 0.14)",
    border: "rgba(251, 113, 133, 0.42)",
    tag: ".rb",
  },
  php: {
    accent: "#c084fc",
    bg: "rgba(192, 132, 252, 0.14)",
    border: "rgba(192, 132, 252, 0.42)",
    tag: ".php",
  },
  html: {
    accent: "#f97316",
    bg: "rgba(249, 115, 22, 0.14)",
    border: "rgba(249, 115, 22, 0.42)",
    tag: ".html",
  },
};

export function getTechStyle(languageId: string): TechTagStyle {
  return (
    TECH_COLORS[languageId] ?? {
      accent: "#38bdf8",
      bg: "rgba(56, 189, 248, 0.14)",
      border: "rgba(56, 189, 248, 0.4)",
      tag: `.${languageId}`,
    }
  );
}
