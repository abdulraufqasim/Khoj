// The dark theme button. Streamlit can switch themes, but only from its own menu,
// which style.css hides. This button opens that menu, presses Light or Dark and
// closes it again. Streamlit then remembers the choice in this browser.
// We tested this with Streamlit 1.69.0.

const find = name => document.querySelector(`[data-testid="${name}"]`);
const wait = milliseconds => new Promise(done => setTimeout(done, milliseconds));

function isDark() {
  return getComputedStyle(document.querySelector(".stApp")).colorScheme === "dark";
}

async function switchTheme() {
  const wanted = "stMainMenuItem-theme-" + (isDark() ? "Light" : "Dark");
  document.body.classList.add("khoj-switching");      // keeps the menu invisible
  if (!find(wanted)) find("stMainMenuButton")?.click();
  for (let tries = 0; tries < 50 && !find(wanted); tries++) await wait(20);
  find(wanted)?.click();
  await wait(50);
  if (find(wanted)) find("stMainMenuButton").click();  // close the menu
  await wait(300);
  document.body.classList.remove("khoj-switching");
}

export default function ({ parentElement }) {
  const button = parentElement.querySelector("button");
  const showName = () => { button.textContent = isDark() ? "Light theme" : "Dark theme"; };
  showName();
  button.onclick = async () => {
    button.disabled = true;
    await switchTheme();
    button.disabled = false;
    button.focus();
  };
  // Streamlit changes the class of the app when the theme changes.
  const watcher = new MutationObserver(showName);
  watcher.observe(document.querySelector(".stApp"), { attributeFilter: ["class"] });
  return () => watcher.disconnect();
}
