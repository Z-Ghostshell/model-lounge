export type PayloadPrimitiveType = "string" | "number" | "boolean" | "null";

export interface PayloadFieldOption {
  path: string;
  key: string;
  value: string | number | boolean | null;
  valueType: PayloadPrimitiveType;
}

function primitiveType(value: unknown): PayloadPrimitiveType | null {
  if (value === null) return "null";
  if (typeof value === "string") return "string";
  if (typeof value === "number") return "number";
  if (typeof value === "boolean") return "boolean";
  return null;
}

export function flattenPayloadFields(
  payload: unknown,
  prefix: string[] = [],
): PayloadFieldOption[] {
  if (
    payload === null ||
    typeof payload !== "object" ||
    Array.isArray(payload)
  ) {
    return [];
  }

  const fields: PayloadFieldOption[] = [];
  for (const [key, value] of Object.entries(
    payload as Record<string, unknown>,
  )) {
    const parts = [...prefix, key];
    const path = `$.${parts.join(".")}`;
    const valueType = primitiveType(value);
    if (valueType !== null) {
      fields.push({
        path,
        key: parts.join("."),
        value: value as string | number | boolean | null,
        valueType,
      });
      continue;
    }
    if (typeof value === "object" && value !== null && !Array.isArray(value)) {
      fields.push(...flattenPayloadFields(value, parts));
    }
  }
  return fields.sort((a, b) => a.key.localeCompare(b.key));
}

export function formatSampleValue(value: unknown, maxLen = 48): string {
  if (value === null) return "null";
  if (typeof value === "string") {
    return value.length > maxLen ? `${value.slice(0, maxLen)}…` : value;
  }
  return String(value);
}
