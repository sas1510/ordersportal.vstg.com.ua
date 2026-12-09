import { extractAddressCoordinates } from "./addressCoordinates.js";

const regionPattern = /^(?:обл\.?\s+|region\s+)?(.+?)(?:\s+обл(?:асть)?\.?)?$/i;
const craneMarker = "ДОСТАВКА МАНІПУЛЯТОР: ПЕРЕВІРИТИ УМОВИ";
const addressFields = {
  district: /^(?:district\s+(.+)|(.+?)\s+(?:район|р-н)\.?)$/i,
  city: /^(?:м\.|с\.|смт\.?|селище|city)\s+(.+)$/i,
  street: /^(?:вул\.|пров\.|просп\.|street)\s+(.+)$/i,
  house: /^(?:буд\.|будинок(?:\s*№)?|building)\s*(.+)$/i,
  apartment: /^(?:кв\.|квартира|apartment)\s*(.+)$/i,
  entrance: /^(?:під['’]їзд|entrance)\s*(.+)$/i,
  floor: /^(?:поверх|floor)\s*(.+)$/i,
};

export function normalizeDeliveryAddressText(text) {
  return String(text || "").trim().replace(/\s+/g, " ").toLowerCase();
}

export function restoreCalculationAddress(calculation) {
  const lines = String(calculation?.deliveryAddresses || "").trim().split(/\r?\n/);
  const raw = lines[0];
  const isPickup = /^самовивіз$|^самовывоз$/i.test(raw);
  let text = isPickup ? "" : raw;
  let coordinates = null;
  let note = "";

  // The 1C report stores each address as text, followed by optional (coordinates) and a note.
  for (const match of text.matchAll(/\(([^()]*)\)/g)) {
    coordinates = extractAddressCoordinates({ Coordinates: match[1] });
    if (coordinates || match[1].trim() === ".") {
      note = text.slice(match.index + match[0].length).trim();
      text = text.slice(0, match.index).trim();
      break;
    }
  }

  // When there are no coordinates, 1C can append the marked note directly to the address.
  const inlineMarker = text.indexOf(craneMarker);
  if (inlineMarker >= 0) {
    note = text.slice(inlineMarker).trim();
    text = text.slice(0, inlineMarker).trim();
  }
  const noteHasMarker = note.startsWith(craneMarker);
  const markedLine = lines.slice(1).map(line => line.trim()).find(line => line.startsWith(craneMarker));
  const hasCraneMarker = noteHasMarker || Boolean(markedLine);
  if (noteHasMarker) note = note.slice(craneMarker.length).trim();
  if (markedLine) {
    const suffix = markedLine.slice(craneMarker.length).trim();
    if (suffix) note = [note, suffix].filter(Boolean).join("\n");
  }

  const fields = {};
  const unmarked = [];
  for (const part of text.split(",").map(value => value.trim()).filter(Boolean)) {
    const entry = Object.entries(addressFields).find(([, pattern]) => pattern.test(part));
    if (entry) {
      const [field, pattern] = entry;
      fields[field] = part.match(pattern).slice(1).find(Boolean);
    } else {
      unmarked.push(part);
    }
  }
  if (unmarked.length) fields.region = unmarked.shift().match(regionPattern)?.[1] || "";
  if (!fields.city && unmarked.length) fields.city = unmarked.shift();
  if (!fields.street && unmarked.length) fields.street = unmarked.shift();
  if (!fields.house && unmarked.length) fields.house = unmarked.shift();
  const streetAndHouse = fields.street?.match(/^(.+?)\s+(?:буд\.|будинок(?:\s*№)?|building)\s*(.+)$/i);
  if (streetAndHouse && !fields.house) {
    [, fields.street, fields.house] = streetAndHouse;
  }

  const recipient = calculation?.recipient || "";
  return {
    isPickup,
    text,
    lat: coordinates?.lat ?? null,
    lng: coordinates?.lng ?? null,
    note,
    ...(hasCraneMarker && { wantsCraneDelivery: true }),
    fullName: recipient === calculation?.dealer && !calculation?.recipientPhone ? "" : recipient,
    phone: calculation?.recipientPhone || "",
    extraInfo: calculation?.recipientAdditionalInfo || "",
    ...fields,
  };
}
