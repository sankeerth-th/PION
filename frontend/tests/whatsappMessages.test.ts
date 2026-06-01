import assert from "node:assert/strict";

import { classifyProductMessage } from "../src/lib/productMessageClassifier";
import { STORE_PROFILES } from "../src/lib/storeProfiles";
import { buildWhatsAppVariationMessage, cleanVariationLabel } from "../src/lib/whatsappMessages";

assert.equal(STORE_PROFILES.memphis.address, "3090 Broad Ave, Memphis, TN 38112");
assert.equal(STORE_PROFILES.collierville.address, "325 S Byhalia Rd, Collierville, TN 38017");

assert.equal(cleanVariationLabel("0 0 DUTCH TREAT"), "Dutch Treat");
assert.equal(cleanVariationLabel("0 0 RAINBOW SHERBET"), "Rainbow Sherbet");
assert.equal(cleanVariationLabel("MTF"), "MTF");
assert.equal(cleanVariationLabel("THCA"), "THCA");
assert.equal(cleanVariationLabel("EDEN'S DELIGHT"), "Eden's Delight");

assert.equal(classifyProductMessage("Destroyer THCA Flower 7G").age_restricted, true);
assert.equal(classifyProductMessage("Squishy Toys").age_restricted, false);

const thcaMessage = buildWhatsAppVariationMessage({
  productGroup: "Destroyer THCA Flower 7G",
  variationLabels: ["0 0 DUTCH TREAT", "0 0 RAINBOW SHERBET", "MTF", "EDEN'S DELIGHT"],
  rowDescriptions: ["Destroyer THCA Flower 7G Dutch Treat"],
  store: STORE_PROFILES.collierville,
  messageType: "now_in_stock"
});

assert.match(thcaMessage.message, /21\+ only/);
assert.match(thcaMessage.message, /Flavors\/Strains available:/);
assert.doesNotMatch(thcaMessage.message, /from PO/i);
assert.doesNotMatch(thcaMessage.message, /invoice/i);
assert.doesNotMatch(thcaMessage.message, /extracted/i);
assert.doesNotMatch(thcaMessage.message, /\$/);
assert.doesNotMatch(thcaMessage.message, /discount/i);
for (const label of thcaMessage.cleanVariations) {
  assert.match(thcaMessage.message, new RegExp(label.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
}

const toyMessage = buildWhatsAppVariationMessage({
  productGroup: "Squishy Toys",
  variationLabels: ["ANIMAL SQUISHY", "FRUIT SQUISHY"],
  store: STORE_PROFILES.collierville,
  messageType: "new_arrival"
});

assert.doesNotMatch(toyMessage.message, /21\+ only/);
assert.match(toyMessage.message, /Fun new novelty toys/);

const vapeMessage = buildWhatsAppVariationMessage({
  productGroup: "Geek Bar 25K",
  variationLabels: ["BLUE RAZZ ICE"],
  store: STORE_PROFILES.memphis,
  messageType: "new_arrival"
});

assert.match(vapeMessage.message, /Flavors available:/);

const accessoryMessage = buildWhatsAppVariationMessage({
  productGroup: "iPhone USB-C Cables",
  variationLabels: ["3FT", "6FT", "TYPE-C"],
  store: STORE_PROFILES.memphis,
  messageType: "now_in_stock"
});

assert.match(accessoryMessage.message, /Options available:/);

console.log("WhatsApp message helper tests passed.");
