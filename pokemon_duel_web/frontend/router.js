export function parseRoute() {
  const hash = location.hash.replace(/^#/, "") || "/";
  if (hash.startsWith("/deck")) return "/deck";
  if (hash.startsWith("/play")) return "/play";
  return "/";
}

export function navigate(path) {
  location.hash = path;
}

export function onRouteChange(callback) {
  window.addEventListener("hashchange", () => callback(parseRoute()));
  callback(parseRoute());
}

export function setActiveNav(route) {
  document.querySelectorAll(".nav-links a").forEach((link) => {
    link.classList.toggle("active", link.dataset.route === route);
  });
}
