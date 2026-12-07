const IMAGE_EXT_MIME: Record<string, string> = {
  png: "image/png",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  jfif: "image/jpeg",
  webp: "image/webp",
  gif: "image/gif",
  svg: "image/svg+xml",
  bmp: "image/bmp",
  ico: "image/x-icon",
  tif: "image/tiff",
  tiff: "image/tiff",
  avif: "image/avif",
  heic: "image/heic",
  heif: "image/heif",
};

const MAX_DATA_URL_LENGTH = 1_800_000;
const MAX_DIMENSION = 384;

function readFileAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("Could not read selected image file."));
    reader.readAsDataURL(file);
  });
}

function normalizeImageMime(dataUrl: string, file: File): string {
  if (dataUrl.startsWith("data:image/")) return dataUrl;
  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  const mime = IMAGE_EXT_MIME[ext];
  if (!mime) return dataUrl;
  const commaIdx = dataUrl.indexOf(",");
  if (commaIdx < 0) return dataUrl;
  const payload = dataUrl.slice(commaIdx + 1);
  return `data:${mime};base64,${payload}`;
}

function compressRasterViaCanvas(dataUrl: string, maxDim: number): Promise<string | null> {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => {
      try {
        const w = img.naturalWidth || maxDim;
        const h = img.naturalHeight || maxDim;
        const scale = Math.min(1, maxDim / Math.max(w, h));
        const targetW = Math.max(1, Math.round(w * scale));
        const targetH = Math.max(1, Math.round(h * scale));
        const canvas = document.createElement("canvas");
        canvas.width = targetW;
        canvas.height = targetH;
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          resolve(null);
          return;
        }
        ctx.drawImage(img, 0, 0, targetW, targetH);
        const compressed = canvas.toDataURL("image/webp", 0.88);
        if (compressed.startsWith("data:image/webp")) {
          resolve(compressed);
        } else {
          resolve(canvas.toDataURL("image/png"));
        }
      } catch {
        resolve(null);
      }
    };
    img.onerror = () => resolve(null);
    img.src = dataUrl;
  });
}

/**
 * Load any image format from the user's device (PNG, JPG, WebP, GIF, SVG, BMP, TIFF, AVIF, HEIC, ICO, etc.)
 * and prepare a compact, browser-safe image data URL.
 */
export async function readDeviceImageAsDataUrl(
  file: File,
  maxDim = MAX_DIMENSION
): Promise<string> {
  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  const looksLikeImage = file.type.startsWith("image/") || ext in IMAGE_EXT_MIME;
  if (!looksLikeImage) {
    throw new Error("Please select a valid image file (PNG, JPG, GIF, WebP, SVG, BMP, HEIC, etc.).");
  }

  const rawDataUrl = normalizeImageMime(await readFileAsDataUrl(file), file);
  if (!rawDataUrl.startsWith("data:image/")) {
    throw new Error("Selected file could not be read as an image.");
  }

  // Keep animated GIFs & crisp vector SVGs verbatim when within size budget.
  const isGifOrSvg =
    rawDataUrl.startsWith("data:image/gif") || rawDataUrl.startsWith("data:image/svg+xml");
  if (isGifOrSvg && rawDataUrl.length <= MAX_DATA_URL_LENGTH) {
    return rawDataUrl;
  }

  const compressed = await compressRasterViaCanvas(rawDataUrl, maxDim);
  if (compressed && compressed.length <= MAX_DATA_URL_LENGTH) {
    return compressed;
  }

  if (rawDataUrl.length <= MAX_DATA_URL_LENGTH) {
    return rawDataUrl;
  }

  throw new Error("Image file is too large even after compression. Please pick an image under 2 MB.");
}

export function blobToDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("Could not process audio recording."));
    reader.readAsDataURL(blob);
  });
}

export async function readDeviceAudioAsDataUrl(file: File): Promise<string> {
  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  const audioExts = new Set(["mp3", "wav", "ogg", "webm", "m4a", "aac", "flac", "opus"]);
  if (!file.type.startsWith("audio/") && !audioExts.has(ext)) {
    throw new Error("Please choose a valid audio/voice file (MP3, WAV, M4A, OGG, WebM, etc.).");
  }
  const url = await readFileAsDataUrl(file);
  if (url.length > 4_800_000) {
    throw new Error("Audio clip is too large (max ~3.5 MB).");
  }
  if (!url.startsWith("data:audio/") && !url.startsWith("data:video/webm")) {
    const commaIdx = url.indexOf(",");
    if (commaIdx > 0) {
      return `data:audio/${ext || "mpeg"};base64,${url.slice(commaIdx + 1)}`;
    }
  }
  return url;
}
