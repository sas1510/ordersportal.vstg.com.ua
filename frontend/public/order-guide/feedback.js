const feedbackForm = document.querySelector("#guide-feedback-form");
const photoInput = feedbackForm.elements.photo;
const preview = document.querySelector("#guide-feedback-preview");
const previewImage = preview.querySelector("img");
const status = feedbackForm.querySelector('[role="status"]');
let previewUrl;

function clearPreview() {
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = undefined;
  previewImage.removeAttribute("src");
  preview.hidden = true;
}

photoInput.addEventListener("change", () => {
  clearPreview();
  status.textContent = "";
  const photo = photoInput.files[0];
  if (!photo) return;
  if (photo.size > 5 * 1024 * 1024 || !["image/jpeg", "image/png"].includes(photo.type)) {
    photoInput.value = "";
    status.textContent = "Прикріпіть одне зображення JPG або PNG до 5 МБ.";
    return;
  }
  previewUrl = URL.createObjectURL(photo);
  previewImage.src = previewUrl;
  preview.hidden = false;
});
preview.querySelector("button").addEventListener("click", () => {
  photoInput.value = "";
  clearPreview();
  photoInput.focus();
});
feedbackForm.addEventListener("reset", clearPreview);

feedbackForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const fields = new FormData(feedbackForm);
  const button = feedbackForm.querySelector('button[type="submit"]');
  const hasPhoto = Boolean(photoInput.files.length);
  button.disabled = true;
  status.textContent = "Надсилаємо відгук…";

  try {
    const response = await fetch("/api/order-guide/feedback/", {
      method: "POST",
      ...(hasPhoto ? { body: fields } : {
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ rating: Number(fields.get("rating")), comment: fields.get("comment") }),
      }),
    });
    if (response.status === 429) {
      status.textContent = "Спробуйте надіслати відгук пізніше.";
    } else if (response.status === 400) {
      status.textContent = (await response.json()).detail;
    } else if (response.status === 201 && (await response.json()).saved) {
      feedbackForm.reset();
      status.textContent = "Дякуємо! Ваш відгук збережено.";
    } else {
      throw new Error("Feedback was not saved");
    }
  } catch {
    status.textContent = "Не вдалося надіслати відгук. Спробуйте ще раз.";
  } finally {
    button.disabled = false;
  }
});
