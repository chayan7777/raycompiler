export interface DetectedInputPrompt {
  id: string;
  label: string;
}

function cleanPromptText(raw: string, fallback: string): string {
  const cleaned = raw.replace(/\s+/g, " ").trim().replace(/[:>\s]+$/, "");
  return cleaned || fallback;
}

/**
 * Detect whether source code reads runtime standard input and extract
 * human-readable prompt labels so interactive programs can be run cleanly.
 */
export function extractInteractiveInputPrompts(
  language: string,
  code: string
): DetectedInputPrompt[] {
  const prompts: DetectedInputPrompt[] = [];
  const src = code || "";

  if (language === "python") {
    const pyMatches = [...src.matchAll(/\binput\s*\(\s*(?:(['"])(.*?)\1)?\s*\)/g)];
    pyMatches.forEach((m, idx) => {
      prompts.push({
        id: `py-in-${idx}`,
        label: cleanPromptText(m[2] ?? "", `Input value #${idx + 1}`),
      });
    });
    if (prompts.length === 0 && /\bsys\.stdin\.(read|readline|readlines)\b/.test(src)) {
      prompts.push({ id: "py-stdin-0", label: "Standard Input (stdin)" });
    }
    return prompts;
  }

  if (language === "cpp") {
    const lines = src.split("\n");
    let lastCout = "";
    let count = 0;
    for (const line of lines) {
      const coutMatch = line.match(/cout\s*<<\s*(['"])(.*?)\1/);
      if (coutMatch) {
        lastCout = coutMatch[2];
      }
      if (/\bgetline\s*\(\s*cin/.test(line)) {
        prompts.push({
          id: `cpp-in-${count}`,
          label: cleanPromptText(lastCout, `Input text #${count + 1}`),
        });
        count += 1;
        lastCout = "";
        continue;
      }
      const cinMatch = line.match(/\bcin\s*((?:>>\s*[A-Za-z_][A-Za-z0-9_.\[\]]*\s*)+)/);
      if (cinMatch) {
        const vars = [...cinMatch[1].matchAll(/>>\s*([A-Za-z_][A-Za-z0-9_.\[\]]*)/g)].map((m) => m[1]);
        vars.forEach((v) => {
          prompts.push({
            id: `cpp-in-${count}`,
            label: cleanPromptText(
              lastCout && vars.length === 1 ? lastCout : `Enter ${v}`,
              `Input ${v}`
            ),
          });
          count += 1;
        });
        lastCout = "";
      }
    }
    return prompts;
  }

  if (language === "c") {
    const lines = src.split("\n");
    let lastPrintf = "";
    let count = 0;
    for (const line of lines) {
      const pfMatch = line.match(/printf\s*\(\s*(['"])(.*?)\1/);
      if (pfMatch && !/%[sdfclux]/.test(pfMatch[2])) {
        lastPrintf = pfMatch[2];
      }
      if (/\bfgets\s*\([^)]*,\s*stdin\s*\)/.test(line)) {
        prompts.push({
          id: `c-in-${count}`,
          label: cleanPromptText(lastPrintf, `Input line #${count + 1}`),
        });
        count += 1;
        lastPrintf = "";
      }
      const scanfMatch = line.match(/\bscanf\s*\(\s*(['"])(.*?)\1/);
      if (scanfMatch) {
        const specifiers = [...scanfMatch[2].matchAll(/%[0-9.]*[hlL]*[diuoxfeEgGcspn]/g)];
        const n = Math.max(1, specifiers.length);
        for (let i = 0; i < n; i++) {
          prompts.push({
            id: `c-in-${count}`,
            label: cleanPromptText(n === 1 ? lastPrintf : "", `Input value #${count + 1}`),
          });
          count += 1;
        }
        lastPrintf = "";
      }
    }
    return prompts;
  }

  if (language === "java") {
    const lines = src.split("\n");
    let lastPrint = "";
    let count = 0;
    const hasScanner = /\bnew\s+Scanner\s*\(\s*System\.in\s*\)/.test(src);
    if (!hasScanner && !/System\.in\.read|BufferedReader\s*\(\s*new\s+InputStreamReader\s*\(\s*System\.in/.test(src)) {
      return [];
    }
    for (const line of lines) {
      const pMatch = line.match(/System\.out\.print(?:ln)?\s*\(\s*(['"])(.*?)\1/);
      if (pMatch) lastPrint = pMatch[2];
      if (/\b(?:nextLine|nextInt|nextDouble|nextFloat|nextLong|nextBoolean|next|readLine)\s*\(\s*\)/.test(line)) {
        prompts.push({
          id: `java-in-${count}`,
          label: cleanPromptText(lastPrint, `Input value #${count + 1}`),
        });
        count += 1;
        lastPrint = "";
      }
    }
    return prompts;
  }

  if (language === "javascript" || language === "typescript") {
    const askMatches = [...src.matchAll(/\b(?:ask|rl\.question)\s*\(\s*(['"`])(.*?)\1/g)];
    askMatches.forEach((m, idx) => {
      prompts.push({
        id: `js-in-${idx}`,
        label: cleanPromptText(m[2] ?? "", `Input value #${idx + 1}`),
      });
    });
    if (prompts.length === 0 && /fs\.readFileSync\s*\(\s*0|process\.stdin/.test(src)) {
      prompts.push({ id: "js-stdin-0", label: "Standard Input (stdin)" });
    }
    return prompts;
  }

  if (language === "go") {
    const lines = src.split("\n");
    let lastPrint = "";
    let count = 0;
    for (const line of lines) {
      const pMatch = line.match(/fmt\.Print(?:ln|f)?\s*\(\s*"(.*?)"/);
      if (pMatch) lastPrint = pMatch[1];
      if (/\b(?:fmt\.Scan(?:ln|f)?|ReadString)\s*\(/.test(line)) {
        prompts.push({
          id: `go-in-${count}`,
          label: cleanPromptText(lastPrint, `Input value #${count + 1}`),
        });
        count += 1;
        lastPrint = "";
      }
    }
    return prompts;
  }

  if (language === "rust") {
    const callMatches = [...src.matchAll(/\bread_input\s*\(\s*"(.*?)"\s*\)/g)];
    if (callMatches.length > 0) {
      return callMatches.map((m, idx) => ({
        id: `rs-in-${idx}`,
        label: cleanPromptText(m[1] ?? "", `Input value #${idx + 1}`),
      }));
    }
    const rawReads = [...src.matchAll(/stdin\s*\(\)\s*\.\s*read_line/g)];
    return rawReads.map((_, idx) => ({
      id: `rs-in-${idx}`,
      label: `Input value #${idx + 1}`,
    }));
  }

  if (language === "ruby") {
    const lines = src.split("\n");
    let lastPrint = "";
    let count = 0;
    for (const line of lines) {
      const pMatch = line.match(/\b(?:print|puts)\s+(['"])(.*?)\1/);
      if (pMatch) lastPrint = pMatch[2];
      if (/\b(?:gets|STDIN\.gets)\b/.test(line)) {
        prompts.push({
          id: `rb-in-${count}`,
          label: cleanPromptText(lastPrint, `Input value #${count + 1}`),
        });
        count += 1;
        lastPrint = "";
      }
    }
    return prompts;
  }

  if (language === "php") {
    const lines = src.split("\n");
    let lastEcho = "";
    let count = 0;
    for (const line of lines) {
      const eMatch = line.match(/\becho\s+(['"])(.*?)\1/);
      if (eMatch) lastEcho = eMatch[2];
      if (/\bfgets\s*\(\s*STDIN|\breadline\s*\(/.test(line)) {
        prompts.push({
          id: `php-in-${count}`,
          label: cleanPromptText(lastEcho, `Input value #${count + 1}`),
        });
        count += 1;
        lastEcho = "";
      }
    }
    return prompts;
  }

  if (language === "bash") {
    const readMatches = [...src.matchAll(/\bread\b[^\n]*/g)];
    return readMatches.map((m, idx) => {
      const pMatch = m[0].match(/-p\s+(['"])(.*?)\1/);
      return {
        id: `sh-in-${idx}`,
        label: cleanPromptText(pMatch?.[2] ?? "", `Input value #${idx + 1}`),
      };
    });
  }

  return [];
}
