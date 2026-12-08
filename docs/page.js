// The list of projects and the page's own texts (docs/ui/<code>.json).
const UI = ["en", "ko"];
const RTL = ["ar", "fa", "he", "ur"];
const VERSION = new URL(import.meta.url).search;   // the site workflow adds ?v=...
const KOREAN = "https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400..700&display=swap";
const ALMOST = 50;                            // strings to go
const ON_PURPOSE = 2;                         // English sentences that are likely meant to stay

const $ = (id) => document.getElementById(id);
const all = (what) => document.querySelectorAll(what);
const desktop = matchMedia("(min-width: 1024px)");
const phone = matchMedia("(max-width: 639px)");

const state = { lang: "es", tab: "almost", sort: "stars", first: 0, per: 7, open: null };
let data, rows = [], text = {}, english = {};

const num = (n) => n.toLocaleString(document.documentElement.lang);
const t = (key, values = {}) =>
  (text[key] ?? english[key] ?? key).replace(/\{(\w+)\}/g, (_, k) => values[k] ?? "");
const date = (day) =>
  new Date(day + "T00:00").toLocaleDateString(document.documentElement.lang, { dateStyle: "long" });
const moment = (when) => (when.includes("T")
  ? new Date(when).toLocaleString(document.documentElement.lang, { dateStyle: "long", timeStyle: "short" }) : date(when));

function node(tag, props = {}, ...children) {
  const el = Object.assign(document.createElement(tag), props);
  el.append(...children);
  return el;
}

function remember(key, value) {
  try {
    if (value === undefined) return localStorage.getItem(key);
    localStorage.setItem(key, value);
  } catch { return null; }
}

// ---------------------------------------------------------------- languages

function match(tag) {                         // "zh-TW" -> "zh-Hant", "ko-KR" -> "ko"
  const low = tag.toLowerCase();
  if (low.startsWith("zh")) return /hant|tw|hk|mo/.test(low) ? "zh-Hant" : "zh-Hans";
  if (low === "pt-br") return "pt-BR";
  const base = low.split("-")[0];
  return base === "no" ? "nb" : base in data.languages ? base : null;
}

function firstLanguage() {
  const asked = new URLSearchParams(location.search).get("lang");
  for (const tag of [asked, remember("lang"), ...navigator.languages]) {
    const code = tag && (tag in data.languages ? tag : match(tag));
    if (code) return code;
  }
  return "es";
}

function called(code) {                       // a language's name, in the language of the page
  const ui = document.documentElement.lang;
  if (ui === "en") return data.languages[code][0];
  return new Intl.DisplayNames([ui, "en"], { type: "language" }).of(code) ?? data.languages[code][0];
}

// ---------------------------------------------------------------- the list

function left(p, lang = state.lang) {         // how much of one project is left in a language
  const got = p.langs[lang];
  if (!got) return { kind: "none", left: p.total, same: 0 };
  const n = got[0] + got[1];
  return { kind: got[0] === 0 && n <= ON_PURPOSE ? "done" : n <= ALMOST ? "almost" : "more", left: n, same: got[1] };
}

function find() {
  const word = $("search").value.trim().toLowerCase();
  const found = { almost: [], more: [], none: [] };
  for (const p of data.projects) {
    if ($("pulls").checked && p.platform) continue;
    if (word && !(p.repo + " " + p.about).toLowerCase().includes(word)) continue;
    const l = left(p);
    found[l.kind]?.push({ p, l });
  }
  for (const list of Object.values(found))
    list.sort((a, b) => (state.sort === "fewest" ? a.l.left - b.l.left : 0) || b.p.stars - a.p.stars);
  return found;
}

function fit() {                              // as many rows as the window has room for
  if (phone.matches) return 6;
  if (!desktop.matches) return 8;
  return Math.max(4, Math.floor($("rows").clientHeight / 58));
}

function shorten(el) {                        // a long line ends on a whole word, where there are words
  if (el.scrollWidth <= el.clientWidth) return;
  const letters = [...el.textContent];
  let fits = 0;
  for (let over = letters.length; over - fits > 1;) {
    const n = (fits + over) >> 1;
    el.textContent = letters.slice(0, n).join("") + " …";
    if (el.scrollWidth <= el.clientWidth) fits = n;
    else over = n;
  }
  const line = letters.slice(0, fits).join("");
  const space = line.lastIndexOf(" ");
  el.textContent = (space > line.length - 12 ? line.slice(0, space) : line) + " …";
}

function row({ p, l }, i) {
  const [owner, name] = p.repo.split("/");
  const button = node("button", { type: "button", className: "app__row" },
    node("span", {},
      node("b", {}, name, node("em", { textContent: "  " + owner })),
      node("small", { textContent: p.about, dir: "auto" })),
    node("i", { textContent: num(l.left) }),
    node("i", { textContent: num(p.stars) }));
  button.addEventListener("click", () => show(i));
  return node("li", {}, button);
}

function show(i) {                            // the open project, beside the list (a phone: under its row)
  const at = rows[i];
  state.open = at?.p.repo ?? null;
  const items = [...$("list").children].filter((li) => li.firstChild.matches(".app__row"));
  items.forEach((li, k) => {
    if (k === i) li.firstChild.setAttribute("aria-current", "true");
    else li.firstChild.removeAttribute("aria-current");
  });
  const article = $("open");
  article.hidden = !at;
  if (!at) return;
  article.replaceChildren(...details(at.p, at.l));
  if (phone.matches) items[i].append(article);
  else $("pane").append(article);
  $("pane").scrollTop = 0;
}

function letter(l) {                          // what to write in the pull request, in English
  const name = data.languages[state.lang][0];
  const site = `[untranslated](${new URL("./", location.href).href}?lang=${state.lang})`;
  if (l.kind === "none") return `This adds a translation into ${name}. I found this project on ${site}.`;
  const were = !l.same ? "missing" : l.same === l.left ? "still in English" : "missing or still in English";
  return `This adds ${name} strings that were ${were}. I found them with ${site}.`;
}

function copier(l) {
  const button = node("button", { type: "button", className: "btn btn--secondary btn--sm", textContent: t("copy"), title: t("copy_hint") });
  button.addEventListener("click", async () => {
    await navigator.clipboard.writeText(letter(l));
    button.style.minWidth = button.offsetWidth + "px";
    button.textContent = t("copied");
    setTimeout(() => { button.textContent = t("copy"); }, 2000);
  });
  return button;
}

function onGitHub(p, path) {
  return `https://github.com/${p.repo}` + (path && "/blob/HEAD/" + path.split("/").map(encodeURIComponent).join("/"));
}

function line([text, key = ""], note = "") {  // one string to translate
  return node("li", {}, node("span", { textContent: text, lang: "en", dir: "ltr" }),
    key && node("code", { textContent: key, dir: "ltr" }), note && node("small", { textContent: note }));
}

async function lines(p, l, box) {             // the strings to translate, file by file
  const code = p.langs[state.lang] ? state.lang : "en";
  const got = await fetch(`strings/${p.repo}.json${VERSION}`);
  if (!got.ok) return;
  const { strings, langs } = await got.json();
  const title = node("h4", { textContent: t("strings") });
  box.append(title, ...langs[code].map(([path, missing, same]) => node("div", {},
    node("a", { href: onGitHub(p, path), textContent: path || p.repo, className: "mono" }),
    node("ul", {}, ...missing.map((i) => line(strings[i])), ...same.map((i) => line(strings[i], t("r_english")))))));
  const found = [...box.querySelectorAll("li")];
  if (l.left > found.length)
    title.append(node("small", { textContent: t("first", { n: num(found.length), total: num(l.left) }) }));
  const rest = desktop.matches ? [] : found.slice(5);
  for (const li of rest) li.hidden = true;
  if (rest.length) {
    const button = node("button", { type: "button", className: "btn btn--secondary btn--sm", textContent: t("show_all", { n: num(found.length) }) });
    button.addEventListener("click", () => {
      for (const li of rest) li.hidden = false;
      button.remove();
    });
    box.append(button);
  }
  box.hidden = false;
}

function details(p, l) {
  const url = onGitHub(p, "");
  const a = (href, label, className = "") => node("a", { href, textContent: label, className });
  const [owner, name] = p.repo.split("/");
  const count = node("div", { className: "open__count" },
    node("strong", { textContent: num(l.left) }),
    node("p", { textContent: t("to_go_in", { language: called(state.lang) }) }),
    node("span", {}, t("of_total", { total: num(p.total) })));
  if (l.same) count.lastChild.append(node("b", { textContent: t("still_english", { n: num(l.same) }) }));
  const meter = node("div", { className: "open__meter" }, node("i"), node("i"));
  meter.firstChild.style.flexGrow = Math.max(0, p.total - l.left);
  meter.lastChild.style.flexGrow = Math.min(p.total, l.left);
  count.append(meter);

  const facts = node("dl");
  const fact = (label, value) =>
    facts.append(node("div", {}, node("dt", { textContent: label }), node("dd", {}, value)));
  const where = p.platform === "Automatic" ? t("automatic") : p.platform;
  fact(t("send"), !where ? t("pull") : p.platform_url ? a(p.platform_url, where) : where);
  if (p.rules?.length) fact(t("mentions"), p.rules.map((rule) => t(rule)).join(", "));
  fact(t("changed"), date(p.pushed));

  const links = node("div", { className: "open__links" });
  const english = data.languages[state.lang][0].split(" ")[0];
  if (p.folder) links.append(a(onGitHub(p, p.folder), t("open_files"), "btn btn--primary btn--sm"));
  if (p.guide) links.append(a(onGitHub(p, p.guide), t("guide"), "btn btn--secondary btn--sm"));
  if (!p.platform) links.append(copier(l));

  const title = node("h3", {}, node("a", { href: url }, node("span", { textContent: owner + "/" }), name));
  const pulls = a(`${url}/pulls?q=${encodeURIComponent("is:pr is:open " + english)}`, t("prs"), "link");
  const about = node("p", { className: "open__about", textContent: p.about, dir: "auto" });
  const box = node("section", { className: "open__strings", hidden: true });
  lines(p, l, box).catch(console.error);
  return [node("header", {}, title, pulls, about), facts, count, box, links];
}

function draw() {
  const found = find();
  for (const button of $("tabs").children) {
    button.setAttribute("aria-pressed", button.dataset.tab === state.tab);
    button.querySelector("small").textContent = num(found[button.dataset.tab].length);
  }
  for (const button of $("sort").querySelectorAll("button"))
    button.setAttribute("aria-pressed", button.dataset.sort === state.sort);
  const list = found[state.tab];
  state.per = fit();
  state.first = Math.max(0, Math.min(state.first, Math.ceil(list.length / state.per) * state.per - state.per));
  rows = list.slice(state.first, state.first + state.per);
  if ($("pane") !== $("open").parentNode) $("pane").append($("open"));
  $("list").style.setProperty("--per", state.per);
  $("list").replaceChildren(...rows.map(row));
  for (const about of $("list").querySelectorAll("small")) shorten(about);
  $("note").hidden = rows.length > 0;
  $("note").textContent = t("empty");
  $("range").textContent = rows.length === 0 ? ""
    : t("range", { from: num(state.first + 1), to: num(state.first + rows.length), total: num(list.length) });
  $("previous").disabled = state.first === 0;
  $("next").disabled = state.first + state.per >= list.length;
  const kept = rows.findIndex(({ p }) => p.repo === state.open);
  show(kept < 0 ? 0 : kept);
}

function turn(to) { state.first = to; state.open = null; draw(); }

// ---------------------------------------------------------------- the page's texts

function firstUi() {                          // what the visitor reads
  const asked = new URLSearchParams(location.search).get("ui");
  for (const tag of [asked, remember("ui"), ...navigator.languages]) {
    const base = tag?.toLowerCase().split("-")[0];
    if (UI.includes(base)) return base;
  }
  return "en";
}

async function speak(ui) {                    // the page itself, in one of the languages it has been translated into
  text = ui === "en" ? english : await (await fetch(`ui/${ui}.json${VERSION}`)).json();
  const root = document.documentElement;
  root.lang = ui;
  root.dir = RTL.includes(ui) ? "rtl" : "ltr";
  if (ui === "ko" && !$("korean")) {
    document.head.append(node("link", { id: "korean", rel: "stylesheet", href: KOREAN }));
    for (const font of ["display", "text"])
      root.style.setProperty(`--font-${font}`, '"Host Grotesk", "Noto Sans KR", system-ui, sans-serif');
  }
  for (const el of all("[data-t]")) el.textContent = t(el.dataset.t);
  for (const el of all("[data-t-label]")) el.setAttribute("aria-label", t(el.dataset.tLabel));
  $("updated").textContent = t("updated", { n: num(data.projects.length), date: moment(data.updated) });
  $("projects-h").textContent = t("missing", { language: called(state.lang) });
  for (const button of $("lang").children) button.setAttribute("aria-pressed", button.dataset.say === ui);
  draw();
}

function choose(code) {                       // the language to translate into
  Object.assign(state, { lang: code, first: 0, open: null });
  remember("lang", code);
  $("language").value = code;
  $("projects-h").textContent = t("missing", { language: called(code) });
  for (const a of $("langs").querySelectorAll("a")) {
    if (a.dataset.lang === code) a.setAttribute("aria-current", "true");
    else a.removeAttribute("aria-current");
  }
  draw();
}

function pick(code) {
  history.replaceState(null, "", "?lang=" + code + location.hash);
  choose(code);
}

function toList() {
  location.hash = "";
  location.hash = "projects";
}

function languages() {
  const options = Object.entries(data.languages).sort((a, b) => a[1][0].localeCompare(b[1][0]));
  $("language").append(...options.map(([code, [name, own]]) =>
    node("option", { value: code, textContent: own === name ? name : `${name} · ${own}` })));
  const list = $("langs");
  for (const [code, [name, own]] of options) {
    if (list.querySelector(`[data-lang="${code}"]`)) continue;
    const a = node("a", { href: `?lang=${code}#projects` }, node("bdi", { lang: code, textContent: own }),
      node("span", { textContent: name }), node("i"));
    a.dataset.lang = code;
    list.append(node("li", {}, a));
  }
  const mine = firstLanguage();               // the visitor's own language first
  list.prepend(list.querySelector(`[data-lang="${mine}"]`).parentNode);
  for (const a of list.querySelectorAll("a")) {
    const n = data.projects.filter((p) => left(p, a.dataset.lang).kind === "almost").length;
    a.lastChild.textContent = num(n);
  }
  [...list.children].slice(12).forEach((li) => { li.firstChild.tabIndex = -1; });   // the rest are in the select
  return mine;
}

// ---------------------------------------------------------------- start

async function start() {
  [data, english] = await Promise.all(["data.json", "ui/en.json"].map(async (u) => {
    const got = await fetch(u + VERSION);
    if (!got.ok) throw new Error(u);
    return got.json();
  }));
  text = english;
  if (["#almost", "#more", "#none"].includes(location.hash)) state.tab = location.hash.slice(1);
  const mine = languages();
  $("language").addEventListener("change", (e) => pick(e.target.value));
  $("lang").addEventListener("click", (e) => {
    const { say: ui } = e.target.dataset;
    if (ui) { remember("ui", ui); speak(ui); }
  });
  $("tabs").addEventListener("click", (e) => {
    const button = e.target.closest("button");
    if (button) { state.tab = button.dataset.tab; turn(0); }
  });
  $("sort").addEventListener("click", (e) => {
    const button = e.target.closest("button");
    if (button) { state.sort = button.dataset.sort; turn(0); }
  });
  for (const id of ["search", "pulls"]) $(id).addEventListener("input", () => turn(0));
  $("previous").addEventListener("click", () => turn(state.first - state.per));
  $("next").addEventListener("click", () => turn(state.first + state.per));
  $("list").addEventListener("keydown", (e) => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    const buttons = [...$("list").querySelectorAll(".app__row")];
    const i = buttons.indexOf(e.target) + step;
    if (step && buttons.includes(e.target) && buttons[i]) { e.preventDefault(); buttons[i].focus(); show(i); }
  });
  document.addEventListener("click", (e) => {
    if (e.ctrlKey || e.metaKey || e.shiftKey) return;
    const a = e.target.closest("a[data-lang], a[data-tab]");
    if (!a) return;
    e.preventDefault();
    document.activeElement.blur();
    if (a.dataset.tab) { state.tab = a.dataset.tab; turn(0); } else pick(a.dataset.lang);
    toList();
  });
  const links = [...all(".nav__link[href^='#']")];      // the word of the section on screen
  const watch = new IntersectionObserver((seen) => {
    for (const { target, isIntersecting } of seen) {
      const link = links.find((a) => a.hash === "#" + target.id);
      if (isIntersecting) link?.setAttribute("aria-current", "location");
      else link?.removeAttribute("aria-current");
    }
  }, { rootMargin: "-45% 0px -54% 0px" });
  for (const section of all("main > section[id]")) watch.observe(section);
  choose(mine);
  await speak(firstUi());
  let was = fit();
  new ResizeObserver(() => { if (fit() !== was) { was = fit(); draw(); } }).observe($("rows"));
  phone.addEventListener("change", draw);
}

start().catch((error) => {
  console.error(error);
  $("note").textContent = english.failed ?? "The list did not load. Reload the page to try again.";
});
