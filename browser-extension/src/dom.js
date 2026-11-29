// Kleiner DOM-Helfer. Setzt Texte ausschließlich über textContent, nie innerHTML:
// Servernamen und Beschreibungen sind Nutzereingaben und dürfen kein HTML einschleusen.

export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attrs)) {
    if (value === undefined || value === null || value === false) continue;
    if (name === "class") node.className = value;
    else if (name === "text") node.textContent = value;
    else if (name.startsWith("on") && typeof value === "function") node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, value === true ? "" : String(value));
  }
  for (const child of children.flat()) {
    if (child === undefined || child === null || child === false) continue;
    node.append(child);
  }
  return node;
}

export function clear(node) {
  node.replaceChildren();
}

// Berechtigungs-Muster für einen Server (Plan Aufgabe 6): origin + "/*".
export function permissionPattern(origin) {
  return `${origin}/*`;
}
