(function (root) {
"use strict";

// One explicit JSON object per display, separate from the original
// plain text. All length limits count UTF-16 code units, including whitespace.
function parseDisplay(source) {
  if (typeof source !== "string" || source.length > 8192) return null;
  let data;
  try {
    data = JSON.parse(source);
  } catch {
    return null;
  }
  if (!data || Array.isArray(data) || data.version !== 1) return null;

  const fields = (...names) => Object.keys(data).length === names.length + 2 &&
    names.every(name => Object.hasOwn(data, name));
  const text = (value, max) => typeof value === "string" &&
    value.length <= max && value.trim().length > 0;
  const vector = (values, max) => Array.isArray(values) && values.length > 0 &&
    values.length <= max && values.every(value => text(value, 256));

  switch (data.type) {
    case "Text":
      if (fields("text") && text(data.text, 2048)) return data;
      break;
    case "List":
      if (fields("items") && vector(data.items, 20)) return data;
      break;
    case "Table":
      if (fields("columns", "rows") && vector(data.columns, 6) &&
          Array.isArray(data.rows) && data.rows.length > 0 && data.rows.length <= 20 &&
          data.rows.every(row => vector(row, 6) && row.length === data.columns.length)) {
        return data;
      }
      break;
  }
  return null;
}

function renderDisplay(container, source, plainText) {
  const data = parseDisplay(source);
  if (!data || data.type === "Text") {
    container.textContent = data ? data.text : plainText;
    return;
  }

  function append(parent, tag, value) {
    const child = container.ownerDocument.createElement(tag);
    if (value !== undefined) child.textContent = value;
    parent.appendChild(child);
    return child;
  }

  const root = container.ownerDocument.createElement(data.type === "List" ? "ul" : "table");
  if (data.type === "List") {
    for (const item of data.items) append(root, "li", item);
  } else {
    const header = append(append(root, "thead"), "tr");
    for (const title of data.columns) append(header, "th", title);
    const body = append(root, "tbody");
    for (const row of data.rows) {
      const line = append(body, "tr");
      for (const cell of row) append(line, "td", cell);
    }
  }
  container.replaceChildren(root);
}

// Only a separately supplied typed object is accepted from a canonical row.
// Ordinary answer text and prior client state are never interpreted as UI.
function canonicalSource(value) {
  if (value === null || typeof value !== "object" || Array.isArray(value)) return null;
  try {
    const source = JSON.stringify(value);
    return parseDisplay(source) ? source : null;
  } catch {
    return null;
  }
}

function mountDisclosure(body, source) {
  if (!parseDisplay(source)) return;
  const doc = body.ownerDocument;
  const details = doc.createElement("details");
  details.className = "msg-readonly-display";
  const heading = doc.createElement("summary");
  heading.textContent = "结构化视图";
  const panel = doc.createElement("div");
  panel.className = "readonly-display-content";
  renderDisplay(panel, source, "");
  // Keep the real message body separate and intact for selection, copy and reply.
  details.append(heading, panel);
  body.after(details);
}

const api = { parseDisplay, renderDisplay, canonicalSource, mountDisclosure };
if (typeof module !== "undefined" && module.exports) module.exports = api;
else root.FenverReadonlyDisplay = api;
})(globalThis);
