const $ = (s) => document.querySelector(s),
  $$ = (s) => Array.from(document.querySelectorAll(s));
$$("[data-open]").forEach(
  (b) =>
    (b.onclick = () => document.getElementById(b.dataset.open).showModal()),
);
$$(".close").forEach((b) => (b.onclick = () => b.closest("dialog").close()));
$$("[data-confirm]").forEach(
  (f) => (f.onsubmit = () => confirm(f.dataset.confirm)),
);
function tabs() {
  let active =
    $$("[data-tab]").find((b) => location.hash === "#" + b.dataset.tab) ||
    $("[data-tab]");
  if (!active) return;
  $$("[data-panel]").forEach((p) => (p.hidden = p.id !== active.dataset.tab));
  $$("[data-tab]").forEach((b) => b.classList.toggle("selected", b === active));
}
$$("[data-tab]").forEach(
  (b) =>
    (b.onclick = () => {
      history.replaceState(null, "", "#" + b.dataset.tab);
      tabs();
    }),
);
tabs();
if ($("#choose")) {
  const b = $("#branch"),
    s = $("#sem"),
    c = $("#course"),
    options = Array.from($("#list").content.children);
  const available = () => options.filter((o) => o.dataset.branch === b.value);
  function subjects() {
    c.replaceChildren(
      ...available()
        .filter((o) => o.dataset.sem === s.value)
        .map((o) => o.cloneNode(true)),
    );
  }
  function semesters() {
    const selected = available().find((o) => o.defaultSelected);
    s.replaceChildren(
      ...Array.from(
        new Set(available().map((o) => o.dataset.sem)),
        (v) => new Option(v, v, false, v === selected?.dataset.sem),
      ),
    );
    subjects();
  }
  semesters();
  b.onchange = semesters;
  s.onchange = subjects;
}
function update() {
  if (!$("#marks")) return;
  let n = $$(".mark").length,
    p = $$(".mark [value=yes]:checked").length,
    a = $$(".mark [value=no]:checked").length;
  $("#count").textContent =
    p + " present · " + a + " absent · " + (n - p - a) + " unmarked";
}
if ($("#marks")) {
  $("#marks").onchange = update;
  $("#all").onclick = () => {
    if ($(".mark [value=no]:checked") && !confirm("Replace absent marks too?"))
      return;
    $$(".mark [value=yes]").forEach((r) => (r.checked = true));
    update();
  };
  update();
}
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js");
addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  $("#install").hidden = false;
  $("#install").onclick = () => {
    e.prompt();
    $("#install").hidden = true;
  };
});
// Keep edits on the register attached to the date and subject shown on it.
if ($("#choose") && $("#marks")) {
  const initial = new URLSearchParams(new FormData($("#choose"))).toString();
  $("#choose").addEventListener("change", () => {
    const changed =
      initial !== new URLSearchParams(new FormData($("#choose"))).toString();
    $("#register").inert = changed;
    $("#reports").inert = changed;
    $("#choose button").textContent = changed
      ? "Load new roster"
      : "Load roster";
  });
}
