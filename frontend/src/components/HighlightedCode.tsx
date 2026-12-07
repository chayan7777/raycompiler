import { useEffect, useState } from "react";
import { monaco, resolveMonacoLanguageId } from "../monacoSetup";

interface HighlightedCodeProps {
  code: string;
  language: string;
  className?: string;
}

export function HighlightedCode({
  code,
  language,
  className = "",
}: HighlightedCodeProps) {
  const [html, setHtml] = useState<string>("");
  const monacoId = resolveMonacoLanguageId(language);

  useEffect(() => {
    let cancelled = false;
    setHtml("");
    void monaco.editor
      .colorize(code, monacoId, { tabSize: 2 })
      .then((colorized) => {
        if (!cancelled) {
          setHtml(colorized);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setHtml("");
        }
      });

    return () => {
      cancelled = true;
    };
  }, [code, monacoId]);

  if (html) {
    return (
      <pre
        className={`monaco-colorized-pre ${className}`.trim()}
        dangerouslySetInnerHTML={{ __html: html }}
      />
    );
  }

  return <pre className={className}>{code}</pre>;
}
