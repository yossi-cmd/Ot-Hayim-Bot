const TEMPLATES = [
  { names: ["קאבר"], exportName: "cover", suffix: " קאבר" },
  { names: ["קאבר אינסטגרם"], exportName: "instagram", suffix: " קאבר אינסטגרם" },
];

const PROFILE_PAGE = "תמונות פרופיל וכתב יד";
const PROFILE_NAMES = ["פרופיל", "מסגרת פרופיל", "תמונת פרופיל"];
const HANDWRITING_NAMES = ["כתב יד", "מסגרת כתב יד", "תמונת כתב יד"];

let session = null;

figma.showUI(__html__, { width: 420, height: 260, title: "אות חיים" });

figma.ui.onmessage = async (msg) => {
  if (msg.type === "whoami") {
    figma.ui.postMessage({ type: "identity", fileKey: figma.fileKey || "" });
    return;
  }
  if (msg.type === "apply") {
    try {
      session = await prepareJob(msg.job, msg.images || {});
      figma.notify("התאימו את הפרופיל ל-250×250, חתכו את כתב היד, ואז לחצו ייצוא בפלאגין");
      figma.ui.postMessage({ type: "ready" });
    } catch (error) {
      figma.ui.postMessage({
        type: "error",
        message: error instanceof Error ? error.message : String(error),
      });
    }
    return;
  }
  if (msg.type === "export") {
    try {
      const exports = await exportSession(session);
      figma.ui.postMessage({ type: "exported", exports });
    } catch (error) {
      figma.ui.postMessage({
        type: "warning",
        message: error instanceof Error ? error.message : String(error),
      });
    }
  }
};

function assertExpectedFile(job) {
  const expected = String((job && job.fileKey) || "").trim();
  if (!expected) {
    return;
  }
  const actual = String(figma.fileKey || "").trim();
  // Figma Desktop sometimes leaves fileKey empty even on the right cloud file.
  if (!actual) {
    return;
  }
  if (actual !== expected) {
    throw new Error(
      "קובץ פיגמה שגוי. פתוח: " + actual + ". נדרש: " + expected + ". פתחו את קובץ התבנית של אות חיים."
    );
  }
}

async function prepareJob(job, images) {
  assertExpectedFile(job);
  const person = hebrewName(job.personName);
  const photo = asBytes(images.profile);
  const handwriting = asBytes(images.handwriting);
  if (!photo) {
    throw new Error("חסרה תמונת הפרופיל");
  }
  if (!handwriting) {
    throw new Error("חסרה תמונת כתב היד");
  }
  const font = await resolveFont(job.fontFamily, job.fontStyle);
  await figma.loadFontAsync(font);
  await removeGenerated(person);

  const covers = {};
  for (const templateInfo of TEMPLATES) {
    const template = await findTemplate(templateInfo.names);
    if (!template) {
      throw new Error("לא נמצאה תבנית: " + templateInfo.names.join(" / ") + ". " + (await nearbyNames()));
    }
    const cover = await duplicateTemplate(template, person + templateInfo.suffix);
    const title = findNamed(cover, "כותרת הקאבר");
    const picture = findNamed(cover, "תמונת הקאבר");
    if (!title || title.type !== "TEXT" || !picture) {
      throw new Error("בתבנית " + template.name + " חסרים כותרת הקאבר או תמונת הקאבר. מבנה: " + describeNode(template, 0));
    }
    await fitCoverImage(picture, photo);
    await fitTitle(title, font, person, cover);
    covers[templateInfo.exportName] = cover;
  }

  const portraits = await preparePortraits(person, photo, handwriting);
  return {
    cover: covers.cover,
    instagram: covers.instagram,
    profile: portraits.profile,
    handwriting: portraits.handwriting,
  };
}

async function preparePortraits(person, photo, handwriting) {
  const page = await findPage(PROFILE_PAGE);
  if (!page) {
    throw new Error("לא נמצא עמוד בשם " + PROFILE_PAGE);
  }
  if (figma.setCurrentPageAsync) {
    await figma.setCurrentPageAsync(page);
  } else {
    figma.currentPage = page;
  }
  const profileTemplate = findTemplateOnPage(page, PROFILE_NAMES);
  if (!profileTemplate) {
    const found = page.children.map((child) => child.name).slice(0, 40).join(", ");
    throw new Error("בעמוד " + PROFILE_PAGE + " חסרה מסגרת פרופיל. מה שיש בעמוד: " + (found || "ריק"));
  }
  const profile = profileTemplate.clone();
  profile.name = person + " פרופיל";
  profile.x = profileTemplate.x + profileTemplate.width + 80;
  profile.y = profileTemplate.y;
  await placeInSquare(profile, photo);

  const handwritingTemplate = findHandwritingFrame(page, profileTemplate);
  const hand = handwritingTemplate ? handwritingTemplate.clone() : figma.createFrame();
  hand.name = person + " כתב יד";
  if (handwritingTemplate) {
    hand.x = handwritingTemplate.x + handwritingTemplate.width + 80;
    hand.y = handwritingTemplate.y;
  } else {
    page.appendChild(hand);
    hand.x = profile.x;
    hand.y = profile.y + 330;
  }
  await placeFullImage(hand, handwriting);

  figma.viewport.scrollAndZoomIntoView([profile, hand]);
  return { profile, handwriting: hand };
}

async function exportSession(current) {
  if (!current) {
    throw new Error("עדיין אין תבנית מוכנה. הריצו את הפלאגין מחדש.");
  }
  assertLive(current.cover, "הקאבר");
  assertLive(current.instagram, "קאבר אינסטגרם");
  assertLive(current.profile, "הפרופיל");
  assertLive(current.handwriting, "כתב היד");
  const width = Math.round(current.profile.width);
  const height = Math.round(current.profile.height);
  if (Math.abs(width - 250) > 1 || Math.abs(height - 250) > 1) {
    throw new Error("מסגרת הפרופיל היא " + width + "×" + height + ". התאימו אותה ל-250×250 ואז לחצו ייצוא שוב.");
  }
  return [
    { name: "cover", bytes: await current.cover.exportAsync({ format: "PNG", constraint: { type: "SCALE", value: 2 } }) },
    { name: "instagram", bytes: await current.instagram.exportAsync({ format: "PNG", constraint: { type: "SCALE", value: 2 } }) },
    { name: "profile", bytes: await current.profile.exportAsync({ format: "PNG", constraint: { type: "SCALE", value: 1 } }) },
    { name: "handwriting", bytes: await current.handwriting.exportAsync({ format: "PNG", constraint: { type: "SCALE", value: 2 } }) },
  ];
}

function assertLive(node, label) {
  if (!node || node.removed) {
    throw new Error("המסגרת של " + label + " נמחקה. הריצו את הפלאגין מחדש.");
  }
}

function hebrewName(value) {
  return String(value || "").split(" - ")[0].trim();
}

async function duplicateTemplate(template, name) {
  const page = template.parent && template.parent.type === "PAGE" ? template.parent : figma.currentPage;
  if (page && page.type === "PAGE") {
    if (figma.setCurrentPageAsync) {
      await figma.setCurrentPageAsync(page);
    } else {
      figma.currentPage = page;
    }
  }
  const copy = template.clone();
  copy.name = name;
  copy.x = template.x;
  copy.y = template.y + template.height + 80;
  return copy;
}

async function removeGenerated(person) {
  const names = new Set([
    person + " קאבר",
    person + " קאבר אינסטגרם",
    person + " קאבר לאינסטגרם",
    person + " פרופיל",
    person + " כתב יד",
  ]);
  for (const page of figma.root.children) {
    if (page.type !== "PAGE") {
      continue;
    }
    await page.loadAsync();
    page.findAll((node) => names.has(node.name)).forEach((node) => node.remove());
  }
}

async function findTemplate(names) {
  for (const name of names) {
    const exact = await findFrame(name);
    if (exact) {
      return exact;
    }
  }
  return null;
}

async function findFrame(name) {
  for (const page of figma.root.children) {
    if (page.type !== "PAGE") {
      continue;
    }
    await page.loadAsync();
    const found = page.findOne(
      (node) => node.name === name && ["FRAME", "COMPONENT", "GROUP", "SECTION", "INSTANCE"].includes(node.type)
    );
    if (found) {
      return found;
    }
  }
  return null;
}

async function findPage(name) {
  for (const page of figma.root.children) {
    if (page.type === "PAGE" && page.name === name) {
      await page.loadAsync();
      return page;
    }
  }
  return null;
}

function containsNode(root, id) {
  if (!root || !("findOne" in root)) {
    return false;
  }
  return Boolean(root.findOne((node) => node.id === id));
}

function findHandwritingFrame(page, profileTemplate) {
  const exact = findTemplateOnPage(page, HANDWRITING_NAMES);
  if (exact && exact !== profileTemplate && !containsNode(profileTemplate, exact.id)) {
    return exact;
  }
  const loose = page.findAll(
    (node) =>
      node !== profileTemplate &&
      node.name.includes("כתב") &&
      ["FRAME", "COMPONENT", "GROUP", "SECTION", "INSTANCE", "RECTANGLE"].includes(node.type)
  );
  return loose.find((node) => !containsNode(profileTemplate, node.id)) || null;
}

function findTemplateOnPage(page, names) {
  const found = page.findAll(
    (node) => names.includes(node.name) && ["FRAME", "COMPONENT", "GROUP", "SECTION", "INSTANCE", "RECTANGLE"].includes(node.type)
  );
  found.sort((a, b) => {
    const aTop = a.parent === page ? 0 : 1;
    const bTop = b.parent === page ? 0 : 1;
    return aTop - bTop || a.name.length - b.name.length;
  });
  return found[0] || null;
}

function findNamed(root, name) {
  if (root.name === name) {
    return root;
  }
  if ("findOne" in root) {
    return root.findOne((node) => node.name === name);
  }
  return null;
}

function ensureImageLayer(frame) {
  const named =
    findNamed(frame, "תמונה") ||
    findNamed(frame, "תמונת פרופיל") ||
    findNamed(frame, "תמונת כתב יד") ||
    findNamed(frame, "תמונת הקאבר");
  if (named && named !== frame && "fills" in named) {
    return named;
  }
  if ("findOne" in frame) {
    const rect = frame.findOne((node) => node.type === "RECTANGLE");
    if (rect) {
      return rect;
    }
  }
  const rect = figma.createRectangle();
  rect.name = "תמונה";
  if ("appendChild" in frame) {
    frame.appendChild(rect);
    return rect;
  }
  return frame;
}

async function placeInSquare(frame, bytes) {
  frame.resize(250, 250);
  if ("clipsContent" in frame) {
    frame.clipsContent = true;
  }
  const layer = ensureImageLayer(frame);
  const image = figma.createImage(bytes);
  const size = await image.getSizeAsync();
  const aspect = size.width / Math.max(size.height, 1);
  const width = aspect >= 1 ? 250 * aspect : 250;
  const height = aspect >= 1 ? 250 : 250 / aspect;
  layer.resize(Math.max(width, 1), Math.max(height, 1));
  layer.x = (frame.width - layer.width) / 2;
  layer.y = (frame.height - layer.height) / 2;
  layer.fills = [{ type: "IMAGE", imageHash: image.hash, scaleMode: "FILL" }];
  if (layer.parent === frame && "insertChild" in frame) {
    frame.insertChild(0, layer);
  }
}

async function placeFullImage(frame, bytes) {
  if ("clipsContent" in frame) {
    frame.clipsContent = true;
  }
  const layer = ensureImageLayer(frame);
  const image = figma.createImage(bytes);
  const size = await image.getSizeAsync();
  const maxEdge = 1400;
  const scale = Math.min(1, maxEdge / Math.max(size.width, size.height, 1));
  const width = Math.max(1, Math.round(size.width * scale));
  const height = Math.max(1, Math.round(size.height * scale));
  frame.resize(width, height);
  layer.resize(width, height);
  layer.x = 0;
  layer.y = 0;
  layer.fills = [{ type: "IMAGE", imageHash: image.hash, scaleMode: "FILL" }];
}

async function fitCoverImage(node, bytes) {
  const image = figma.createImage(bytes);
  const size = await image.getSizeAsync();
  const slot = { x: node.x, y: node.y, w: node.width, h: node.height };
  const centerX = slot.x + slot.w / 2;
  const centerY = slot.y + slot.h / 2;
  const aspect = size.width / Math.max(size.height, 1);
  const slotAspect = slot.w / Math.max(slot.h, 1);
  let width = slot.w;
  let height = slot.h;
  if (aspect > slotAspect) {
    height = slot.w / aspect;
  } else {
    width = slot.h * aspect;
  }
  node.resize(Math.max(width, 1), Math.max(height, 1));
  node.x = centerX - node.width / 2;
  node.y = centerY - node.height / 2;
  node.fills = [{ type: "IMAGE", imageHash: image.hash, scaleMode: "FILL" }];
}

async function fitTitle(textNode, font, person, cover) {
  const originalSize = typeof textNode.fontSize === "number" ? textNode.fontSize : textNode.getRangeFontSize(0, 1);
  const centerX = textNode.x + textNode.width / 2;
  const centerY = textNode.y + textNode.height / 2;
  if (textNode.fontName !== figma.mixed) {
    try {
      await figma.loadFontAsync(textNode.fontName);
    } catch (error) {
      /* The template font may be missing on this machine. */
    }
  }
  textNode.fontName = font;
  textNode.characters = person;
  textNode.fontSize = originalSize;
  textNode.textAutoResize = "WIDTH_AND_HEIGHT";
  placeAtCenter(textNode, centerX, centerY);

  let size = originalSize;
  while (overflowsCover(textNode, cover) && size > 12) {
    size = Math.max(12, Math.round(size * 0.94));
    textNode.fontSize = size;
    placeAtCenter(textNode, centerX, centerY);
    if (size === 12) {
      break;
    }
  }
}

function placeAtCenter(node, centerX, centerY) {
  node.x = centerX - node.width / 2;
  node.y = centerY - node.height / 2;
}

function overflowsCover(node, cover) {
  const text = node.absoluteBoundingBox;
  const frame = cover.absoluteBoundingBox;
  if (!text || !frame) {
    return false;
  }
  const pad = 8;
  return (
    text.x < frame.x + pad ||
    text.y < frame.y + pad ||
    text.x + text.width > frame.x + frame.width - pad ||
    text.y + text.height > frame.y + frame.height - pad
  );
}

async function nearbyNames() {
  const names = [];
  for (const page of figma.root.children) {
    if (page.type !== "PAGE") {
      continue;
    }
    await page.loadAsync();
    for (const child of page.children) {
      if (child.name.includes("קאבר") || child.name.includes("תבנית")) {
        names.push(child.name);
      }
    }
  }
  return "מסגרות קרובות: " + names.slice(0, 30).join(", ");
}

function describeNode(node, depth) {
  let line = node.name + "/" + node.type;
  if ("children" in node && depth < 2) {
    const kids = node.children.slice(0, 12).map((child) => describeNode(child, depth + 1));
    if (kids.length) {
      line += " [" + kids.join(" ; ") + "]";
    }
  }
  return line;
}

async function resolveFont(family, style) {
  const available = await figma.listAvailableFontsAsync();
  const wantedFamily = (family || "").trim().toLowerCase();
  const wantedStyle = (style || "Regular").trim().toLowerCase();
  const exact = available.find(
    (font) =>
      font.fontName.family.toLowerCase() === wantedFamily &&
      font.fontName.style.toLowerCase() === wantedStyle
  );
  if (exact) {
    return exact.fontName;
  }
  const compact = wantedFamily.replace(/\s+/g, "");
  const loose = available.find((font) => {
    const name = font.fontName.family.toLowerCase().replace(/\s+/g, "");
    return name === compact || name.includes(compact) || compact.includes(name);
  });
  if (loose) {
    const same = available.find(
      (font) =>
        font.fontName.family === loose.fontName.family &&
        font.fontName.style.toLowerCase() === wantedStyle
    );
    return (same || loose).fontName;
  }
  throw new Error("הגופן לא זמין בפיגמה: " + family + " " + style);
}

function asBytes(value) {
  if (!value) {
    return null;
  }
  if (value instanceof Uint8Array) {
    return value;
  }
  if (Array.isArray(value)) {
    return new Uint8Array(value);
  }
  return new Uint8Array(Object.values(value));
}
