export interface TopValueEntry {
  value: string;
  count: number;
}

export interface FeatureFieldStats {
  path?: string;
  dtype?: string;
  count?: number;
  null_rate?: number;
  present?: number;
  min?: number | null;
  max?: number | null;
  mean?: number | null;
  std?: number | null;
  p25?: number | null;
  p50?: number | null;
  p75?: number | null;
  zero_rate?: number | null;
  cardinality?: number;
  top1_share?: number | null;
  top_values?: TopValueEntry[];
  invalid_rate?: number | null;
  outlier_rate?: number | null;
  rare_category_rate?: number | null;
  is_constant?: boolean;
}

export interface FeatureStatsRow {
  name: string;
  path: string;
  dtype: string;
  count: number | null;
  present: number | null;
  missing: number | null;
  nullRate: number | null;
  min: number | null;
  max: number | null;
  mean: number | null;
  std: number | null;
  p25: number | null;
  p50: number | null;
  p75: number | null;
  zeroRate: number | null;
  cardinality: number | null;
  top1Share: number | null;
  topValues: TopValueEntry[];
  invalidRate: number | null;
  outlierRate: number | null;
  rareCategoryRate: number | null;
  isConstant: boolean | null;
}

export type FeatureStatsSortKey = "name" | "nullRate" | "missing";

export type StatsColumnId =
  | "feature"
  | "path"
  | "type"
  | "count"
  | "present"
  | "missing"
  | "nullPct"
  | "range"
  | "mean"
  | "std"
  | "p25"
  | "p50"
  | "p75"
  | "zeroPct"
  | "top1Share"
  | "cardinality"
  | "invalidPct"
  | "outlierPct"
  | "rarePct"
  | "constant"
  | "topValues";

export interface StatsColumnDef {
  id: StatsColumnId;
  label: string;
  extended?: boolean;
}

export const STATS_COLUMNS: StatsColumnDef[] = [
  { id: "feature", label: "Feature" },
  { id: "path", label: "Path" },
  { id: "type", label: "Type" },
  { id: "count", label: "Count" },
  { id: "present", label: "Present", extended: true },
  { id: "missing", label: "Missing" },
  { id: "nullPct", label: "Null %" },
  { id: "range", label: "Range" },
  { id: "mean", label: "Mean", extended: true },
  { id: "std", label: "Std", extended: true },
  { id: "p25", label: "P25", extended: true },
  { id: "p50", label: "P50" },
  { id: "p75", label: "P75", extended: true },
  { id: "zeroPct", label: "Zero %", extended: true },
  { id: "top1Share", label: "Top-1 %", extended: true },
  { id: "cardinality", label: "Cardinality", extended: true },
  { id: "invalidPct", label: "Invalid %", extended: true },
  { id: "outlierPct", label: "Outlier %", extended: true },
  { id: "rarePct", label: "Rare cat. %", extended: true },
  { id: "constant", label: "Constant", extended: true },
  { id: "topValues", label: "Top values" },
];

export const DEFAULT_VISIBLE_COLUMN_IDS: StatsColumnId[] = STATS_COLUMNS.filter(
  (c) => !c.extended,
).map((c) => c.id);

function asNumber(value: unknown): number | null {
  if (value === null || value === undefined) return null;
  if (typeof value === "number" && !Number.isNaN(value)) return value;
  return null;
}

function asBool(value: unknown): boolean | null {
  if (value === null || value === undefined) return null;
  if (typeof value === "boolean") return value;
  return null;
}

function asString(value: unknown): string {
  if (value === null || value === undefined) return "";
  return String(value);
}

function parseTopValues(raw: unknown): TopValueEntry[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .map((item) => {
      if (!item || typeof item !== "object") return null;
      const row = item as Record<string, unknown>;
      const count = asNumber(row.count);
      if (count === null) return null;
      return { value: asString(row.value), count };
    })
    .filter((x): x is TopValueEntry => x !== null);
}

export function missingCount(
  count: number | null,
  nullRate: number | null,
): number | null {
  if (count === null || nullRate === null) return null;
  return Math.round(count * nullRate);
}

export function presentCount(
  count: number | null,
  nullRate: number | null,
  explicitPresent: number | null,
): number | null {
  if (explicitPresent !== null) return explicitPresent;
  if (count === null || nullRate === null) return null;
  return Math.round(count * (1 - nullRate));
}

export function formatNullRate(nullRate: number | null): string {
  return formatRate(nullRate);
}

export function formatRate(rate: number | null): string {
  if (rate === null) return "—";
  return `${(rate * 100).toFixed(1)}%`;
}

export function formatNumber(value: number | null, digits = 4): string {
  if (value === null) return "—";
  if (Number.isInteger(value)) return String(value);
  return value.toFixed(digits).replace(/\.?0+$/, "");
}

export function formatRange(min: number | null, max: number | null): string {
  if (min === null && max === null) return "—";
  if (min !== null && max !== null)
    return `${formatNumber(min)} – ${formatNumber(max)}`;
  if (min !== null) return formatNumber(min);
  return formatNumber(max);
}

export function formatTopValues(entries: TopValueEntry[], limit = 3): string {
  if (entries.length === 0) return "—";
  const slice = entries.slice(0, limit);
  const text = slice.map((e) => `${e.value} (${e.count})`).join(", ");
  if (entries.length > limit) {
    return `${text}, +${entries.length - limit} more`;
  }
  return text;
}

export function formatConstant(isConstant: boolean | null): string {
  if (isConstant === null) return "—";
  return isConstant ? "Yes" : "No";
}

export function parseFeatureStatistics(
  stats: Record<string, unknown> | null | undefined,
): FeatureStatsRow[] {
  if (!stats) return [];
  return Object.entries(stats).map(([name, raw]) => {
    const field =
      raw && typeof raw === "object" ? (raw as FeatureFieldStats) : {};
    const count = asNumber(field.count);
    const nullRate = asNumber(field.null_rate);
    const explicitPresent = asNumber(field.present);
    return {
      name,
      path: field.path ?? "—",
      dtype: field.dtype ?? "any",
      count,
      present: presentCount(count, nullRate, explicitPresent),
      missing: missingCount(count, nullRate),
      nullRate,
      min: asNumber(field.min),
      max: asNumber(field.max),
      mean: asNumber(field.mean),
      std: asNumber(field.std),
      p25: asNumber(field.p25),
      p50: asNumber(field.p50),
      p75: asNumber(field.p75),
      zeroRate: asNumber(field.zero_rate),
      cardinality: asNumber(field.cardinality),
      top1Share: asNumber(field.top1_share),
      topValues: parseTopValues(field.top_values),
      invalidRate: asNumber(field.invalid_rate),
      outlierRate: asNumber(field.outlier_rate),
      rareCategoryRate: asNumber(field.rare_category_rate),
      isConstant: asBool(field.is_constant),
    };
  });
}

export function cellValue(
  row: FeatureStatsRow,
  columnId: StatsColumnId,
): string {
  switch (columnId) {
    case "feature":
      return row.name;
    case "path":
      return row.path;
    case "type":
      return row.dtype;
    case "count":
      return row.count !== null ? String(row.count) : "—";
    case "present":
      return row.present !== null ? String(row.present) : "—";
    case "missing":
      return row.missing !== null ? String(row.missing) : "—";
    case "nullPct":
      return formatNullRate(row.nullRate);
    case "range":
      return formatRange(row.min, row.max);
    case "mean":
      return formatNumber(row.mean);
    case "std":
      return formatNumber(row.std);
    case "p25":
      return formatNumber(row.p25);
    case "p50":
      return formatNumber(row.p50);
    case "p75":
      return formatNumber(row.p75);
    case "zeroPct":
      return formatRate(row.zeroRate);
    case "top1Share":
      return formatRate(row.top1Share);
    case "cardinality":
      return row.cardinality !== null ? String(row.cardinality) : "—";
    case "invalidPct":
      return formatRate(row.invalidRate);
    case "outlierPct":
      return formatRate(row.outlierRate);
    case "rarePct":
      return formatRate(row.rareCategoryRate);
    case "constant":
      return formatConstant(row.isConstant);
    case "topValues":
      return formatTopValues(row.topValues);
    default:
      return "—";
  }
}

export function computeStatsSummary(rows: FeatureStatsRow[]) {
  const withMissing = rows.filter(
    (r) => r.nullRate !== null && r.nullRate > 0,
  ).length;
  const fullyMissing = rows.filter(
    (r) => r.nullRate !== null && r.nullRate >= 1,
  ).length;
  const constantFeatures = rows.filter((r) => r.isConstant === true).length;
  return {
    featureCount: rows.length,
    withMissing,
    fullyMissing,
    constantFeatures,
  };
}

export function sortFeatureStatsRows(
  rows: FeatureStatsRow[],
  key: FeatureStatsSortKey,
  ascending: boolean,
): FeatureStatsRow[] {
  const dir = ascending ? 1 : -1;
  return [...rows].sort((a, b) => {
    if (key === "name") {
      return a.name.localeCompare(b.name) * dir;
    }
    if (key === "nullRate") {
      const av = a.nullRate ?? -1;
      const bv = b.nullRate ?? -1;
      return (av - bv) * dir;
    }
    const av = a.missing ?? -1;
    const bv = b.missing ?? -1;
    return (av - bv) * dir;
  });
}

export function rowHighlightClass(nullRate: number | null): string {
  if (nullRate === null) return "";
  if (nullRate >= 1) return "bg-red-50";
  if (nullRate > 0.2) return "bg-amber-50";
  return "";
}

export function columnSortKey(
  columnId: StatsColumnId,
): FeatureStatsSortKey | null {
  if (columnId === "feature") return "name";
  if (columnId === "missing") return "missing";
  if (columnId === "nullPct") return "nullRate";
  return null;
}
