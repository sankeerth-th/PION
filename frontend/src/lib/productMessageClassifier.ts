export type ProductCategory =
  | "thca_hemp_flower"
  | "vape_disposable"
  | "novelty_toys"
  | "candy_snacks_drinks"
  | "accessories_electronics"
  | "general_novelty"
  | "unknown";

export type ProductMessageClassification = {
  product_category: ProductCategory;
  age_restricted: boolean;
  variation_heading: string;
  category_label: string;
  warnings: string[];
};

const ageRestrictedPattern = /\b(thca|thc|hemp|vape|tobacco|nicotine|cigar|wrap|blunt|pre[-\s]?roll|preroll|disposable)\b/i;

const categoryMatchers: Array<{
  category: ProductCategory;
  label: string;
  heading: string;
  pattern: RegExp;
}> = [
  {
    category: "thca_hemp_flower",
    label: "THCA / hemp",
    heading: "Flavors/Strains available:",
    pattern: /\b(thca|thc|hemp|flower|pre[-\s]?roll|preroll|blunt)\b/i
  },
  {
    category: "vape_disposable",
    label: "Vape / disposable",
    heading: "Flavors available:",
    pattern: /\b(vape|disposable|pod|kit|device|puffs?|15k|25k|50k|70k|raz|geek\s*bar|lost\s*mary|fogger)\b/i
  },
  {
    category: "novelty_toys",
    label: "Novelty toys",
    heading: "Styles available:",
    pattern: /\b(toys?|squishy|plush|slime|pop\s*it|fidget|kids?|fun|balls?|figures?)\b/i
  },
  {
    category: "candy_snacks_drinks",
    label: "Candy / snacks / drinks",
    heading: "Flavors available:",
    pattern: /\b(candy|gummies|chocolate|chips?|snacks?|drinks?|soda|juice|energy|gum)\b/i
  },
  {
    category: "accessories_electronics",
    label: "Accessories",
    heading: "Options available:",
    pattern: /\b(cables?|chargers?|usb|type\s*c|usb[-\s]?c|lightning|iphone|android|adapters?|earbuds?|speakers?)\b/i
  },
  {
    category: "general_novelty",
    label: "General novelty",
    heading: "Options available:",
    pattern: /\b(novelty|gifts?|assorted|display|keychain)\b/i
  }
];

export function classifyProductMessage(productGroup: string, rowDescriptions: string[] = []): ProductMessageClassification {
  const source = [productGroup, ...rowDescriptions].join(" ");
  const match = categoryMatchers.find((candidate) => candidate.pattern.test(source));
  const category = match?.category ?? "unknown";
  const ageRestricted = ageRestrictedPattern.test(source);

  if (match) {
    return {
      product_category: category,
      age_restricted: ageRestricted,
      variation_heading: match.heading,
      category_label: match.label,
      warnings: []
    };
  }

  return {
    product_category: "unknown",
    age_restricted: ageRestricted,
    variation_heading: "Variations available:",
    category_label: "Unknown",
    warnings: ["Product category is uncertain; using a neutral WhatsApp template."]
  };
}
