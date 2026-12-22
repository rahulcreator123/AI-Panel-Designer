import {
  DISCLAIMER,
  calculateLoadSummary,
  cableSchedule,
  generateBom,
} from './engineering';

export function csvCell(value) {
  let text = String(value ?? '');
  if (/^[\s]*[=+\-@]/.test(text)) text = `'${text}`;
  return `"${text.replace(/"/g, '""')}"`;
}

export function buildCsv(rows) {
  if (!Array.isArray(rows) || rows.some((row) => !Array.isArray(row))) {
    throw new Error('CSV rows must be an array of arrays.');
  }
  return `\uFEFF${rows.map((row) => row.map(csvCell).join(',')).join('\r\n')}\r\n`;
}

export function safeFileStem(value) {
  const stem = String(value ?? '')
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-zA-Z0-9._-]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60);
  return stem || 'panel-design';
}

export function buildDesignPayload(spec, validation, drawingGeneration, drawings, generatedAt = new Date().toISOString()) {
  return {
    generatedBy: 'PanelForge AI',
    generatedAt,
    deterministicAutomation: true,
    aiInference: false,
    engineeringDisclaimer: DISCLAIMER,
    specification: spec,
    drawingGeneration,
    inputValidity: validation.inputValidity,
    engineeringCompleteness: validation.engineeringCompleteness,
    engineeringReviewStatus: validation.engineeringReviewStatus,
    warnings: validation.warnings,
    drawings,
    bom: generateBom(spec),
    cableSchedule: cableSchedule(spec),
    loadSummary: calculateLoadSummary(spec),
  };
}
