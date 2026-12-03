/** Structured mixed-shape validation report from API 422 or pipeline error_message. */

export interface MixedShapeSummary {
  bad_rows: number;
  total_rows: number;
  bad_row_rate: number;
  row_threshold: number;
  per_row_feature_miss_threshold?: number;
  feature_count?: number;
  message?: string;
}

export interface MixedShapeFeatureMiss {
  name: string;
  path: string;
  miss_count: number;
  miss_rate: number;
}

export interface MixedShapeSampleFailure {
  row_index: number;
  missing_features: string[];
  missing_paths?: string[];
  row_feature_miss_rate?: number;
}

export interface MixedShapePayloadKey {
  key: string;
  presence_rate: number;
  present_count: number;
}

export interface MixedShapeReport {
  kind: "mixed_shape";
  summary: MixedShapeSummary;
  features: MixedShapeFeatureMiss[];
  sample_failures: MixedShapeSampleFailure[];
  payload_keys: MixedShapePayloadKey[];
  next_steps: string[];
}

const MARKER = "<!-- mixed_shape:v1 -->";

function isMixedShapeReport(value: unknown): value is MixedShapeReport {
  if (!value || typeof value !== "object") return false;
  const o = value as Record<string, unknown>;
  return o.kind === "mixed_shape" && typeof o.summary === "object";
}

/** Extract report from FastAPI 422 error text like `422: {"detail":{...}}`. */
export function parseMixedShapeFromApiError(
  message: string,
): MixedShapeReport | null {
  const jsonStart = message.indexOf("{");
  if (jsonStart < 0) return null;
  try {
    const body = JSON.parse(message.slice(jsonStart)) as { detail?: unknown };
    if (isMixedShapeReport(body.detail)) return body.detail;
    if (isMixedShapeReport(body)) return body;
  } catch {
    /* fall through */
  }
  return null;
}

/** Parse embedded JSON from pipeline node error_message. */
export function parseMixedShapeFromErrorMessage(
  text: string,
): MixedShapeReport | null {
  const markerIdx = text.indexOf(MARKER);
  if (markerIdx >= 0) {
    const jsonPart = text.slice(markerIdx + MARKER.length).trim();
    try {
      const parsed = JSON.parse(jsonPart) as unknown;
      if (isMixedShapeReport(parsed)) return parsed;
    } catch {
      /* fall through */
    }
  }
  return parseMixedShapeFromApiError(text);
}

export function parseMixedShapeError(
  input: string | unknown,
): MixedShapeReport | null {
  if (typeof input === "string") {
    return (
      parseMixedShapeFromErrorMessage(input) ??
      parseMixedShapeFromApiError(input)
    );
  }
  if (isMixedShapeReport(input)) return input;
  if (input && typeof input === "object" && "detail" in input) {
    const detail = (input as { detail: unknown }).detail;
    if (isMixedShapeReport(detail)) return detail;
  }
  return null;
}

export function formatMissPct(rate: number): string {
  return `${(rate * 100).toFixed(1)}%`;
}
