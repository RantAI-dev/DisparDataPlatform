/**
 * Pengurai jawaban Jakpar AI, port `features/ai/generative-ui.tsx` v2: blok ```ui berisi JSON komponen
 * (`parseSegments`) dan markdown ala GFM (`renderMd`).
 *
 * `renderMd` menghasilkan HTML yang sama dengan v2 dan aman dipasang dengan `v-html`: SEMUA teks dari
 * LLM di-escape lebih dulu, lalu hanya tag tetap di bawah yang disisipkan. Satu-satunya atribut berisi
 * teks LLM adalah `href` tautan; di sini hanya http(s) atau jalur internal yang dipasang (`urlAman`),
 * sedangkan v2 memasang skema apa pun (termasuk `javascript:`).
 */
import { urlAman } from "../../shared/utils/html";

export type Tone = "sky" | "green" | "amber" | "red" | "purple" | "dim";

export interface Comp {
  type: string;
  text?: string;
  title?: string;
  tone?: Tone;
  items?: unknown[];
  columns?: string[];
  rows?: string[][];
  children?: Comp[];
  prompt?: string;
  options?: { label: string; value?: string }[];
  href?: string;
}

export type Segment =
  | { kind: "md"; text: string }
  | { kind: "ui"; comps: Comp[] }
  | { kind: "code"; text: string; lang?: string }
  | { kind: "uiPartial"; text: string };

const OPEN = "```ui";

export function parseSegments(content: string): Segment[] {
  const segs: Segment[] = [];
  let idx = 0;
  while (true) {
    const open = content.indexOf(OPEN, idx);
    if (open === -1) {
      const tail = content.slice(idx);
      if (tail) segs.push({ kind: "md", text: tail });
      break;
    }
    if (open > idx) segs.push({ kind: "md", text: content.slice(idx, open) });
    const afterOpen = open + OPEN.length;
    const close = content.indexOf("```", afterOpen);
    if (close === -1) {
      segs.push({ kind: "uiPartial", text: content.slice(afterOpen).replace(/^\s*\n?/, "") });
      break;
    }
    const inner = content.slice(afterOpen, close).replace(/^\s*\n?/, "").trim();
    try {
      const parsed = JSON.parse(inner);
      segs.push({ kind: "ui", comps: Array.isArray(parsed) ? parsed : [parsed] });
    } catch {
      segs.push({ kind: "code", text: inner });
    }
    idx = close + 3;
  }
  return segs;
}

function escapeHtml(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/** Kebalikan `escapeHtml`, untuk memeriksa URL tautan dalam bentuk aslinya. */
function unescapeHtml(s: string): string {
  return s.replace(/&(amp|lt|gt|quot|#39);/g, (_, e: string) => ({ amp: "&", lt: "<", gt: ">", quot: '"', "#39": "'" })[e]!);
}

function inlineMd(s: string): string {
  let out = escapeHtml(s);
  // Kode inline lebih dulu supaya isinya tidak ikut diproses.
  out = out.replace(/`([^`]+)`/g, (_, code) => `<code class="md-code">${code}</code>`);
  // Tautan [teks](url). `url` sudah ter-escape bersama seluruh teks, jadi dipasang apa adanya (v2 meng-escape
  // ulang sehingga `&` rusak). URL selain http(s)/jalur internal: tautan tanpa href (tampil sebagai teks).
  out = out.replace(
    /\[([^\]]+)\]\(([^)\s]+)\)/g,
    (_, text, url) =>
      urlAman(unescapeHtml(url))
        ? `<a class="md-link" href="${url}" target="_blank" rel="noopener noreferrer">${text}</a>`
        : `<a class="md-link" target="_blank" rel="noopener noreferrer">${text}</a>`,
  );
  // Tebal lalu miring (miring harus sesudah tebal supaya ** tidak termakan).
  out = out.replace(/\*\*([^*\n]+)\*\*/g, '<strong class="md-bold">$1</strong>');
  out = out.replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<em class="md-em">$2</em>');
  return out;
}

type Table = { head: string[]; rows: string[][] };

function parseTable(headerLine: string, sepLine: string, bodyLines: string[]): Table | null {
  // Buang pipa di kedua ujung lalu pecah. Memakai replace /^\|/ + /\|$/ supaya sel kosong di awal dan
  // akhir (dari `| a | b |`) tidak menggagalkan pemeriksaan baris pemisah.
  const stripSplit = (line: string) =>
    line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
  const sepCells = stripSplit(sepLine);
  if (!sepCells.every((c) => /^:?-{2,}:?$/.test(c))) return null;
  const head = stripSplit(headerLine);
  const rows = bodyLines.filter((l) => l.trim().startsWith("|")).map(stripSplit);
  return { head, rows };
}

function renderTable(t: Table): string {
  const headHtml = t.head
    .map((c) => `<th class="md-th">${inlineMd(c)}</th>`)
    .join("");
  const rowsHtml = t.rows
    .map(
      (r) =>
        `<tr class="md-tr">${r
          .map((c, i) => {
            const isNum = i > 0 && /^[\d.,\s%+\-]+$/.test(c) && c.length > 0;
            return `<td class="md-td ${isNum ? "md-td-num" : ""}">${inlineMd(c)}</td>`;
          })
          .join("")}</tr>`,
    )
    .join("");
  return `<div class="md-table-wrap fade-up"><table class="md-table"><thead><tr>${headHtml}</tr></thead><tbody>${rowsHtml}</tbody></table></div>`;
}

export function renderMd(text: string): string {
  const lines = text.replace(/\r/g, "").split("\n");
  const out: string[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i]!;

    if (!line.trim()) {
      i++;
      continue;
    }

    // ---- Blok kode berpagar ```lang ----
    const fence = /^```(\w*)\s*$/.exec(line);
    if (fence) {
      const lang = fence[1] || "";
      const body: string[] = [];
      i++;
      while (i < lines.length && !/^```\s*$/.test(lines[i]!)) {
        body.push(lines[i]!);
        i++;
      }
      i++; // skip closing fence
      const langLabel = lang
        ? `<span class="md-code-lang">${escapeHtml(lang)}</span>`
        : "";
      out.push(
        `<div class="code-block fade-up">${langLabel}<pre><code>${escapeHtml(
          body.join("\n"),
        )}</code></pre></div>`,
      );
      continue;
    }

    // ---- Tabel GFM ----
    if (
      line.trim().startsWith("|") &&
      i + 1 < lines.length &&
      /^\s*\|?[\s:|-]+\|?\s*$/.test(lines[i + 1]!)
    ) {
      const headerLine = line;
      const sepLine = lines[i + 1]!;
      const bodyLines: string[] = [];
      i += 2;
      while (i < lines.length && lines[i]!.trim().startsWith("|")) {
        bodyLines.push(lines[i]!);
        i++;
      }
      const tbl = parseTable(headerLine, sepLine, bodyLines);
      if (tbl) {
        out.push(renderTable(tbl));
      } else {
        // lanjut: perlakukan sebagai paragraf
        out.push(`<p>${inlineMd(headerLine)}</p>`);
      }
      continue;
    }

    // ---- Judul ----
    const h = /^(#{1,4})\s+(.*)$/.exec(line);
    if (h) {
      const lvl = h[1]!.length;
      const size =
        lvl === 1 ? "19px" : lvl === 2 ? "16px" : lvl === 3 ? "14.5px" : "14px";
      out.push(
        `<p class="md-h md-h${lvl}" style="font-size:${size};font-weight:600;margin:16px 0 8px;letter-spacing:-0.01em;line-height:1.3;">${inlineMd(h[2]!)}</p>`,
      );
      i++;
      continue;
    }

    // ---- Garis horizontal ----
    if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      out.push('<hr class="md-hr" />');
      i++;
      continue;
    }

    // ---- Kutipan ----
    if (/^\s*>\s?/.test(line)) {
      const body: string[] = [];
      while (i < lines.length && /^\s*>\s?/.test(lines[i]!)) {
        body.push(lines[i]!.replace(/^\s*>\s?/, ""));
        i++;
      }
      out.push(`<blockquote class="md-bq">${inlineMd(body.join(" "))}</blockquote>`);
      continue;
    }

    // ---- Daftar tak berurut ----
    if (/^\s*[-*]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i]!)) {
        items.push(lines[i]!.replace(/^\s*[-*]\s+/, ""));
        i++;
      }
      out.push(
        `<ul class="md-ul">${items.map((it) => `<li class="md-li">${inlineMd(it)}</li>`).join("")}</ul>`,
      );
      continue;
    }

    // ---- Daftar berurut ----
    if (/^\s*\d+\.\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i]!)) {
        items.push(lines[i]!.replace(/^\s*\d+\.\s+/, ""));
        i++;
      }
      out.push(
        `<ol class="md-ol">${items.map((it) => `<li class="md-li">${inlineMd(it)}</li>`).join("")}</ol>`,
      );
      continue;
    }

    // ---- Paragraf ----
    const para: string[] = [];
    while (
      i < lines.length &&
      lines[i]!.trim() &&
      !/^```/.test(lines[i]!) &&
      !/^(#{1,4})\s/.test(lines[i]!) &&
      !/^\s*[-*]\s+/.test(lines[i]!) &&
      !/^\s*\d+\.\s+/.test(lines[i]!) &&
      !/^\s*>\s?/.test(lines[i]!) &&
      !/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(lines[i]!) &&
      !(lines[i]!.trim().startsWith("|") && /^\s*\|?[\s:|-]+\|?\s*$/.test(lines[i + 1] || ""))
    ) {
      para.push(lines[i]!);
      i++;
    }
    if (para.length > 0) {
      out.push(`<p class="md-p">${inlineMd(para.join(" "))}</p>`);
    } else {
      i++;
    }
  }
  return out.join("");
}
