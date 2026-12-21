// Small checked decoders. Data from the server is `unknown` until one of these says what it is.

export class DecodeError extends Error {
  readonly path: string;

  constructor(path: string, expected: string) {
    super(`${path || "value"}: expected ${expected}`);
    this.name = "DecodeError";
    this.path = path;
  }
}

export type Decoder<T> = (value: unknown, path: string) => T;

export type Decoded<D> = D extends Decoder<infer T> ? T : never;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export const str: Decoder<string> = (value, path) => {
  if (typeof value !== "string") throw new DecodeError(path, "a string");
  return value;
};

export const int: Decoder<number> = (value, path) => {
  if (typeof value !== "number" || !Number.isInteger(value)) {
    throw new DecodeError(path, "an integer");
  }
  return value;
};

export const num: Decoder<number> = (value, path) => {
  if (typeof value !== "number" || !Number.isFinite(value)) throw new DecodeError(path, "a number");
  return value;
};

export const bool: Decoder<boolean> = (value, path) => {
  if (typeof value !== "boolean") throw new DecodeError(path, "a boolean");
  return value;
};

export function literal<const T extends readonly string[]>(...options: T): Decoder<T[number]> {
  return (value, path) => {
    if (typeof value !== "string" || !options.includes(value)) {
      throw new DecodeError(path, `one of ${options.join(", ")}`);
    }
    return value;
  };
}

export function nullable<T>(decoder: Decoder<T>): Decoder<T | null> {
  return (value, path) => (value === null || value === undefined ? null : decoder(value, path));
}

/** A field that older servers or fake servers may leave out, read as `fallback` when absent. */
export function withDefault<T>(decoder: Decoder<T>, fallback: T): Decoder<T> {
  return (value, path) => (value === undefined ? fallback : decoder(value, path));
}

export function array<T>(decoder: Decoder<T>): Decoder<T[]> {
  return (value, path) => {
    if (!Array.isArray(value)) throw new DecodeError(path, "a list");
    return value.map((item: unknown, i) => decoder(item, `${path}[${i}]`));
  };
}

/** A JSON object whose contents are kept as they are, such as an Excalidraw scene. */
export const jsonObject: Decoder<Record<string, unknown>> = (value, path) => {
  if (!isRecord(value)) throw new DecodeError(path, "an object");
  return value;
};

type Fields = Record<string, Decoder<unknown>>;
type FromFields<F extends Fields> = { [K in keyof F]: Decoded<F[K]> };

/** An object with these fields. Fields the server adds later are ignored. */
export function object<F extends Fields>(fields: F): Decoder<FromFields<F>> {
  return (value, path) => {
    if (!isRecord(value)) throw new DecodeError(path, "an object");
    const out: Record<string, unknown> = {};
    for (const [key, decoder] of Object.entries(fields)) {
      out[key] = decoder(value[key], path ? `${path}.${key}` : key);
    }
    return out as FromFields<F>;
  };
}

/** A union told apart by one string field, such as `kind` or `type`. */
export function tagged<M extends Record<string, Decoder<unknown>>>(
  tag: string,
  members: M,
): Decoder<Decoded<M[keyof M]>> {
  return (value, path) => {
    if (!isRecord(value)) throw new DecodeError(path, "an object");
    const name = value[tag];
    if (typeof name !== "string" || !Object.hasOwn(members, name)) {
      throw new DecodeError(
        path ? `${path}.${tag}` : tag,
        `one of ${Object.keys(members).join(", ")}`,
      );
    }
    const member = members[name];
    if (member === undefined) throw new DecodeError(path, "a known member");
    return member(value, path) as Decoded<M[keyof M]>;
  };
}

export function decode<T>(decoder: Decoder<T>, value: unknown): T {
  return decoder(value, "");
}
