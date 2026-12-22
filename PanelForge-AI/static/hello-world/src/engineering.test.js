import {
  threePhaseCurrent,
  singlePhaseCurrent,
  voltageDrop,
  cableProtectionCheck,
  parseRequirements,
  validateSpecification,
  calculateGaLayout,
  calculateSldLayout,
  makeSldSvg,
  makeGaSvg,
  generateBom,
  escapeXml,
} from './engineering';
import { buildCsv, buildDesignPayload, safeFileStem } from './export-utils';

describe('PanelForge engineering engine', () => {
  test('matches the original three-phase current formula', () => {
    expect(threePhaseCurrent(100, 415, 0.9).value).toBeCloseTo(154.58, 1);
  });

  test('matches the original single-phase current formula', () => {
    expect(singlePhaseCurrent(2.3, 230, 1).value).toBeCloseTo(10, 6);
  });

  test('calculates three-phase voltage drop', () => {
    const result = voltageDrop({
      currentA: 100,
      lengthM: 50,
      resistance: 0.5,
      reactance: 0.08,
      voltageV: 415,
      powerFactor: 0.9,
    });
    expect(result.value).toBeGreaterThan(0);
  });

  test('runs conservative cable protection screening', () => {
    const result = cableProtectionCheck({
      designCurrentA: 100,
      tabulatedCableA: 125,
      protectiveRatingA: 125,
      ambientFactor: 0.9,
      groupingFactor: 1,
      installationFactor: 1,
    });
    expect(result.status).toBe('FAIL');
  });

  test('rejects invalid power factor', () => {
    expect(() => threePhaseCurrent(100, 415, 1.2)).toThrow();
  });

  test('deterministically parses an electrical panel prompt', () => {
    const result = parseRequirements(
      'Draw a 630A MDB 415V 3-phase 50Hz panel, 2400 x 2200 x 800 mm, incomer 630A ACB, feeders: 250A, 160A, 63A x2'
    );
    expect(result.voltageV).toBe(415);
    expect(result.phaseCount).toBe(3);
    expect(result.dimensions.width).toBe(2400);
    expect(result.feeders).toHaveLength(4);
  });

  test('parses the 630 A regression design and requested MFM and RYB lamps', () => {
    const result = parseRequirements(
      'Draw a 630A EB MAIN LT DISTRIBUTION PANEL, 2400 x 2200 x 800 mm, 415V 3-phase 50Hz. Incomer: 630A ACB. MFM and RYB lamps. Feeders: 250A, 160A, 100A, 63A x2, 32A x3.'
    );
    expect(result.feeders).toHaveLength(8);
    expect(result.panelName).toBe('EB MAIN LT DISTRIBUTION PANEL');
    expect(result.accessories).toEqual([
      { type: 'MFM', quantity: 1 },
      { type: 'RYB_LAMPS', quantity: 1 },
    ]);
    expect(generateBom(result).find((item) => item.tag === 'MFM-01').quantity).toBe(1);
    expect(generateBom(result).find((item) => item.tag === 'HL-RYB').quantity).toBe(3);
  });

  test('parses all 20 feeders in the large-panel regression design', () => {
    const result = parseRequirements(
      'Draw a 3200A MAIN LT DISTRIBUTION PANEL, 8000 x 2400 x 1200 mm, 415V 3-phase 50Hz. Incomer: 3200A ACB. MFM and RYB lamps. Feeders: 630A x2, 400A x2, 250A x2, 160A x2, 100A x2, 63A x4, 32A x6.'
    );
    expect(result.feeders).toHaveLength(20);
    expect(result.dimensions).toEqual({ width: 8000, height: 2400, depth: 1200 });
    expect(result.incomerA).toBe(3200);
    expect(result.accessories.map((item) => item.type)).toEqual(['MFM', 'RYB_LAMPS']);
    const layout = calculateGaLayout(result);
    expect(layout.overflowFeeders).toHaveLength(0);
    const cells = layout.placedFeeders.map(({ column, row }) => `${column}:${row}`);
    expect(new Set(cells).size).toBe(layout.placedFeeders.length);
    expect(layout.placedFeeders.every(({ column, row }) =>
      column >= 0 && column < layout.feederColumns && row >= 0 && row < layout.feederRows
    )).toBe(true);
    expect(makeSldSvg(result)).toContain('FDR-20');
  });

  test.each([1, 5, 10, 50, 100])('supports %i repeated outgoing feeders', (count) => {
    const result = parseRequirements(`Design a 415V three phase MDB with ${count} outgoing feeders`);
    const layout = calculateSldLayout(result);
    expect(result.feeders).toHaveLength(count);
    expect(result.feeders[count - 1].tag).toBe(`FDR-${String(count).padStart(2, '0')}`);
    expect(layout.rowHeight).toBeGreaterThan(54);
    expect(layout.lastRowY + 27).toBeLessThan(layout.height);
    expect(makeSldSvg(result)).toContain(result.feeders[count - 1].tag);
    expect(makeGaSvg(result)).toContain(result.feeders[count - 1].tag);
  });

  test('keeps maximum-size diagrams within their calculated canvases', () => {
    const spec = parseRequirements('Design a 415V three phase MDB with 250 outgoing feeders');
    const sld = calculateSldLayout(spec);
    const ga = calculateGaLayout(spec);
    expect(sld.height).toBeGreaterThan(8192);
    expect(makeSldSvg(spec)).toContain('FDR-250');
    expect(ga.overflowFeeders).toHaveLength(spec.feeders.length - ga.capacity);
    expect(makeGaSvg(spec)).toContain('FDR-250');
  });

  test('reports diagram overflow instead of dropping feeder identities', () => {
    const spec = parseRequirements('Design a 3200A MDB 8000 x 2400 x 1200 mm, 415V 3-phase 50Hz, 100 outgoing feeders');
    const layout = calculateGaLayout(spec);
    const svg = makeGaSvg(spec);
    expect(layout.overflowFeeders.length).toBeGreaterThan(0);
    expect(layout.physicalPlacementStatus).toBe('not-verified');
    expect(svg).toContain('UNPLACED FEEDER REGISTER');
    expect(svg).toContain('FDR-100');
  });

  test('keeps input validity separate from missing engineering evidence', () => {
    const spec = parseRequirements('Design an MDB with 8 outgoing feeders');
    const validation = validateSpecification(spec);
    expect(validation.inputValidity.valid).toBe(true);
    expect(validation.engineeringCompleteness.status).toBe('incomplete');
    expect(validation.engineeringCompleteness.missingInformation).toContain('Enclosure width, height and depth');
    expect(validation.drawingGeneration.status).toBe('not-generated');
    expect(validation.engineeringReviewStatus).toBe('required');
  });

  test('warns when summed protective ratings exceed the incomer without calling them load current', () => {
    const result = validateSpecification({
      projectName: 'Test',
      panelName: 'MDB',
      category: 'MDB',
      phaseCount: 3,
      voltageV: 415,
      frequencyHz: 50,
      dimensions: { width: 2400, height: 2200, depth: 800 },
      incomerA: 320,
      incomerDevice: 'ACB',
      feeders: [{ tag: 'FDR-01', ratingA: 200 }, { tag: 'FDR-02', ratingA: 200 }],
    });
    expect(result.inputValidity.valid).toBe(true);
    expect(result.engineeringCompleteness.outgoingRatingTotalA).toBe(400);
    expect(result.warnings.join(' ')).toMatch(/400 A.*320 A.*not actual load currents/i);
  });

  test('flags unsupported requirements and keeps explicit TBD placeholders', () => {
    const result = parseRequirements(
      'Design MDB 415V 3-phase, 1000A busbar, 50kA short-circuit withstand, IP54, cable sizing TBD; feeders: 100A'
    );
    expect(result.requirementWarnings.some((warning) => warning.includes('busbar'))).toBe(true);
    expect(result.requirementWarnings.some((warning) => warning.includes('short-circuit'))).toBe(true);
    expect(result.requirementWarnings.some((warning) => warning.includes('IP54'))).toBe(true);
    expect(result.faultLevelKa).toBe(50);
  });

  test('handles invalid, incomplete, long-label and special-character inputs safely', () => {
    expect(() => parseRequirements('short')).toThrow();
    const spec = parseRequirements('Design an MDB with 1 outgoing feeder');
    spec.feeders[0].tag = `FDR <& ${'very-long-label-'.repeat(6)}`;
    expect(validateSpecification(spec).inputValidity.valid).toBe(false);
    const sld = makeSldSvg(spec);
    const ga = makeGaSvg(spec);
    expect(sld).toContain('FDR &lt;&amp;');
    expect(ga).toContain('FDR &lt;&amp;');
    expect(sld).toContain('width="');
    expect(ga).toContain('height="');
  });

  test('emits standalone, dimensioned SVG with embedded styles and no external resources', () => {
    const spec = parseRequirements(
      'Draw a 630A EB MAIN LT DISTRIBUTION PANEL, 2400 x 2200 x 800 mm, 415V 3-phase 50Hz. Incomer: 630A ACB. MFM and RYB lamps. Feeders: 250A, 160A, 100A, 63A x2, 32A x3.'
    );
    [makeSldSvg(spec), makeGaSvg(spec)].forEach((svg) => {
      const parsed = new DOMParser().parseFromString(svg, 'image/svg+xml');
      expect(parsed.querySelector('parsererror')).toBeNull();
      expect(parsed.documentElement.getAttribute('xmlns')).toBe('http://www.w3.org/2000/svg');
      expect(Number(parsed.documentElement.getAttribute('width'))).toBeGreaterThan(0);
      expect(Number(parsed.documentElement.getAttribute('height'))).toBeGreaterThan(0);
      expect(parsed.querySelector('style')).not.toBeNull();
      expect(parsed.querySelectorAll('rect, path, line, circle').length).toBeGreaterThan(0);
      expect(svg).not.toMatch(/<script|@import|https?:\/\/(?!www\.w3\.org)/i);
    });
  });

  test('generates tagged SLD, GA and BOM', () => {
    const spec = {
      projectName: 'Test',
      panelName: 'MDB',
      category: 'MDB',
      voltageV: 415,
      frequencyHz: 50,
      phaseCount: 3,
      dimensions: { width: 2400, height: 2200, depth: 800 },
      incomerA: 630,
      incomerDevice: 'ACB',
      feeders: [
        { tag: 'FDR-01', ratingA: 250, powerKw: 55 },
        { tag: 'FDR-02', ratingA: 160, powerKw: null },
      ],
    };
    expect(makeSldSvg(spec)).toContain('FDR-01');
    expect(makeGaSvg(spec)).toContain('PRELIMINARY');
    expect(generateBom(spec)).toHaveLength(5);
  });

  test('invalid and oversized prompts are rejected', () => {
    expect(() => parseRequirements('short')).toThrow();
    expect(() => parseRequirements('x'.repeat(10001))).toThrow();
  });

  test('escapes XML and report text from user-controlled values', () => {
    expect(escapeXml('<script>alert("x")</script>'))
      .toBe('&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;');
  });

  test('creates escaped, formula-safe UTF-8 CSV and safe filenames', () => {
    const csv = buildCsv([['Circuit', 'Description'], ['FDR-01', '=HYPERLINK("x")'], ['FDR-02', 'quoted "text"']]);
    expect(csv.charCodeAt(0)).toBe(0xfeff);
    expect(csv).toContain('"\'=HYPERLINK(""x"")"');
    expect(csv).toContain('"quoted ""text"""');
    expect(csv.match(/\r\n/g)).toHaveLength(3);
    expect(safeFileStem('Panel <& 630A')).toBe('Panel-630A');
    expect(safeFileStem('***')).toBe('panel-design');
  });

  test('exports a consistent design model without unrelated Jira context', () => {
    const spec = parseRequirements(
      'Draw a 630A EB MAIN LT DISTRIBUTION PANEL, 2400 x 2200 x 800 mm, 415V 3-phase 50Hz. Incomer: 630A ACB. MFM and RYB lamps. Feeders: 250A, 160A, 100A, 63A x2, 32A x3.'
    );
    const validation = validateSpecification(spec);
    const payload = buildDesignPayload(
      spec,
      validation,
      { status: 'success', errors: [] },
      { sldSvg: makeSldSvg(spec), gaSvg: makeGaSvg(spec) },
      '2026-12-22T00:00:00.000Z'
    );
    const decoded = JSON.parse(JSON.stringify(payload));
    expect(decoded.specification.feeders).toHaveLength(8);
    expect(decoded.bom.some((item) => item.item.includes('MFM'))).toBe(true);
    expect(decoded.bom.some((item) => item.item.includes('RYB'))).toBe(true);
    expect(decoded.drawingGeneration.status).toBe('success');
    expect(decoded.aiInference).toBe(false);
    expect(decoded.jiraContext).toBeUndefined();
  });
});
