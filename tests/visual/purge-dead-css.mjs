import { readFileSync, writeFileSync, readdirSync, statSync } from 'node:fs';
import { resolve } from 'node:path';

// Purge legacy CSS rules from app/globals.css.
//
// A selector is treated as DEAD only if EVERY class token it references is
// absent from:
//   a) DOM classes collected by tests/visual/css-coverage.mjs (all states),
//   b) quoted literals in app/**/*.tsx (className strings, template parts,
//      ternary branches, computed names),
//   c) known dynamic classes (is-active, has-image, photo-city, ...).
// Element/attribute-only selectors (section, blockquote, a, [data-x]) are
// never purged. Rules sharing a selector list with live selectors keep only
// the live ones.
//
// Usage: node tests/visual/purge-dead-css.mjs   (edits app/globals.css)

const ROOT = process.cwd();
const CSS_PATH = resolve(ROOT, 'app', 'globals.css');
const coverage = JSON.parse(
  readFileSync(resolve(ROOT, 'tests', 'visual', 'css-coverage.json'), 'utf8'),
);

// ---- live classes --------------------------------------------------------
const liveClasses = new Set(coverage.domClasses || []);

const srcFiles = [];
const walkDir = (dir) => {
  for (const name of readdirSync(dir)) {
    const p = resolve(dir, name);
    if (statSync(p).isDirectory()) walkDir(p);
    else if (/\.(tsx|ts)$/.test(name)) srcFiles.push(p);
  }
};
walkDir(resolve(ROOT, 'app'));

for (const file of srcFiles) {
  const text = readFileSync(file, 'utf8');
  // Every quoted token that can be a class name (covers className="...",
  // template parts, and ternary literals like "is-active").
  for (const m of text.matchAll(/(["'`])([A-Za-z][\w-]*)\1/g)) {
    liveClasses.add(m[2]);
  }
  // Static className="a b c" tokens
  for (const m of text.matchAll(/className="([^"]+)"/g)) {
    for (const t of m[1].split(/\s+/)) if (/^[A-Za-z][\w-]*$/.test(t)) liveClasses.add(t);
  }
  // Dynamic template first segments: className={`foo ${...}`}
  for (const m of text.matchAll(/className=\{`([^`]+)`\}/g)) {
    const first = m[1].split('${')[0];
    for (const t of first.split(/\s+/)) if (/^[A-Za-z][\w-]*$/.test(t)) liveClasses.add(t);
  }
}

for (const d of ['is-active', 'is-mobile-active', 'has-image', 'is-placeholder', 'from-right', 'has-selection']) {
  liveClasses.add(d);
}
for (const c of ['moscow', 'tokyo', 'belgrade', 'podgorica', 'sofia', 'paphos']) {
  liveClasses.add(`international-story-photo-${c}`);
}

// ---- parse CSS into a tree ----------------------------------------------
const css = readFileSync(CSS_PATH, 'utf8');
const nodes = []; // { head, open, close, children, parent, headStart }
{
  const stack = [];
  let segStart = 0;
  for (let i = 0; i < css.length; i++) {
    const ch = css[i];
    if (ch === '{') {
      const head = css.slice(segStart, i).trim();
      const node = {
        head,
        headStart: segStart,
        open: i,
        close: -1,
        children: [],
        parent: stack.length ? stack[stack.length - 1] : null,
      };
      if (node.parent) node.parent.children.push(node);
      else nodes.push(node);
      stack.push(node);
      segStart = i + 1;
    } else if (ch === '}') {
      const node = stack.pop();
      if (node) {
        node.close = i;
        segStart = i + 1;
      }
    }
  }
}

const isAtRule = (head) => head.startsWith('@');
const leafNodes = [];
const collectLeaves = (list) => {
  for (const node of list) {
    if (node.children.length === 0) leafNodes.push(node);
    else collectLeaves(node.children);
  }
};
collectLeaves(nodes);

const classTokens = (sel) => {
  const out = [];
  const re = /\.(-?[_a-zA-Z]+[_a-zA-Z0-9-]*)/g;
  let m;
  while ((m = re.exec(sel)) !== null) out.push(m[1]);
  return out;
};
const selectorIsDead = (sel) => {
  const tokens = classTokens(sel);
  if (tokens.length === 0) return false;
  return tokens.every((t) => !liveClasses.has(t));
};

// ---- determine edits -----------------------------------------------------
const edits = []; // {start, end, replacement}
let removedBlocks = 0;
let prunedSelectors = 0;
const removedHeads = [];

for (const node of leafNodes) {
  if (isAtRule(node.head)) continue; // @font-face etc.
  const sels = node.head
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
  if (sels.length === 0) continue;
  const deadSels = sels.filter(selectorIsDead);
  if (deadSels.length === 0) continue;
  if (deadSels.length === sels.length) {
    edits.push({ start: node.headStart, end: node.close + 1, replacement: '' });
    removedBlocks++;
    removedHeads.push(node.head);
  } else {
    const keep = sels.filter((s) => !selectorIsDead(s)).join(', ');
    edits.push({ start: node.headStart, end: node.open + 1, replacement: keep + ' {' });
    prunedSelectors += deadSels.length;
  }
}

edits.sort((a, b) => b.start - a.start);
let output = css;
for (const e of edits) {
  output = output.slice(0, e.start) + e.replacement + output.slice(e.end);
}

// ---- strip now-empty parent blocks (@media/@supports with no children) ----
{
  let changed = true;
  while (changed) {
    changed = false;
    const stack = [];
    let segStart = 0;
    const outTree = [];
    let text = output;
    const parse = (src) => {
      const top = [];
      const st = [];
      let seg = 0;
      for (let i = 0; i < src.length; i++) {
        const ch = src[i];
        if (ch === '{') {
          const node = { head: src.slice(seg, i).trim(), headStart: seg, open: i, close: -1, children: [] };
          if (st.length) st[st.length - 1].children.push(node);
          else top.push(node);
          st.push(node);
          seg = i + 1;
        } else if (ch === '}') {
          const node = st.pop();
          if (node) { node.close = i; seg = i + 1; }
        }
      }
      return top;
    };
    const removeEmpty = (list, src) => {
      const removals = [];
      const collect = (nodes) => {
        for (const n of nodes) {
          if (n.children.length) collect(n.children);
          const headIsAt = (n.head || '').trim().startsWith('@');
          const body = src.slice(n.open + 1, n.close).trim();
          if (n.children.length === 0 && headIsAt && body === '') {
            removals.push({ start: n.headStart, end: n.close + 1 });
          }
          if (n.children.length && body === '' && headIsAt) {
            removals.push({ start: n.headStart, end: n.close + 1 });
          }
        }
      };
      collect(list);
      return removals;
    };
    for (let pass = 0; pass < 3; pass++) {
      const tree = parse(text);
      const rem = removeEmpty(tree, text).sort((a, b) => b.start - a.start);
      if (rem.length === 0) break;
      for (const r of rem) text = text.slice(0, r.start) + text.slice(r.end);
      changed = true;
    }
    if (!changed) break;
    output = text;
    if (!changed) break;
  }
}

writeFileSync(CSS_PATH, output, 'utf8');

console.log(
  JSON.stringify(
    {
      liveClassCount: liveClasses.size,
      leafBlocks: leafNodes.filter((n) => !isAtRule(n.head)).length,
      removedBlocks,
      prunedSelectors,
      cssBytesBefore: css.length,
      cssBytesAfter: Buffer.byteLength(output, 'utf8'),
      removedHeadSample: removedHeads.slice(0, 12),
    },
    null,
    2,
  ),
);