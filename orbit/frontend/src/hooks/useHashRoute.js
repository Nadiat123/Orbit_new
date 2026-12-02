import { useEffect, useState } from "react";

// Minimal hash router: #/  ·  #/survey/<id>  ·  #/survey/<id>/data
// Hash routing means a page reload keeps you on the same survey and view.

function parse() {
  const parts = window.location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  if (parts[0] === "survey" && parts[1]) {
    return { name: "survey", id: parts[1], tab: parts[2] === "data" ? "data" : "map" };
  }
  return { name: "library" };
}

export function navigate(path) {
  window.location.hash = path;
}

export function useHashRoute() {
  const [route, setRoute] = useState(parse);
  useEffect(() => {
    const on = () => setRoute(parse());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}
