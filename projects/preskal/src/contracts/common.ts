export class ContractValidationError extends Error {
  constructor(message: string, public readonly path: string[] = []) {
    super(message);
    this.name = 'ContractValidationError';
  }
}

export type JsonPrimitive = string | number | boolean | null;
export interface JsonObject {
  [key: string]: JsonValue;
}

export interface JsonArray extends Array<JsonValue> {
  readonly __jsonArrayBrand?: never;
}
export type JsonValue = JsonPrimitive | JsonObject | JsonArray;
export type UnknownRecord = Record<string, unknown>;

export function isRecord(value: unknown): value is UnknownRecord {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function formatPath(path: string[]): string {
  return path.length > 0 ? ` at ${path.join('.')}` : '';
}

export function contractError(message: string, path: string[] = []): never {
  throw new ContractValidationError(`${message}${formatPath(path)}`, path);
}

export function readRecord(value: unknown, label: string, path: string[] = []): UnknownRecord {
  if (!isRecord(value)) {
    contractError(`${label} must be an object`, path);
  }

  return value;
}

export function readString(value: unknown, label: string, path: string[] = []): string {
  if (typeof value === 'number' || typeof value === 'boolean') {
    return String(value);
  }

  if (typeof value !== 'string') {
    contractError(`${label} must be a string`, path);
  }

  return value;
}

export function readNonEmptyString(value: unknown, label: string, path: string[] = []): string {
  const result = readString(value, label, path).trim();
  if (result.length === 0) {
    contractError(`${label} must not be empty`, path);
  }

  return result;
}

export function readOptionalString(value: unknown, label: string, path: string[] = []): string | null {
  if (value === undefined || value === null) {
    return null;
  }

  const result = readString(value, label, path).trim();
  return result.length > 0 ? result : null;
}

export function readBoolean(value: unknown, label: string, path: string[] = []): boolean {
  if (typeof value !== 'boolean') {
    contractError(`${label} must be a boolean`, path);
  }

  return value;
}

export function readNumber(value: unknown, label: string, path: string[] = []): number {
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) {
      contractError(`${label} must be a finite number`, path);
    }

    return value;
  }

  if (typeof value === 'string' && value.trim().length > 0) {
    const parsed = Number(value);
    if (Number.isFinite(parsed)) {
      return parsed;
    }
  }

  contractError(`${label} must be a finite number`, path);
}

export function readOptionalNumber(
  value: unknown,
  label: string,
  path: string[] = [],
): number | null {
  if (value === undefined || value === null || value === '') {
    return null;
  }

  return readNumber(value, label, path);
}

export function readEnumValue<const T extends readonly string[]>(
  value: unknown,
  label: string,
  allowed: T,
  path: string[] = [],
): T[number] {
  const candidate = readString(value, label, path).trim().toLowerCase();
  const match = allowed.find((item) => item.toLowerCase() === candidate);
  if (!match) {
    contractError(`${label} must be one of: ${allowed.join(', ')}`, path);
  }

  return match;
}
