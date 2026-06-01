import { classifyProductMessage, type ProductMessageClassification } from "./productMessageClassifier";
import { STORE_PROFILES, type StoreProfile } from "./storeProfiles";

export type WhatsAppMessageType = "new_arrival" | "now_in_stock" | "back_in_stock" | "limited_stock";

export type BuildWhatsAppMessageInput = {
  productGroup: string;
  variationLabels: string[];
  rowDescriptions?: string[];
  store: StoreProfile;
  messageType: WhatsAppMessageType;
  includeAgeFooter?: boolean;
};

export type WhatsAppMessageResult = {
  message: string;
  productGroup: string;
  cleanVariations: string[];
  classification: ProductMessageClassification;
};

const upperTokens = new Set(["MTF", "THC", "THCA", "CBD", "USB", "XL", "LED"]);
const blockedCustomerWords = /\b(PO|invoice|extracted|analysis|internal)\b/i;

export const WHATSAPP_MESSAGE_TYPES: Array<{ value: WhatsAppMessageType; label: string }> = [
  { value: "new_arrival", label: "New Arrival" },
  { value: "now_in_stock", label: "Now In Stock" },
  { value: "back_in_stock", label: "Back In Stock" },
  { value: "limited_stock", label: "Limited Stock" }
];

export function cleanVariationLabels(labels: string[], productGroup = ""): string[] {
  const seen = new Set<string>();
  const cleaned: string[] = [];

  for (const label of labels) {
    const next = cleanVariationLabel(label, productGroup);
    if (!next) continue;
    const key = next.toLocaleLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    cleaned.push(next);
  }

  return cleaned;
}

export function cleanVariationLabel(label: string, productGroup = ""): string {
  let value = String(label || "")
    .replace(/\s+/g, " ")
    .trim();
  if (!value) return "";

  value = value.replace(/^(?:0+\s+){1,4}/, "");
  value = value.replace(/^(?:row|line|ln)?\s*#?\s*\d{1,3}\s*[-:.)]\s*/i, "");
  value = value.replace(/^(?:\d+\s+){1,3}(?=[A-Za-z][A-Za-z'])/, "");

  const groupTokens = tokenSet(productGroup);
  const tokens = value.split(/\s+/).filter((token) => {
    const normalized = normalizeToken(token);
    if (!normalized) return false;
    if (!groupTokens.has(normalized)) return true;
    return isMeaningfulOptionNumber(token);
  });

  value = tokens.join(" ").replace(/\s+/g, " ").trim();
  return titleCustomerText(value);
}

export function titleCustomerText(value: string): string {
  return String(value || "")
    .split(/\s+/)
    .map((word) => titleWord(word))
    .join(" ")
    .trim();
}

export function buildWhatsAppVariationMessage(input: BuildWhatsAppMessageInput): WhatsAppMessageResult {
  const productGroup = titleCustomerText(input.productGroup);
  const cleanVariations = cleanVariationLabels(input.variationLabels, productGroup);
  const classification = classifyProductMessage(productGroup, input.rowDescriptions ?? []);
  const includeAgeFooter = input.includeAgeFooter ?? classification.age_restricted;
  const headline = messageTypeLabel(input.messageType);
  const variationLines = cleanVariations.length > 0 ? cleanVariations.map((label) => `- ${label}`) : ["- Assorted options available"];

  const sections = [
    `*${headline} — ${productGroup}*`,
    "",
    `Available now at ${input.store.display_name}.`,
    "",
    ...categoryIntro(productGroup, classification),
    classification.variation_heading,
    ...variationLines,
    "",
    categoryClose(classification.product_category, input.messageType),
    "",
    input.store.footer
  ];

  if (includeAgeFooter) {
    sections.push("21+ only");
  }

  const message = sections.filter((line, index, lines) => line !== "" || lines[index - 1] !== "").join("\n").trim();
  return {
    message: sanitizeCustomerMessage(message),
    productGroup,
    cleanVariations,
    classification
  };
}

export function defaultStoreProfile(key: keyof typeof STORE_PROFILES): StoreProfile {
  return STORE_PROFILES[key];
}

function categoryIntro(productGroup: string, classification: ProductMessageClassification): string[] {
  if (classification.product_category === "thca_hemp_flower") {
    return ["Product:", productGroup, ""];
  }
  if (classification.product_category === "novelty_toys") {
    return ["Fun new novelty toys are here with assorted styles to choose from.", ""];
  }
  if (classification.product_category === "accessories_electronics") {
    return [];
  }
  if (classification.product_category === "general_novelty") {
    return [];
  }
  return [];
}

function categoryClose(category: ProductMessageClassification["product_category"], messageType: WhatsAppMessageType): string {
  if (category === "thca_hemp_flower") {
    return "Stop by and check them out while available.";
  }
  if (category === "vape_disposable") {
    return messageType === "new_arrival" ? "Fresh options are in stock now." : "Fresh options are available now.";
  }
  if (category === "novelty_toys") {
    return "Great for gift shelves, impulse buys, and fun add-ons.";
  }
  if (category === "accessories_electronics") {
    return "Useful everyday accessories are ready for pickup.";
  }
  if (category === "candy_snacks_drinks") {
    return "New snack options are available now.";
  }
  return "Fresh novelty picks are available now.";
}

function messageTypeLabel(type: WhatsAppMessageType): string {
  return WHATSAPP_MESSAGE_TYPES.find((option) => option.value === type)?.label ?? "Now In Stock";
}

function tokenSet(value: string): Set<string> {
  return new Set(
    String(value || "")
      .split(/\s+/)
      .map(normalizeToken)
      .filter(Boolean)
  );
}

function normalizeToken(value: string): string {
  return value.toLocaleLowerCase().replace(/[^a-z0-9]/g, "");
}

function isMeaningfulOptionNumber(value: string): boolean {
  return /\b\d+(?:ft|ct|k|g|mg|ml|oz|pk|pack)\b/i.test(value);
}

function titleWord(word: string): string {
  const clean = word.trim();
  const normalized = clean.toUpperCase().replace(/[^A-Z0-9]/g, "");
  if (upperTokens.has(normalized) || /^\d+(?:FT|CT|K|G|MG|ML|OZ|PK)$/.test(normalized)) {
    return normalized;
  }
  if (/^USB[-\s]?C$/i.test(clean)) return "USB-C";
  return clean
    .toLocaleLowerCase()
    .replace(/(^|[-/])([a-z])/g, (_, prefix: string, letter: string) => `${prefix}${letter.toLocaleUpperCase()}`)
    .replace(/'([a-z])/g, (_, letter: string) => `'${letter.toLocaleLowerCase()}`);
}

function sanitizeCustomerMessage(message: string): string {
  if (blockedCustomerWords.test(message)) {
    return message.replace(blockedCustomerWords, "").replace(/[ \t]{2,}/g, " ").trim();
  }
  return message;
}
