const controls = document.querySelector(".guide-controls");
const theme = document.querySelector("#guide-theme");
const root = document.documentElement;
const search = document.querySelector("#guide-search");
const results = document.querySelector("#guide-search-results");
const status = document.querySelector("#guide-search-status");
const normalize = value => value.toLocaleLowerCase("uk").replace(/[’ʼ‘']/g, "").replace(/\s+/g, " ").trim();
const passages = [...document.querySelectorAll(".guide-content > section[id] :is(h2,h3,h4,p,li,dt,dd,figcaption,tr)")].flatMap((element, index) => {
  if (element.querySelector("p, li, figure")) return [];
  const section = element.closest("section");
  const text = element.textContent.trim().replace(/\s+/g, " ");
  if (!text) return [];
  element.id ||= "guide-result-" + index;
  return [{ id: element.id, sectionId: section.id, title: section.querySelector("h2").textContent, text, normalized: normalize(text) }];
});

const embedded = new URLSearchParams(location.search).get("embedded") === "1";
if (embedded) {
  root.classList.add("guide-embedded");
  theme.hidden = true;
  document.querySelector('.guide-top-actions a')?.remove();
}

function applyTheme(dark) {
  root.dataset.theme = dark ? "dark" : "light";
  const action = dark ? "Увімкнути світлу тему" : "Увімкнути темну тему";
  theme.setAttribute("aria-label", action);
  theme.title = action;
  theme.firstElementChild.textContent = dark ? "☀︎" : "☾";
}

let savedTheme;
try { savedTheme = localStorage.getItem("order-guide-theme"); } catch {}
if (embedded) {
  const portalBody = window.parent.document.body;
  const syncTheme = () => applyTheme(portalBody.classList.contains("dark-theme"));
  syncTheme();
  new MutationObserver(syncTheme).observe(portalBody, { attributes: true, attributeFilter: ["class"] });
} else {
  applyTheme(savedTheme === "dark");
}
theme.addEventListener("click", () => {
  const dark = root.dataset.theme !== "dark";
  applyTheme(dark);
  try { localStorage.setItem("order-guide-theme", root.dataset.theme); } catch {}
});

search.addEventListener("input", () => {
  const query = normalize(search.value);
  const words = query.split(" ");
  const matches = query ? passages.filter(item => words.every(word => item.normalized.includes(word))) : [];
  matches.sort((a, b) => Number(b.normalized.includes(query)) - Number(a.normalized.includes(query)));
  const grouped = document.querySelector(".guide-toc .guide-controls")
    ? [...new Map([...matches].reverse().map(match => [match.sectionId, match])).values()].reverse()
    : matches;
  results.replaceChildren(...grouped.slice(0, 8).map(({ id, title, text }) => {
    const item = document.createElement("li");
    const link = document.createElement("a");
    link.href = "#" + id;
    link.textContent = title;
    const excerpt = document.createElement("div");
    const position = normalize(text).indexOf(words[0]);
    const start = Math.max(0, position - 45);
    excerpt.textContent = (start ? "…" : "") + text.slice(start, start + 160) + (text.length > start + 160 ? "…" : "");
    item.append(link, excerpt);
    return item;
  }));
  results.hidden = matches.length === 0;
  status.textContent = query ? (matches.length ? `Знайдено: ${grouped.length}${grouped.length > 8 ? ". Показано перші 8." : ""}` : "Нічого не знайдено. Спробуйте коротший запит.") : "";
});
controls.hidden = false;

const toc = document.querySelector(".guide-toc");
const wide = matchMedia("(min-width: 64rem)");
function updateToc() { toc.open = wide.matches; }
const sectionElements = [...document.querySelectorAll(".guide-content > section[id]")];
const tocLinks = [...toc.querySelectorAll("nav a")];
function markSection() {
  const readingLine = Math.min(160, window.innerHeight / 4);
  const page = document.documentElement;
  const atBottom = page.scrollHeight > page.clientHeight &&
    page.scrollHeight - page.clientHeight - window.scrollY <= 2;
  const current = atBottom ? sectionElements.at(-1) : sectionElements.find(section => {
    const bounds = section.getBoundingClientRect();
    return bounds.top <= readingLine && bounds.bottom > readingLine;
  });
  for (const link of tocLinks) {
    if (current && link.hash === "#" + current.id) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  }
}
let updatePending = false;
function scheduleSectionUpdate() {
  if (updatePending) return;
  updatePending = true;
  requestAnimationFrame(() => {
    updatePending = false;
    markSection();
  });
}
updateToc();
wide.addEventListener("change", updateToc);
scheduleSectionUpdate();
window.addEventListener("scroll", scheduleSectionUpdate, { passive: true });
window.addEventListener("resize", scheduleSectionUpdate);
window.addEventListener("hashchange", scheduleSectionUpdate);
toc.addEventListener("click", event => {
  if (!wide.matches && event.target.closest("a")) toc.open = false;
});
