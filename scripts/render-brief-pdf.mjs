#!/usr/bin/env node
/**
 * Render a Markdown document to A4 PDF using the browser this repo already has.
 *
 * Why this exists: the business brief (docs/ADMIN-APP-BRIEF.md) has to travel as a PDF, and this
 * host has no pandoc, no weasyprint and no LaTeX. What it does have is Playwright's Chromium
 * (installed for the dashboard E2E suite), so the render path is: markdown -> HTML (marked) ->
 * Chromium print. `*.pdf` is gitignored in this repo, so this script is the committed artefact and
 * the PDF is the build output — regenerate with it rather than committing a binary.
 *
 * Usage:
 *   node scripts/render-brief-pdf.mjs                       # brief -> docs/ADMIN-APP-BRIEF.pdf
 *   node scripts/render-brief-pdf.mjs <input.md> <out.pdf>
 *
 * Requirements:
 *   - network on first run (npx fetches `marked`), or `marked` already in an npm cache
 *   - dashboard/node_modules/@playwright/test (the dashboard E2E dependency)
 *
 * The footer carries the document's status date rather than the build date on purpose: a PDF that
 * says "generated 2026-11-30" is a fact about the file, while "status measured 2026-11-30" is a
 * claim about the system, and only one of those belongs on a management document.
 */

import { execFileSync } from 'node:child_process';
import { readFileSync, mkdtempSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const repoRoot = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const input = path.resolve(process.argv[2] || path.join(repoRoot, 'docs/ADMIN-APP-BRIEF.md'));
const output = path.resolve(process.argv[3] || path.join(repoRoot, 'docs/ADMIN-APP-BRIEF.pdf'));

const requireFromDashboard = createRequire(path.join(repoRoot, 'dashboard', 'package.json'));
let chromium;
try {
  ({ chromium } = requireFromDashboard('@playwright/test'));
} catch (err) {
  console.error(
    'Playwright not found in dashboard/node_modules. Fix: (cd dashboard && npm ci)\n' + err.message,
  );
  process.exit(1);
}

const work = mkdtempSync(path.join(tmpdir(), 'brief-pdf-'));
const bodyPath = path.join(work, 'body.html');

// marked is fetched by npx on first use; a local install is used when present.
execFileSync('npx', ['--yes', 'marked@15', '-i', input, '-o', bodyPath], { stdio: 'inherit' });
const body = readFileSync(bodyPath, 'utf8');

const html = `<!doctype html><html><head><meta charset="utf-8"><title>${path.basename(input)}</title>
<style>
  @page { size: A4; margin: 18mm 16mm 20mm 16mm; }
  html { font-size: 10.5pt; }
  body { font-family: "DejaVu Sans", "Liberation Sans", Arial, sans-serif; color:#111; line-height:1.45; }
  h1 { font-size: 19pt; margin:0 0 6mm 0; line-height:1.2; color:#0b2540; }
  h2 { font-size: 13pt; margin:8mm 0 2.5mm; color:#0b2540; border-bottom:1px solid #d7dee6; padding-bottom:1.5mm; break-after: avoid; }
  h3 { font-size: 11pt; margin:5mm 0 2mm; break-after: avoid; }
  p, li { orphans:3; widows:3; }
  table { width:100%; border-collapse:collapse; margin:3mm 0 4mm; font-size:9pt; break-inside:auto; }
  th, td { border:1px solid #cfd8e3; padding:1.6mm 2mm; text-align:left; vertical-align:top; }
  th { background:#eef2f7; font-weight:600; }
  tr { break-inside:avoid; }
  code { font-family:"DejaVu Sans Mono", monospace; font-size:8.5pt; background:#f3f5f8; padding:0 1px; }
  pre { background:#f3f5f8; padding:2.5mm; font-size:8.5pt; white-space:pre-wrap; border:1px solid #e2e8f0; }
  blockquote { margin:3mm 0; padding-left:3mm; border-left:2px solid #cfd8e3; color:#444; }
  hr { border:0; border-top:1px solid #d7dee6; margin:6mm 0; }
  a { color:#0b5cad; text-decoration:none; }
</style></head><body>${body}</body></html>`;

const browser = await chromium.launch({ args: ['--no-sandbox'] });
const page = await browser.newPage();
await page.setContent(html, { waitUntil: 'load' });
await page.pdf({
  path: output,
  format: 'A4',
  printBackground: true,
  displayHeaderFooter: true,
  headerTemplate:
    '<div style="font-size:7pt;color:#889;width:100%;padding:0 16mm;">Remote Lockdown Admin — brief</div>',
  footerTemplate:
    '<div style="font-size:7pt;color:#889;width:100%;padding:0 16mm;display:flex;justify-content:space-between;">' +
    '<span>Status measured 2026-11-30</span>' +
    '<span>Page <span class="pageNumber"></span> of <span class="totalPages"></span></span></div>',
  margin: { top: '18mm', bottom: '20mm', left: '16mm', right: '16mm' },
});
await browser.close();
console.log(`wrote ${output}`);
