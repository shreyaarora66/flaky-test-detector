// Test names come from other people's code, so they're only ever added as
// text (textContent), never as HTML.

const $ = (id) => document.getElementById(id);

function element(tag, text = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

function tile(label, value) {
  const box = document.createElement("div");
  box.append(element("dt", label), element("dd", value.toLocaleString("en")));
  return box;
}

function runStrip(recent) {
  const strip = element("div", "", "runs");
  const failed = recent.filter((run) => run.status === "failed").length;
  strip.setAttribute("role", "img");
  strip.setAttribute("aria-label", `${failed} of the last ${recent.length} runs failed`);
  for (const run of recent) {
    const slot = document.createElement("span");
    slot.dataset.tip = `${run.status} on ${run.commit.slice(0, 7)}`;
    slot.append(element("span", "", `run ${run.status}`));
    strip.append(slot);
  }
  return strip;
}

function row(test) {
  const tr = document.createElement("tr");
  const [name, ...group] = test.test.split("::").reverse();
  const title = element("td", name, "test");
  if (group.length) title.append(element("small", group.reverse().join("::")));
  const runs = document.createElement("td");
  runs.append(runStrip(test.recent));
  const percent = Math.round((100 * test.failures) / test.runs);
  tr.append(
    title,
    runs,
    element("td", `${test.flaky_commits} of ${test.checked_commits}`, "number"),
    element("td", `${test.failures} of ${test.runs} (${percent}%)`, "number"),
  );
  return tr;
}

function showTooltips() {
  const tip = $("tooltip");
  document.addEventListener("pointerover", (event) => {
    const slot = event.target.closest("[data-tip]");
    tip.hidden = !slot;
    if (!slot) return;
    tip.textContent = slot.dataset.tip;
    const mark = slot.getBoundingClientRect();
    const left = mark.left + mark.width / 2 - tip.offsetWidth / 2;
    tip.style.left = `${Math.max(4, Math.min(left, innerWidth - tip.offsetWidth - 4))}px`;
    tip.style.top = `${mark.top - tip.offsetHeight - 6}px`;
  });
  addEventListener("scroll", () => (tip.hidden = true), true);
}

async function main() {
  try {
    const response = await fetch("/summary");
    if (!response.ok) throw new Error(`The server answered ${response.status}`);
    const data = await response.json();
    $("totals").append(
      tile("Flaky tests", data.flaky_tests),
      tile("Tests tracked", data.tests),
      tile("CI runs", data.runs),
      tile("Commits", data.commits),
    );
    $("totals").hidden = false;
    if (!data.flaky.length) {
      $("message").textContent = data.runs ? "No flaky tests found." : "No test reports yet.";
      return;
    }
    $("rows").append(...data.flaky.map(row));
    $("message").hidden = data.flaky.length === data.flaky_tests;
    $("message").textContent = `Showing the worst ${data.flaky.length}.`;
    $("results").hidden = $("legend").hidden = false;
    showTooltips();
  } catch (error) {
    console.error(error);
    $("message").textContent = "Couldn't load the results. Try again in a minute.";
  }
}

main();
