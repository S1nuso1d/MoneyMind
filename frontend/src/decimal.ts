export type DecimalValue = string | number | bigint;

type ParsedDecimal = { coefficient: bigint; scale: number };

function parseDecimal(value: DecimalValue): ParsedDecimal {
  if (!/^[+-]?\d+(?:\.\d+)?$/.test(raw)) {
  if (!/^[+-]?\d+(?:\\.\d+)?$/.test(raw)) {
    throw new Error(`Invalid decimal value: ${raw}`);
  }
  const negative = raw.startsWith("-");
  const unsigned = raw.replace(/^[+-]/, "");
  const [whole, fraction = ""] = unsigned.split(".");
  const digits = `${whole}${fraction}`.replace(/^0+(?=\d)/, "");
  const coefficient = BigInt(digits || "0") * (negative ? -1n : 1n);
  return normalize({ coefficient, scale: fraction.length });
}

function normalize(value: ParsedDecimal): ParsedDecimal {
  let { coefficient, scale } = value;
  while (scale > 0 && coefficient % 10n === 0n) {
    coefficient /= 10n;
    scale -= 1;
  }
  return { coefficient, scale };
}

function align(left: ParsedDecimal, right: ParsedDecimal): [bigint, bigint, number] {
  const scale = Math.max(left.scale, right.scale);
  return [
    left.coefficient * 10n ** BigInt(scale - left.scale),
    right.coefficient * 10n ** BigInt(scale - right.scale),
    scale,
  ];
}

function formatDecimal(value: ParsedDecimal): string {
  const normalized = normalize(value);
  const negative = normalized.coefficient < 0n;
  const digits = (negative ? -normalized.coefficient : normalized.coefficient)
    .toString()
    .padStart(normalized.scale + 1, "0");
  if (normalized.scale === 0) return `${negative ? "-" : ""}${digits}`;
  const split = digits.length - normalized.scale;
  return `${negative ? "-" : ""}${digits.slice(0, split)}.${digits.slice(split)}`;
}

export function decimalAdd(left: DecimalValue, right: DecimalValue): string {
  const [a, b, scale] = align(parseDecimal(left), parseDecimal(right));
  return formatDecimal({ coefficient: a + b, scale });
}

export function decimalSubtract(left: DecimalValue, right: DecimalValue): string {
  const [a, b, scale] = align(parseDecimal(left), parseDecimal(right));
  return formatDecimal({ coefficient: a - b, scale });
}

export function decimalCompare(left: DecimalValue, right: DecimalValue): number {
  const [a, b] = align(parseDecimal(left), parseDecimal(right));
  return a < b ? -1 : a > b ? 1 : 0;
}

export function decimalDivide(
  dividend: DecimalValue,
  divisor: DecimalValue,
  outputScale = 12,
): string {
  if (!Number.isInteger(outputScale) || outputScale < 0 || outputScale > 24) {
    throw new Error("Invalid decimal output scale.");
  }
  const left = parseDecimal(dividend);
  const right = parseDecimal(divisor);
  if (right.coefficient === 0n) throw new Error("Division by zero.");
  const numerator = left.coefficient * 10n ** BigInt(right.scale + outputScale);
  const denominator = right.coefficient * 10n ** BigInt(left.scale);
  const quotient = numerator / denominator;
  const remainder = numerator % denominator;
  const rounded = (remainder < 0n ? -remainder : remainder) * 2n >=
    (denominator < 0n ? -denominator : denominator)
    ? quotient + ((numerator < 0n) !== (denominator < 0n) ? -1n : 1n)
    : quotient;
  return formatDecimal({ coefficient: rounded, scale: outputScale });
}

export function decimalMultiply(left: DecimalValue, right: DecimalValue): string {
  const a = parseDecimal(left);
  const b = parseDecimal(right);
  return formatDecimal({
    coefficient: a.coefficient * b.coefficient,
    scale: a.scale + b.scale,
  });
}

export function decimalToNumber(value: DecimalValue): number {
  return Number(formatDecimal(parseDecimal(value)));
}

export function decimalPercent(part: DecimalValue, total: DecimalValue): string {
  if (decimalCompare(total, "0") <= 0) return "0";
  return decimalMultiply(decimalDivide(decimalMultiply(part, "100"), total, 4), "1");
}

export function formatMoney(value: DecimalValue, currency: string): string {
  const digits = new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
  }).resolvedOptions().maximumFractionDigits ?? 2;
  const rounded = decimalDivide(value, "1", digits);
  const parsed = parseDecimal(rounded);
  const negative = parsed.coefficient < 0n;
  const scaledCoefficient = parsed.coefficient * 10n ** BigInt(digits - parsed.scale);
  const absolute = negative ? -scaledCoefficient : scaledCoefficient;
  const fixed = absolute.toString().padStart(digits + 1, "0");
  const fraction = digits ? fixed.slice(-digits) : "";
  const locale = new Intl.NumberFormat("ru-RU", {
    style: "currency",
    currency,
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
  const integer = new Intl.NumberFormat("ru-RU", {
    useGrouping: true,
    maximumFractionDigits: 0,
  }).format(BigInt(whole || "0"));
  const parts = locale.formatToParts(negative ? -1 : 1);
  return parts.map((part) => {
    if (part.type === "integer") return integer;
    if (part.type === "fraction") return fraction;
    if (part.type === "decimal" && digits === 0) return "";
    if (part.type === "minusSign") return negative ? part.value : "";
    if (part.type === "plusSign") return "";
    return part.value;
  }).join("");
}
