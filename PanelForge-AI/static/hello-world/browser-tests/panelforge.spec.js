const fs = require('fs/promises');
const path = require('path');
const { pathToFileURL } = require('url');
const { test, expect } = require('@playwright/test');

const CASE_A = 'Draw a 630A EB MAIN LT DISTRIBUTION PANEL, 2400 x 2200 x 800 mm, 415V 3-phase 50Hz. Incomer: 630A ACB. MFM and RYB lamps. Feeders: 250A, 160A, 100A, 63A x2, 32A x3.';
const CASE_B = 'Draw a 3200A MAIN LT DISTRIBUTION PANEL, 8000 x 2400 x 1200 mm, 415V 3-phase 50Hz. Incomer: 3200A ACB. MFM and RYB lamps. Feeders: 630A x2, 400A x2, 250A x2, 160A x2, 100A x2, 63A x4, 32A x6.';
const screenshotDirectory = process.env.PLAYWRIGHT_SCREENSHOTS_DIR || path.join(__dirname, '..', '.artifacts');

function parseCsv(text) {
  const rows = [];
  let row = [];
  let cell = '';
  let quoted = false;
  const source = text.replace(/^\uFEFF/, '');
  for (let index = 0; index < source.length; index += 1) {
    const character = source[index];
    if (character === '"' && quoted && source[index + 1] === '"') {
      cell += '"';
      index += 1;
    } else if (character === '"') {
      quoted = !quoted;
    } else if (character === ',' && !quoted) {
      row.push(cell);
      cell = '';
    } else if ((character === '\r' || character === '\n') && !quoted) {
      if (character === '\r' && source[index + 1] === '\n') index += 1;
      row.push(cell);
      if (row.some((value) => value !== '')) rows.push(row);
      row = [];
      cell = '';
    } else {
      cell += character;
    }
  }
  if (cell || row.length) {
    row.push(cell);
    if (row.some((value) => value !== '')) rows.push(row);
  }
  return rows;
}

async function generateDesign(page, prompt, expectedFeeders) {
  await page.locator('#requirements').fill(prompt);
  await page.getByRole('button', { name: 'Generate design' }).click();
  await expect(page.locator('.metric-card').first()).toContainText(String(expectedFeeders));
  await expect(page.getByRole('button', { name: 'Download SLD PNG' })).toBeEnabled();
  await expect(page.locator('.export-progress')).toHaveCount(0);
}

async function downloadFile(page, buttonName) {
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: buttonName }).click(),
  ]);
  const filePath = await download.path();
  expect(await download.failure()).toBeNull();
  const buffer = await fs.readFile(filePath);
  expect(buffer.length).toBeGreaterThan(8);
  return { filePath, buffer, filename: download.suggestedFilename() };
}

async function inspectSvgInIsolation(browser, svgText, filename) {
  const page = await browser.newPage({ viewport: { width: 1400, height: 1000 } });
  await page.setContent(svgText, { waitUntil: 'load' });
  const metrics = await page.locator('svg').evaluate((svg) => {
    const background = svg.querySelector('.background');
    const device = svg.querySelector('.device, .feeder-compartment');
    const box = svg.getBBox();
    return {
      namespace: svg.namespaceURI,
      width: Number(svg.getAttribute('width')),
      height: Number(svg.getAttribute('height')),
      hasStyle: Boolean(svg.querySelector('style')),
      backgroundFill: background && getComputedStyle(background).fill,
      deviceStroke: device && getComputedStyle(device).stroke,
      graphicCount: svg.querySelectorAll('rect, path, line, circle').length,
      renderedWidth: box.width,
      renderedHeight: box.height,
    };
  });
  expect(metrics.namespace).toBe('http://www.w3.org/2000/svg');
  expect(metrics.width).toBeGreaterThan(0);
  expect(metrics.height).toBeGreaterThan(0);
  expect(metrics.hasStyle).toBe(true);
  expect(metrics.backgroundFill).toBe('rgb(255, 255, 255)');
  expect(metrics.deviceStroke).not.toBe('none');
  expect(metrics.graphicCount).toBeGreaterThan(10);
  expect(metrics.renderedWidth).toBeGreaterThan(0);
  expect(metrics.renderedHeight).toBeGreaterThan(0);
  await page.screenshot({ path: path.join(screenshotDirectory, filename), fullPage: true });
  await page.close();
}

async function inspectPngInIsolation(browser, buffer) {
  expect(buffer.subarray(0, 8).equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]))).toBe(true);
  const dataUrl = `data:image/png;base64,${buffer.toString('base64')}`;
  const page = await browser.newPage();
  await page.setContent('<canvas id="drawing" width="48" height="48"></canvas>');
  const pixels = await page.evaluate(async (source) => {
    const image = new Image();
    image.src = source;
    await image.decode();
    const canvas = document.getElementById('drawing');
    const context = canvas.getContext('2d');
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    const data = context.getImageData(0, 0, canvas.width, canvas.height).data;
    let visible = 0;
    for (let index = 0; index < data.length; index += 4) {
      if (data[index] < 235 || data[index + 1] < 235 || data[index + 2] < 235) visible += 1;
    }
    return { width: image.naturalWidth, height: image.naturalHeight, visible };
  }, dataUrl);
  expect(pixels.width).toBeGreaterThan(0);
  expect(pixels.height).toBeGreaterThan(0);
  expect(pixels.visible).toBeGreaterThan(0);
  await page.close();
}

async function assertNoDiagramCollisions(page) {
  const result = await page.evaluate(() => {
    const boxes = (selector) => Array.from(document.querySelectorAll(selector)).map((element) => {
      const bounds = element.getBBox();
      return { x: bounds.x, y: bounds.y, right: bounds.x + bounds.width, bottom: bounds.y + bounds.height };
    });
    const overlaps = (first, second) =>
      first.x < second.right - 0.01 && first.right > second.x + 0.01 &&
      first.y < second.bottom - 0.01 && first.bottom > second.y + 0.01;
    const sld = document.querySelector('[aria-label^="Single Line Diagram drawing preview"] svg');
    const ga = document.querySelector('[aria-label^="General Arrangement drawing preview"] svg');
    const sldBoxes = Array.from(sld.querySelectorAll('rect.incoming, rect.device, rect.load'))
      .map((element) => {
        const box = element.getBBox();
        return { x: box.x, y: box.y, right: box.x + box.width, bottom: box.y + box.height };
      });
    const feederBoxes = boxes('[aria-label^="General Arrangement drawing preview"] .feeder-compartment');
    const viewBounds = (svg) => {
      const values = svg.getAttribute('viewBox').split(/\s+/).map(Number);
      return { width: values[2], height: values[3] };
    };
    const clippedGraphics = [sld, ga].flatMap((svg) => {
      const bounds = viewBounds(svg);
      return Array.from(svg.querySelectorAll('rect, path, line, circle, text')).filter((element) => {
        const box = element.getBBox();
        return box.x < -1 || box.y < -1 || box.x + box.width > bounds.width + 1 ||
          box.y + box.height > bounds.height + 1;
      }).map((element) => element.outerHTML.slice(0, 120));
    });
    const collisions = [];
    [sldBoxes, feederBoxes].forEach((items, group) => {
      for (let first = 0; first < items.length; first += 1) {
        for (let second = first + 1; second < items.length; second += 1) {
          if (overlaps(items[first], items[second])) collisions.push(`${group}:${first}/${second}`);
        }
      }
    });
    return {
      sldFeederCount: sld.querySelectorAll('g.feeder').length,
      gaFeederCount: ga.querySelectorAll('.feeder-compartment').length,
      collisions,
      clippedGraphics,
    };
  });
  expect(result.collisions).toEqual([]);
  expect(result.clippedGraphics).toEqual([]);
  return result;
}

test('renders both required designs, inspects layouts, and verifies every client-side export', async ({ page, browser, browserName }) => {
  await fs.mkdir(screenshotDirectory, { recursive: true });
  await page.setViewportSize({ width: 1600, height: 1200 });
  await page.addInitScript(() => {
    globalThis.__bridge = {
      callBridge: async (method) => {
        if (method === 'on' || method === 'onPublic') return { unsubscribe() {} };
        if (method === 'invoke') return { project: 'Test project', key: 'TEST-1' };
        return null;
      },
    };
  });
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Design preview' })).toBeVisible();
  await generateDesign(page, CASE_A, 8);
  const caseAMetrics = await assertNoDiagramCollisions(page);
  expect(caseAMetrics.sldFeederCount).toBe(8);
  expect(caseAMetrics.gaFeederCount).toBe(8);
  await page.screenshot({
    path: path.join(screenshotDirectory, `${browserName}-case-a.png`),
    fullPage: true,
  });

  await page.getByRole('button', { name: 'Zoom in Single Line Diagram' }).click();
  await expect(page.locator('.diagram-toolbar').first()).toContainText('125%');
  await page.getByRole('button', { name: 'Fit to view' }).first().click();
  await page.getByRole('button', { name: 'Reset' }).first().click();

  const sldSvg = await downloadFile(page, 'Download SLD SVG');
  const gaSvg = await downloadFile(page, 'Download GA SVG');
  const sldText = sldSvg.buffer.toString('utf8');
  const gaText = gaSvg.buffer.toString('utf8');
  expect(sldText).toContain('FDR-08');
  expect(sldText).toContain('MFM x1');
  expect(sldText).toContain('RYB x1 set');
  expect(gaText).toContain('2400 W x 2200 H x 800 D mm');
  expect(gaText).toContain('MFM x1');
  expect(gaText).toContain('RYB lamps x1');
  await inspectSvgInIsolation(browser, sldText, `${browserName}-sld-standalone.png`);
  await inspectSvgInIsolation(browser, gaText, `${browserName}-ga-standalone.png`);

  const sldPng = await downloadFile(page, 'Download SLD PNG');
  const gaPng = await downloadFile(page, 'Download GA PNG');
  await inspectPngInIsolation(browser, sldPng.buffer);
  await inspectPngInIsolation(browser, gaPng.buffer);

  const bomCsv = await downloadFile(page, 'Download BOM CSV');
  const cableCsv = await downloadFile(page, 'Download cable schedule CSV');
  const bomRows = parseCsv(bomCsv.buffer.toString('utf8'));
  const cableRows = parseCsv(cableCsv.buffer.toString('utf8'));
  expect(bomRows[0]).toEqual(['Tag', 'Item', 'Rating / size', 'Quantity', 'Verification status']);
  expect(bomRows).toHaveLength(14);
  expect(bomRows.some((row) => row[1].includes('MFM'))).toBe(true);
  expect(bomRows.find((row) => row[0] === 'HL-RYB')[3]).toBe('3');
  expect(cableRows[0]).toEqual(['Cable', 'Circuit', 'From', 'To', 'Cores', 'Cross section', 'Length']);
  expect(cableRows).toHaveLength(9);
  expect(cableRows[1][4]).toBe('TBD');

  const designJson = await downloadFile(page, 'Download design JSON');
  const design = JSON.parse(designJson.buffer.toString('utf8'));
  expect(design.specification.feeders).toHaveLength(8);
  expect(design.bom.some((item) => item.item.includes('MFM'))).toBe(true);
  expect(design.drawingGeneration.status).toBe('success');
  expect(design.engineeringCompleteness.status).toBe('incomplete');
  expect(design.engineeringReviewStatus).toBe('required');
  expect(design.jiraContext).toBeUndefined();

  const report = await downloadFile(page, 'Download engineering report PDF');
  const reportText = report.buffer.toString('latin1');
  await fs.copyFile(report.filePath, path.join(screenshotDirectory, `${browserName}-engineering-report.pdf`));
  expect(reportText.startsWith('%PDF-')).toBe(true);
  expect((reportText.match(/\/Type\s*\/Page\b/g) || []).length).toBe(7);
  ['Bill of Materials', 'Feeder load summary', 'Cable Schedule', 'Validation and engineering limitations']
    .forEach((section) => expect(reportText).toContain(section));

  await generateDesign(page, CASE_B, 20);
  const caseBMetrics = await assertNoDiagramCollisions(page);
  expect(caseBMetrics.sldFeederCount).toBe(20);
  expect(caseBMetrics.gaFeederCount).toBe(20);
  await expect(page.locator('[aria-label^="General Arrangement drawing preview"] svg'))
    .toContainText('8000 W x 2400 H x 1200 D mm');
  await page.screenshot({
    path: path.join(screenshotDirectory, `${browserName}-case-b.png`),
    fullPage: true,
  });

  for (const count of [1, 5, 10, 50, 100]) {
    await generateDesign(page, `Design a 415V three phase MDB with ${count} outgoing feeders`, count);
    const diagram = page.locator('[aria-label^="Single Line Diagram drawing preview"] svg');
    await expect(diagram).toContainText(`FDR-${String(count).padStart(2, '0')}`);
    await assertNoDiagramCollisions(page);
    if (count === 100) {
      await page.getByRole('button', { name: 'Fit to view' }).first().click();
      const frame = page.locator('.svg-frame').first();
      await expect.poll(() => frame.evaluate((element) => {
        const drawing = element.querySelector('svg');
        return drawing.getBoundingClientRect().height - element.clientHeight;
      })).toBeLessThanOrEqual(1);
      await page.getByRole('button', { name: 'Reset' }).first().click();
    }
  }

  await generateDesign(page, 'Design an MDB with 1 outgoing feeder', 1);
  await page.locator('#requirements').fill('short');
  await page.getByRole('button', { name: 'Generate design' }).click();
  await expect(page.getByRole('alert').first()).toContainText('at least 10 characters');

  await generateDesign(page, 'Design an MDB with 1 outgoing feeder', 1);
  await page.getByLabel('Panel name').fill('MDB <special & long label>');
  await page.getByLabel('Feeder 1 tag').fill('FDR-<A&B>');
  await expect(page.locator('[aria-label^="Single Line Diagram drawing preview"] svg')).toContainText('FDR-<A&B>');
  await page.getByRole('button', { name: 'Validation', exact: true }).click();
  await expect(page.getByRole('main')).toContainText('Engineering completeness: incomplete');
  await expect(page.getByRole('main')).toContainText('Engineering review status: required');

  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole('button', { name: 'Design workspace' }).click();
  await expect(page.getByRole('button', { name: 'Download GA SVG' })).toBeVisible();
  await page.screenshot({
    path: path.join(screenshotDirectory, `${browserName}-mobile.png`),
    fullPage: true,
  });
});

test('supports the full-page workspace without Jira issue context', async ({ page }) => {
  await page.addInitScript(() => {
    globalThis.__bridge = {
      callBridge: async (method) => {
        if (method === 'on' || method === 'onPublic') return { unsubscribe() {} };
        if (method === 'invoke') return null;
        return null;
      },
    };
  });
  await page.goto('/');
  await expect(page.getByText('Full-page design workspace')).toBeVisible();
  await generateDesign(page, CASE_A, 8);
  await expect(page.getByRole('heading', { name: 'Design preview' })).toBeVisible();

  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: 'Download SLD SVG' }).click(),
  ]);
  const file = await download.path();
  expect(await download.failure()).toBeNull();
  expect((await fs.readFile(file)).length).toBeGreaterThan(100);
});
