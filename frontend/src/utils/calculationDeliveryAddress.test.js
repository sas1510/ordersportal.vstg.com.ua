import assert from "node:assert/strict";
import { test } from "node:test";
import { restoreCalculationAddress } from "./calculationDeliveryAddress.js";

test("restores structured fields, coordinates, note and contact from a saved 1C client address", () => {
  const address = restoreCalculationAddress({
    deliveryAddresses: "Чернівецька, Чернівецький район, м. Чернівці, вул. Головна, буд. 20, кв. 4 (48,29,25,26) Вхід з двору",
    recipient: "Отримувач",
    recipientPhone: "+380500000000",
    recipientAdditionalInfo: "Зателефонувати",
  });
  assert.deepEqual(address, {
    isPickup: false,
    text: "Чернівецька, Чернівецький район, м. Чернівці, вул. Головна, буд. 20, кв. 4",
    lat: 48.29,
    lng: 25.26,
    note: "Вхід з двору",
    fullName: "Отримувач",
    phone: "+380500000000",
    extraInfo: "Зателефонувати",
    region: "Чернівецька",
    district: "Чернівецький",
    city: "Чернівці",
    street: "Головна",
    house: "20",
    apartment: "4",
  });
});

test("restores legacy address labels and an explicit pickup without creating a client address", () => {
  const address = restoreCalculationAddress({
    deliveryAddresses: "Чернівецька, Чернівецький район, Чернівці, Стасюка, будинок № 20 (.) Примітка",
  });
  assert.equal(address.city, "Чернівці");
  assert.equal(address.street, "Стасюка");
  assert.equal(address.house, "20");
  assert.equal(address.note, "Примітка");
  assert.equal(address.lat, null);
  assert.equal(restoreCalculationAddress({ deliveryAddresses: "Самовивіз" }).isPickup, true);
  assert.equal(restoreCalculationAddress({ deliveryAddresses: "Самовивіз" }).text, "");
});

test("restores the legacy crane checkbox separately from the saved note", () => {
  const address = restoreCalculationAddress({
    deliveryAddresses: "Чернівецька, Чернівецький район, м. Чернівці (48.29,25.26) Примітка\nДОСТАВКА МАНІПУЛЯТОР: ПЕРЕВІРИТИ УМОВИ",
  });
  assert.equal(address.note, "Примітка");
  assert.equal(address.wantsCraneDelivery, true);
});

test("keeps the text after an inline crane marker as the client note", () => {
  const text = "Чернівецька, Чернівецький район, м. Чернівці";
  for (const coordinates of ["", " (48.29,25.26)"]) {
    const address = restoreCalculationAddress({
      deliveryAddresses: `${text}${coordinates} ДОСТАВКА МАНІПУЛЯТОР: ПЕРЕВІРИТИ УМОВИ  «Вхід із двору»`,
    });
    assert.equal(address.text, text);
    assert.equal(address.note, "«Вхід із двору»");
    assert.equal(address.wantsCraneDelivery, true);
  }
});
