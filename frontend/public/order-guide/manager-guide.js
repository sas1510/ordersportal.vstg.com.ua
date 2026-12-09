const introduction = document.querySelector("#dealer-instruction");
try {
  const response = await fetch("index.html");
  if (!response.ok) throw new Error("Unable to load dealer guide");
  const dealer = new DOMParser().parseFromString(await response.text(), "text/html");
  const sections = [...dealer.querySelectorAll(".guide-content > section[id]")];
  const topics = dealer.querySelectorAll(".guide-toc nav > .guide-topic");
  if (!sections.length || !topics.length) throw new Error("Dealer guide is empty");
  introduction.after(...sections);
  document.querySelector(".guide-toc nav").append(...topics);
  const target = document.getElementById(location.hash.slice(1));
  if (target && sections.some(section => section.contains(target))) target.scrollIntoView();
  await import("./feedback.js");
} catch {
  const message = document.createElement("p");
  message.textContent = "Дилерські кроки доступні за посиланням вище.";
  introduction.append(message);
}
await import("./guide.js?v=guide-search-26");
