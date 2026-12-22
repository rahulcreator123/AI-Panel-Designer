import React, { useEffect, useMemo, useRef, useState } from 'react';
import { events, invoke } from '@forge/bridge';
import { jsPDF } from 'jspdf';
import autoTable from 'jspdf-autotable';
import './App.css';
import {
  DISCLAIMER,
  parseRequirements,
  validateSpecification,
  calculateGaLayout,
  calculateLoadSummary,
  generateBom,
  makeSldSvg,
  makeGaSvg,
  cableSchedule,
  voltageDrop,
} from './engineering';
import {
  buildCsv,
  buildDesignPayload,
  safeFileStem,
} from './export-utils';

const EXAMPLE_PROMPT =
  'Draw a 630A EB MAIN LT DISTRIBUTION PANEL, 2400 x 2200 x 800 mm, 415V 3-phase 50Hz. Incomer: 630A ACB. MFM and RYB lamps. Feeders: 250A, 160A, 100A, 63A x2, 32A x3.';

const DEFAULT_SPEC = {
  projectName: 'Jira Panel Design',
  panelName: 'EB Main LT Distribution Panel',
  category: 'MDB',
  voltageV: 415,
  frequencyHz: 50,
  phaseCount: 3,
  faultLevelKa: null,
  dimensions: { width: 2400, height: 2200, depth: 800 },
  incomerA: 630,
  incomerDevice: 'ACB',
  feeders: [
    { tag: 'FDR-01', ratingA: 250, powerKw: null, powerFactor: 0.85, efficiency: 1, description: 'Outgoing load', crossSection: null, lengthM: null },
    { tag: 'FDR-02', ratingA: 160, powerKw: null, powerFactor: 0.85, efficiency: 1, description: 'Outgoing load', crossSection: null, lengthM: null },
  ],
};

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

function validateExportSvg(svg) {
  const root = svg.match(/<svg\b([^>]*)>/i);
  if (!root || !/\bxmlns="http:\/\/www\.w3\.org\/2000\/svg"/.test(root[1])) {
    throw new Error('The generated SVG is missing a valid root element or namespace.');
  }
  if (!/\bwidth="\d+"/.test(root[1]) || !/\bheight="\d+"/.test(root[1]) ||
      !/\bviewBox="0 0 \d+(?:\.\d+)? \d+(?:\.\d+)?"/.test(root[1])) {
    throw new Error('The generated SVG is missing valid canvas dimensions.');
  }
  if (!/<style>[\s\S]*<\/style>/.test(svg) || !/<(?:rect|path|line|circle)\b/.test(svg)) {
    throw new Error('The generated SVG is empty or does not contain its own drawing styles.');
  }
  if (/<script\b|@import|<image\b[^>]*\bsrc=|url\(\s*https?:/i.test(svg)) {
    throw new Error('The generated SVG contains unsupported external resources.');
  }
  return svg;
}

function getSvgDimensions(svg) {
  validateExportSvg(svg);
  const root = svg.match(/<svg\b([^>]*)>/i)[1];
  const width = Number(root.match(/\bwidth="(\d+)"/i)?.[1]);
  const height = Number(root.match(/\bheight="(\d+)"/i)?.[1]);
  if (!Number.isSafeInteger(width) || !Number.isSafeInteger(height) ||
      width <= 0 || height <= 0 || width > 8192 || height > 8192 ||
      width * height > 28000000) {
    throw new Error('This drawing is too large to rasterize safely as PNG.');
  }
  return { width, height };
}

function renderSvgToPng(svg) {
  const { width, height } = getSvgDimensions(svg);
  return new Promise((resolve, reject) => {
    let objectUrl;
    try {
      const source = new Blob([svg], { type: 'image/svg+xml;charset=utf-8' });
      objectUrl = URL.createObjectURL(source);
      const image = new Image();
      image.onload = () => {
        try {
          const canvas = document.createElement('canvas');
          canvas.width = width;
          canvas.height = height;
          const context = canvas.getContext('2d');
          if (!context) throw new Error('Your browser could not create a drawing canvas.');
          context.fillStyle = '#ffffff';
          context.fillRect(0, 0, width, height);
          context.drawImage(image, 0, 0, width, height);
          const pages = [{ width, height, dataUrl: canvas.toDataURL('image/png') }];
          canvas.toBlob((blob) => {
            if (!blob || blob.size === 0) {
              reject(new Error('The browser returned an empty PNG.'));
              return;
            }
            resolve({ blob, pages });
          }, 'image/png');
        } catch (error) {
          reject(error);
        } finally {
          if (objectUrl) URL.revokeObjectURL(objectUrl);
        }
      };
      image.onerror = () => {
        if (objectUrl) URL.revokeObjectURL(objectUrl);
        reject(new Error('The SVG could not be rendered by this browser.'));
      };
      image.src = objectUrl;
    } catch (error) {
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      reject(error);
    }
  });
}

function downloadBlob(filename, blob) {
  if (!(blob instanceof Blob) || blob.size === 0) {
    throw new Error('The export is empty and was not downloaded.');
  }
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  anchor.rel = 'noopener';
  document.body.appendChild(anchor);
  try {
    anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 30000);
  } catch (error) {
    URL.revokeObjectURL(url);
    throw new Error(`The browser could not start the download: ${error.message}`);
  } finally {
    anchor.remove();
  }
}

function DrawingPreview({ title, content, label }) {
  const frameRef = useRef(null);
  const dragRef = useRef(null);
  const [zoom, setZoom] = useState(1);
  const [message, setMessage] = useState('');
  const [fullscreen, setFullscreen] = useState(false);

  useEffect(() => {
    const updateFullscreenState = () => {
      setFullscreen(document.fullscreenElement === frameRef.current);
    };
    document.addEventListener('fullscreenchange', updateFullscreenState);
    return () => document.removeEventListener('fullscreenchange', updateFullscreenState);
  }, []);

  const panStart = (event) => {
    if (event.button !== 0) return;
    dragRef.current = {
      x: event.clientX,
      y: event.clientY,
      left: frameRef.current.scrollLeft,
      top: frameRef.current.scrollTop,
    };
    if (frameRef.current.setPointerCapture) frameRef.current.setPointerCapture(event.pointerId);
  };
  const panMove = (event) => {
    if (!dragRef.current) return;
    frameRef.current.scrollLeft = dragRef.current.left - (event.clientX - dragRef.current.x);
    frameRef.current.scrollTop = dragRef.current.top - (event.clientY - dragRef.current.y);
  };
  const stopPan = () => {
    dragRef.current = null;
  };
  const resetView = () => {
    setZoom(1);
    if (frameRef.current) {
      frameRef.current.scrollLeft = 0;
      frameRef.current.scrollTop = 0;
    }
  };
  const fitView = () => {
    const frame = frameRef.current;
    const svg = frame && frame.querySelector('svg');
    if (!frame || !svg) return;
    const viewBox = svg.getAttribute('viewBox')?.split(/\s+/).map(Number);
    if (!viewBox || viewBox.length !== 4 || !viewBox[2] || !viewBox[3]) {
      setMessage('The drawing dimensions are unavailable for fit-to-view.');
      return;
    }
    const widthAtFit = frame.clientWidth;
    const heightAtFit = widthAtFit * (viewBox[3] / viewBox[2]);
    const fitScale = Math.min(1, frame.clientHeight / heightAtFit);
    setZoom(Math.max(0.01, fitScale));
    frame.scrollLeft = 0;
    frame.scrollTop = 0;
  };
  const toggleFullscreen = async () => {
    const frame = frameRef.current;
    if (!frame) return;
    try {
      if (document.fullscreenElement === frame) {
        await document.exitFullscreen();
      } else if (frame.requestFullscreen) {
        await frame.requestFullscreen();
      } else {
        setMessage('Fullscreen viewing is unavailable in this browser.');
      }
    } catch (error) {
      setMessage(`Fullscreen could not be opened: ${error.message}`);
    }
  };

  return (
    <article className="diagram-card">
      <div className="card-heading">
        <h2>{title}</h2>
        <span>{label}</span>
      </div>
      <div className="diagram-toolbar" aria-label={`${title} controls`}>
        <button type="button" className="icon-button" aria-label={`Zoom out ${title}`} onClick={() => setZoom((current) => Math.max(0.1, current / 1.25))}>-</button>
        <span>{Math.round(zoom * 100)}%</span>
        <button type="button" className="icon-button" aria-label={`Zoom in ${title}`} onClick={() => setZoom((current) => Math.min(3, current * 1.25))}>+</button>
        <button type="button" className="secondary compact-button" onClick={fitView}>Fit to view</button>
        <button type="button" className="secondary compact-button" onClick={resetView}>Reset</button>
        <button type="button" className="secondary compact-button" onClick={toggleFullscreen}>
          {fullscreen ? 'Exit fullscreen' : 'Fullscreen'}
        </button>
      </div>
      <div
        className="svg-frame"
        ref={frameRef}
        role="region"
        aria-label={`${title} drawing preview. Drag to pan; use zoom controls to inspect.`}
        tabIndex="0"
        onPointerDown={panStart}
        onPointerMove={panMove}
        onPointerUp={stopPan}
        onPointerCancel={stopPan}
        onLostPointerCapture={stopPan}
      >
        <div
          className="svg-content"
          style={{ width: `${zoom * 100}%` }}
          dangerouslySetInnerHTML={{ __html: content }}
        />
      </div>
      <div className="viewer-message" role="status" aria-live="polite">{message}</div>
    </article>
  );
}

function App() {
  const [activeTab, setActiveTab] = useState('workspace');
  const [prompt, setPrompt] = useState(EXAMPLE_PROMPT);
  const [spec, setSpec] = useState(clone(DEFAULT_SPEC));
  const [issueContext, setIssueContext] = useState(null);
  const [contextError, setContextError] = useState('');
  const [loadingContext, setLoadingContext] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [exportStatus, setExportStatus] = useState('');
  const [pngStatus, setPngStatus] = useState('preparing');
  const [pngError, setPngError] = useState('');
  const [pngImages, setPngImages] = useState(null);
  const generationLock = useRef(false);
  const drawings = useMemo(() => {
    try {
      return {
        sldSvg: validateExportSvg(makeSldSvg(spec)),
        gaSvg: validateExportSvg(makeGaSvg(spec)),
        error: '',
      };
    } catch (drawingError) {
      return {
        sldSvg: '',
        gaSvg: '',
        error: drawingError instanceof Error ? drawingError.message : 'Drawing generation failed.',
      };
    }
  }, [spec]);
  const gaLayout = useMemo(() => calculateGaLayout(spec), [spec]);
  const drawingGeneration = {
    status: drawings.error ? 'failed' : 'success',
    errors: drawings.error ? [drawings.error] : [],
  };
  const baseValidation = validateSpecification(spec);
  const validation = {
    ...baseValidation,
    warnings: [
      ...baseValidation.warnings,
      ...(gaLayout.overflowFeeders.length
        ? [`${gaLayout.overflowFeeders.length} feeder(s) are outside the GA enclosure outline because the schematic label layout is full. Physical fit is not verified.`]
        : []),
    ],
    drawingGeneration,
  };
  const loadSummary = calculateLoadSummary(spec);
  const bom = generateBom(spec);
  const schedule = cableSchedule(spec);

  const [reviewStatus, setReviewStatus] = useState(() =>
    sessionStorage.getItem('panelforge-review-status') || 'Draft'
  );

  useEffect(() => {
    let subscription;
    let active = true;
    const fetchContext = async () => {
      if (!active) return false;
      setLoadingContext(true);
      setContextError('');
      try {
        const context = await invoke('fetchIssueContext');
        if (!active) return false;
        if (!context) {
          setIssueContext(null);
          return false;
        }
        setIssueContext(context);
        setSpec((current) => ({
          ...current,
          projectName: context.project ? `${context.project} - ${context.key}` : current.projectName,
        }));
        return true;
      } catch {
        if (!active) return false;
        setIssueContext(null);
        setContextError('Jira issue context could not be loaded. The design workspace remains available.');
        return false;
      } finally {
        if (active) setLoadingContext(false);
      }
    };
    fetchContext().then((hasIssueContext) => {
      if (!active || !hasIssueContext) return;
      events.on('JIRA_ISSUE_CHANGED', fetchContext).then((result) => {
        if (!active) {
          if (result && result.unsubscribe) result.unsubscribe();
          return;
        }
        subscription = result;
      }).catch(() => {
        if (active) setContextError('Jira issue-change notifications are unavailable.');
      });
    });
    return () => {
      active = false;
      if (subscription && subscription.unsubscribe) subscription.unsubscribe();
    };
  }, []);

  useEffect(() => {
    sessionStorage.setItem('panelforge-review-status', reviewStatus);
  }, [reviewStatus]);

  useEffect(() => {
    let active = true;
    setPngImages(null);
    setPngError('');
    if (drawingGeneration.status !== 'success') {
      setPngStatus('failed');
      return () => {
        active = false;
      };
    }
    setPngStatus('preparing');
    Promise.all([
      renderSvgToPng(drawings.sldSvg),
      renderSvgToPng(drawings.gaSvg),
    ]).then(([sld, ga]) => {
      if (active) {
        setPngImages({ sld, ga });
        setPngStatus('ready');
      }
    }).catch((renderError) => {
      if (active) {
        setPngStatus('failed');
        setPngError(renderError instanceof Error ? renderError.message : 'PNG preview preparation failed.');
      }
    });
    return () => {
      active = false;
    };
  }, [drawings, drawingGeneration.status]);

  const updateSpec = (field, value) => {
    setSpec((current) => ({ ...current, [field]: value }));
  };

  const updateDimension = (field, value) => {
    setSpec((current) => ({
      ...current,
      dimensions: { ...current.dimensions, [field]: value === '' ? null : Number(value) },
    }));
  };

  const updateFeeder = (index, field, value) => {
    setSpec((current) => {
      const feeders = current.feeders.map((feeder, feederIndex) => {
        if (feederIndex !== index) return feeder;
        if (['ratingA', 'powerKw', 'powerFactor', 'efficiency', 'crossSection', 'lengthM'].includes(field)) {
          return { ...feeder, [field]: value === '' ? null : Number(value) };
        }
        return { ...feeder, [field]: value };
      });
      return { ...current, feeders };
    });
  };

  const addFeeder = () => {
    if (spec.feeders.length >= 250) {
      setError('The preliminary drawing supports at most 250 feeders.');
      return;
    }
    setSpec((current) => ({
      ...current,
      feeders: [
        ...current.feeders,
        {
          tag: `FDR-${String(current.feeders.length + 1).padStart(2, '0')}`,
          ratingA: null,
          powerKw: null,
          powerFactor: 0.85,
          efficiency: 1,
          description: 'Outgoing load',
          crossSection: null,
          lengthM: null,
        },
      ],
    }));
  };

  const removeFeeder = (index) => {
    setSpec((current) => ({
      ...current,
      feeders: current.feeders.filter((_, feederIndex) => feederIndex !== index),
    }));
  };

  const generateFromPrompt = async () => {
    if (generationLock.current) return;
    generationLock.current = true;
    setGenerating(true);
    setError('');
    setNotice('');
    await new Promise((resolve) => window.setTimeout(resolve, 0));
    try {
      const parsed = parseRequirements(prompt);
      if (parsed.feeders.length === 0) {
        throw new Error('The prompt needs at least one feeder rating or an outgoing-feeder count.');
      }
      const next = {
        ...clone(spec),
        projectName: issueContext ? `${issueContext.project || 'Jira'} - ${issueContext.key}` : parsed.projectName,
        panelName: parsed.panelName,
        category: parsed.category,
        voltageV: parsed.voltageV,
        frequencyHz: parsed.frequencyHz,
        phaseCount: parsed.phaseCount,
        faultLevelKa: parsed.faultLevelKa,
        dimensions: parsed.dimensions,
        incomerA: parsed.incomerA,
        incomerDevice: parsed.incomerDevice,
        feeders: parsed.feeders.map((feeder) => ({
          ...feeder,
          powerFactor: 0.85,
          efficiency: 1,
          description: 'Outgoing load',
          crossSection: null,
          lengthM: null,
        })),
        accessories: parsed.accessories,
        neutralBusbarSpecified: parsed.neutralBusbarSpecified,
        earthBarSpecified: parsed.earthBarSpecified,
        requirementWarnings: parsed.requirementWarnings,
      };
      setSpec(next);
      setReviewStatus('Draft');
      setNotice('Requirements parsed deterministically. Review parser warnings and engineering limitations before use.');
      setExportStatus('');
      setActiveTab('workspace');
    } catch (parseError) {
      setError(parseError instanceof Error ? parseError.message : 'Requirements could not be parsed.');
    } finally {
      generationLock.current = false;
      setGenerating(false);
    }
  };

  const runValidation = () => {
    setActiveTab('validation');
  };

  const beginExport = (description, action) => {
    setError('');
    setExportStatus('');
    try {
      const filename = action();
      setExportStatus(`Download started: ${filename}`);
    } catch (exportError) {
      setError(`Could not export ${description}: ${
        exportError instanceof Error ? exportError.message : 'Unexpected browser export failure.'
      }`);
    }
  };

  const exportJson = () => {
    const payload = buildDesignPayload(
      spec,
      validation,
      drawingGeneration,
      { sldSvg: drawings.sldSvg, gaSvg: drawings.gaSvg, generalArrangement: gaLayout }
    );
    const filename = `panelforge-design-${safeFileStem(spec.panelName)}.json`;
    downloadBlob(filename, new Blob([JSON.stringify(payload, null, 2)], {
      type: 'application/json;charset=utf-8',
    }));
    return filename;
  };

  const exportCsv = (kind) => {
    const filename = kind === 'bom'
      ? `panelforge-bom-${safeFileStem(spec.panelName)}.csv`
      : `panelforge-cable-schedule-${safeFileStem(spec.panelName)}.csv`;
    const rows = [
      ...(kind === 'bom'
        ? [
          ['Tag', 'Item', 'Rating / size', 'Quantity', 'Verification status'],
          ...bom.map((item) => [item.tag, item.item, item.rating, item.quantity, item.status]),
        ]
        : [
          ['Cable', 'Circuit', 'From', 'To', 'Cores', 'Cross section', 'Length'],
          ...schedule.map((row) => [
            row.cableNumber,
            row.circuit,
            row.from,
            row.to,
            row.cores,
            row.crossSection,
            row.length,
          ]),
        ]),
    ];
    downloadBlob(filename, new Blob([buildCsv(rows)], { type: 'text/csv;charset=utf-8' }));
    return filename;
  };

  const exportSvg = (kind) => {
    const content = kind === 'ga' ? drawings.gaSvg : drawings.sldSvg;
    const filename = `panelforge-${kind}-${safeFileStem(spec.panelName)}.svg`;
    downloadBlob(filename, new Blob([validateExportSvg(content)], {
      type: 'image/svg+xml;charset=utf-8',
    }));
    return filename;
  };

  const exportPng = (kind) => {
    if (pngStatus !== 'ready' || !pngImages) {
      throw new Error(pngError || 'The PNG renderer is still preparing the drawing. Try again when it is ready.');
    }
    const filename = `panelforge-${kind}-${safeFileStem(spec.panelName)}.png`;
    downloadBlob(filename, pngImages[kind].blob);
    return filename;
  };

  const exportReport = () => {
    if (pngStatus !== 'ready' || !pngImages) {
      throw new Error(pngError || 'Drawing images are not ready yet. Try again when PNG preparation finishes.');
    }
    const filename = `panelforge-engineering-report-${safeFileStem(spec.panelName)}.pdf`;
    const pdf = new jsPDF({ orientation: 'landscape', unit: 'mm', format: 'a4' });
    const pageWidth = pdf.internal.pageSize.getWidth();
    const pageHeight = pdf.internal.pageSize.getHeight();
    pdf.setProperties({
      title: 'PanelForge AI Preliminary Engineering Report',
      subject: spec.panelName,
      creator: 'PanelForge AI deterministic engineering automation',
    });
    pdf.setFontSize(18);
    pdf.text('PanelForge AI - Preliminary Engineering Report', 14, 18);
    pdf.setFontSize(10);
    pdf.text(DISCLAIMER, 14, 26, { maxWidth: pageWidth - 28 });
    pdf.text('Deterministic engineering automation; no genuine AI inference was used.', 14, 33);
    autoTable(pdf, {
      startY: 40,
      head: [['Panel specification', 'Value']],
      body: [
        ['Project', spec.projectName || 'TBD'],
        ['Panel', spec.panelName || 'TBD'],
        ['Category', spec.category || 'TBD'],
        ['System', `${spec.voltageV || 'TBD'} V, ${spec.phaseCount || 'TBD'} phase, ${spec.frequencyHz || 'TBD'} Hz`],
        ['Incomer', `${spec.incomerA || 'TBD'} A ${spec.incomerDevice || ''}`],
        ['Enclosure (W x H x D)', `${spec.dimensions.width || 'TBD'} x ${spec.dimensions.height || 'TBD'} x ${spec.dimensions.depth || 'TBD'} mm`],
        ['Fault level', spec.faultLevelKa ? `${spec.faultLevelKa} kA (input; not checked)` : 'TBD'],
        ['Outgoing feeders', String(spec.feeders.length)],
        ['Accessories', (spec.accessories || []).map((item) => `${item.type} x${item.quantity}`).join(', ') || 'None specified'],
      ],
      theme: 'grid',
      styles: { fontSize: 9, cellPadding: 2.5, overflow: 'linebreak' },
      headStyles: { fillColor: [23, 43, 77] },
      margin: { left: 14, right: 14 },
      showHead: 'everyPage',
    });

    const addDrawingPages = (title, image) => {
      image.pages.forEach((drawing, index) => {
        pdf.addPage('a4', 'landscape');
        pdf.setFontSize(14);
        const partTitle = image.pages.length > 1 ? `${title} - detail ${index + 1} of ${image.pages.length}` : title;
        pdf.text(partTitle, 14, 18);
        const ratio = Math.min((pageWidth - 28) / drawing.width, (pageHeight - 46) / drawing.height);
        const imageWidth = drawing.width * ratio;
        const imageHeight = drawing.height * ratio;
        pdf.addImage(
          drawing.dataUrl,
          'PNG',
          (pageWidth - imageWidth) / 2,
          28,
          imageWidth,
          imageHeight,
          undefined,
          'FAST'
        );
      });
    };
    addDrawingPages('Single Line Diagram', pngImages.sld);
    addDrawingPages('General Arrangement', pngImages.ga);

    pdf.addPage('a4', 'landscape');
    pdf.setFontSize(14);
    pdf.text('Bill of Materials', 14, 18);
    autoTable(pdf, {
      startY: 24,
      head: [['Tag', 'Item', 'Rating / size', 'Quantity', 'Verification status']],
      body: bom.map((item) => [item.tag, item.item, item.rating, String(item.quantity), item.status]),
      theme: 'grid',
      styles: { fontSize: 8, cellPadding: 2, overflow: 'linebreak' },
      headStyles: { fillColor: [23, 43, 77] },
      margin: { left: 14, right: 14 },
      showHead: 'everyPage',
    });

    pdf.addPage('a4', 'landscape');
    pdf.setFontSize(14);
    pdf.text('Feeder load summary', 14, 18);
    autoTable(pdf, {
      startY: 24,
      head: [['Circuit', 'Protective-device rating', 'Stated load', 'Calculated current']],
      body: spec.feeders.map((feeder, index) => [
        feeder.tag,
        feeder.ratingA ? `${feeder.ratingA} A` : 'TBD',
        feeder.powerKw ? `${feeder.powerKw} kW` : 'TBD',
        loadSummary[index]?.currentA ? `${loadSummary[index].currentA.toFixed(2)} A (estimated)` : 'TBD',
      ]),
      theme: 'grid',
      styles: { fontSize: 8, cellPadding: 2, overflow: 'linebreak' },
      headStyles: { fillColor: [23, 43, 77] },
      margin: { left: 14, right: 14 },
      showHead: 'everyPage',
    });

    pdf.addPage('a4', 'landscape');
    pdf.setFontSize(14);
    pdf.text('Cable Schedule', 14, 18);
    autoTable(pdf, {
      startY: 24,
      head: [['Cable', 'Circuit', 'From', 'To', 'Cores', 'Cross section', 'Length']],
      body: schedule.map((row) => [
        row.cableNumber, row.circuit, row.from, row.to, row.cores, row.crossSection, row.length,
      ]),
      theme: 'grid',
      styles: { fontSize: 8, cellPadding: 2, overflow: 'linebreak' },
      headStyles: { fillColor: [23, 43, 77] },
      margin: { left: 14, right: 14 },
      showHead: 'everyPage',
    });

    pdf.addPage('a4', 'landscape');
    pdf.setFontSize(14);
    pdf.text('Validation and engineering limitations', 14, 18);
    autoTable(pdf, {
      startY: 24,
      head: [['Area', 'Status / details']],
      body: [
        ['Input validity', validation.inputValidity.status],
        ['Input errors', validation.inputValidity.errors.join('; ') || 'None'],
        ['Drawing generation', drawingGeneration.status],
        ['Engineering completeness', validation.engineeringCompleteness.status],
        ['Engineering review', 'Required - not performed by this software'],
        ['Missing information', validation.engineeringCompleteness.missingInformation.join('; ') || 'None reported'],
        ...validation.warnings.map((warning) => ['Warning / limitation', warning]),
      ],
      theme: 'grid',
      styles: { fontSize: 8, cellPadding: 2, overflow: 'linebreak' },
      headStyles: { fillColor: [23, 43, 77] },
      margin: { left: 14, right: 14 },
      showHead: 'everyPage',
    });
    const pageCount = pdf.internal.getNumberOfPages();
    for (let page = 1; page <= pageCount; page += 1) {
      pdf.setPage(page);
      pdf.setFontSize(8);
      pdf.setTextColor(80, 95, 121);
      pdf.text(
        `PRELIMINARY - QUALIFIED ENGINEERING REVIEW REQUIRED | Page ${page} of ${pageCount}`,
        14,
        pageHeight - 7
      );
    }
    pdf.save(filename);
    return filename;
  };

  const tabs = [
    ['workspace', 'Design workspace'],
    ['bom', 'Bill of materials'],
    ['validation', 'Validation'],
  ];

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <div className="brand">PANELFORGE <span>AI</span></div>
          <div className="subtitle">Electrical panel engineering workspace</div>
        </div>
        <div className="issue-context" aria-live="polite">
          {loadingContext ? 'Loading Jira context...' : issueContext ? (
            <><strong>{issueContext.key}</strong><span>{issueContext.summary || 'Issue context available'}</span></>
          ) : <span>{contextError ? 'Jira context unavailable' : 'Full-page design workspace'}</span>}
          {contextError && <span className="context-error" role="status">{contextError}</span>}
        </div>
      </header>

      <div className="notice-strip">
        <strong>Preliminary design only</strong>
        <span>{DISCLAIMER}</span>
      </div>

      <nav className="tabs" aria-label="PanelForge sections">
        {tabs.map(([key, label]) => (
          <button
            key={key}
            type="button"
            className={activeTab === key ? 'tab active' : 'tab'}
            aria-current={activeTab === key ? 'page' : undefined}
            onClick={() => setActiveTab(key)}
          >
            {label}
          </button>
        ))}
      </nav>

      {activeTab === 'workspace' && (
        <main className="workspace">
          <aside className="control-panel">
            <section className="panel-section">
              <div className="section-heading">
                <h2>Requirement input</h2>
                <span className="mode-tag">Deterministic parser</span>
              </div>
              <label htmlFor="requirements">Natural-language requirements</label>
              <textarea
                id="requirements"
                value={prompt}
                maxLength={10000}
                onChange={(event) => setPrompt(event.target.value)}
                placeholder="Example: 415V 3-phase MDB, 2400 x 2200 x 800 mm..."
              />
              <div className="button-row">
                <button type="button" className="primary" onClick={generateFromPrompt} disabled={generating}>
                  {generating ? 'Parsing...' : 'Generate design'}
                </button>
                <button type="button" className="secondary" onClick={() => setPrompt(EXAMPLE_PROMPT)}>Load example</button>
              </div>
              {notice && <div className="inline-success" role="status">{notice}</div>}
              {error && <div className="inline-error" role="alert">{error}</div>}
              {drawingGeneration.status === 'failed' && (
                <div className="inline-error" role="alert">Drawing generation failed: {drawingGeneration.errors.join('; ')}</div>
              )}
            </section>

            <section className="panel-section">
              <h2>Engineering specifications</h2>
              <div className="form-grid">
                <label>Project name<input value={spec.projectName} maxLength={120} onChange={(event) => updateSpec('projectName', event.target.value)} /></label>
                <label>Panel name<input value={spec.panelName} maxLength={120} onChange={(event) => updateSpec('panelName', event.target.value)} /></label>
                <label>Category<select value={spec.category} onChange={(event) => updateSpec('category', event.target.value)}>
                  {['MDB', 'SMDB', 'MCC', 'APFC', 'PLC', 'VFD', 'DB', 'ACDB', 'DCDB', 'CUSTOM'].map((value) => <option key={value}>{value}</option>)}
                </select></label>
                <label>Phase<select value={spec.phaseCount || ''} onChange={(event) => updateSpec('phaseCount', event.target.value ? Number(event.target.value) : null)}>
                  <option value="">Select</option><option value="1">1 phase</option><option value="3">3 phase</option>
                </select></label>
                <label>Voltage (V)<input type="number" min="1" value={spec.voltageV || ''} onChange={(event) => updateSpec('voltageV', event.target.value ? Number(event.target.value) : null)} /></label>
                <label>Frequency (Hz)<input type="number" min="1" value={spec.frequencyHz || ''} onChange={(event) => updateSpec('frequencyHz', event.target.value ? Number(event.target.value) : null)} /></label>
                <label>Fault level (kA)<input type="number" min="0.1" step="0.1" value={spec.faultLevelKa || ''} onChange={(event) => updateSpec('faultLevelKa', event.target.value ? Number(event.target.value) : null)} /></label>
                <label>Incomer (A)<input type="number" min="1" value={spec.incomerA || ''} onChange={(event) => updateSpec('incomerA', event.target.value ? Number(event.target.value) : null)} /></label>
                <label>Incomer device<select value={spec.incomerDevice || ''} onChange={(event) => updateSpec('incomerDevice', event.target.value)}>
                  <option value="">Select</option><option>ACB</option><option>MCCB</option><option>MCB</option>
                </select></label>
              </div>
              <div className="subheading">Enclosure dimensions</div>
              <div className="dimension-grid">
                <label>Width (mm)<input type="number" value={spec.dimensions.width || ''} onChange={(event) => updateDimension('width', event.target.value)} /></label>
                <label>Height (mm)<input type="number" value={spec.dimensions.height || ''} onChange={(event) => updateDimension('height', event.target.value)} /></label>
                <label>Depth (mm)<input type="number" value={spec.dimensions.depth || ''} onChange={(event) => updateDimension('depth', event.target.value)} /></label>
              </div>
            </section>

            <section className="panel-section">
              <div className="section-heading">
                <h2>Outgoing feeders</h2>
                <button type="button" className="text-button" onClick={addFeeder}>+ Add feeder</button>
              </div>
              <div className="feeder-list">
                {spec.feeders.map((feeder, index) => (
                  <div className="feeder-row" key={`${feeder.tag}-${index}`}>
                    <input aria-label={`Feeder ${index + 1} tag`} maxLength={80} value={feeder.tag} onChange={(event) => updateFeeder(index, 'tag', event.target.value)} />
                    <input aria-label={`Feeder ${index + 1} rating`} type="number" min="1" placeholder="A" value={feeder.ratingA || ''} onChange={(event) => updateFeeder(index, 'ratingA', event.target.value)} />
                    <input aria-label={`Feeder ${index + 1} power`} type="number" min="0.1" step="0.1" placeholder="kW" value={feeder.powerKw || ''} onChange={(event) => updateFeeder(index, 'powerKw', event.target.value)} />
                    <button type="button" className="icon-button" aria-label={`Remove ${feeder.tag}`} onClick={() => removeFeeder(index)}>×</button>
                  </div>
                ))}
              </div>
            </section>

            <button type="button" className="primary wide" onClick={runValidation}>Review validation status</button>
          </aside>

          <section className="canvas-area">
            <div className="canvas-toolbar">
              <div>
                <h1>Design preview</h1>
                <span>{spec.panelName}</span>
              </div>
              <div className="review-control">
                <label htmlFor="review-status">Manual review tracking (not approval)</label>
                <select id="review-status" value={reviewStatus} onChange={(event) => setReviewStatus(event.target.value)}>
                  <option>Draft</option>
                  <option>In technical review</option>
                  <option>Reviewed - comments required</option>
                </select>
              </div>
            </div>

            <div className="preview-grid">
              <DrawingPreview title="Single Line Diagram" content={drawings.sldSvg} label="PRELIMINARY" />
              <DrawingPreview title="General Arrangement" content={drawings.gaSvg} label="SCHEMATIC" />
            </div>
            {gaLayout.overflowFeeders.length > 0 && (
              <div className="validation-warning" role="status">
                {gaLayout.overflowFeeders.length} feeder(s) are listed outside the GA enclosure outline because the schematic label layout is full. This is not a physical fit assessment.
              </div>
            )}

            <div className="summary-grid">
              <article className="metric-card">
                <span>Connected feeder count</span>
                <strong>{spec.feeders.length}</strong>
              </article>
              <article className="metric-card">
                <span>Calculated loads</span>
                <strong>{loadSummary.filter((item) => item.currentA).length}</strong>
              </article>
              <article className="metric-card">
                <span>Invalid input fields</span>
                <strong>{validation.inputValidity.errors.length}</strong>
              </article>
            </div>

            <article className="schedule-card">
              <div className="card-heading"><h2>Load and cable schedule</h2></div>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Circuit</th><th>Protective-device rating</th><th>Stated load</th><th>Estimated current</th><th>Cable size</th></tr></thead>
                  <tbody>
                    {spec.feeders.map((feeder, index) => {
                      const load = loadSummary[index];
                      return (
                        <tr key={feeder.tag}>
                          <td>{feeder.tag}</td>
                          <td>{feeder.ratingA ? `${feeder.ratingA} A` : 'TBD'}</td>
                          <td>{feeder.powerKw ? `${feeder.powerKw} kW` : 'TBD'}</td>
                          <td>{load && load.currentA ? `${load.currentA.toFixed(2)} A` : 'TBD'}</td>
                          <td>{feeder.crossSection ? `${feeder.crossSection} mm²` : 'TBD'}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </article>

            <article className="export-card">
              <div className="card-heading"><h2>Engineering exports</h2></div>
              <p className="export-help">Downloads start from this Jira iframe. SVGs are self-contained; PNG and PDF images prepare in the background.</p>
              {pngStatus === 'preparing' && <div className="export-progress" role="status">Preparing PNG and PDF drawings…</div>}
              {pngError && <div className="inline-error" role="alert">{pngError}</div>}
              {exportStatus && <div className="inline-success" role="status">{exportStatus}</div>}
              {error && <div className="inline-error" role="alert">{error}</div>}
              <div className="button-row wrap">
                <button type="button" className="secondary" onClick={() => beginExport('SLD SVG', () => exportSvg('sld'))}>Download SLD SVG</button>
                <button type="button" className="secondary" onClick={() => beginExport('GA SVG', () => exportSvg('ga'))}>Download GA SVG</button>
                <button type="button" className="secondary" disabled={pngStatus !== 'ready'} onClick={() => beginExport('SLD PNG', () => exportPng('sld'))}>Download SLD PNG</button>
                <button type="button" className="secondary" disabled={pngStatus !== 'ready'} onClick={() => beginExport('GA PNG', () => exportPng('ga'))}>Download GA PNG</button>
                <button type="button" className="secondary" onClick={() => beginExport('BOM CSV', () => exportCsv('bom'))}>Download BOM CSV</button>
                <button type="button" className="secondary" onClick={() => beginExport('cable schedule CSV', () => exportCsv('cable'))}>Download cable schedule CSV</button>
                <button type="button" className="secondary" onClick={() => beginExport('design JSON', exportJson)}>Download design JSON</button>
                <button type="button" className="primary" disabled={pngStatus !== 'ready'} onClick={() => beginExport('engineering report PDF', exportReport)}>Download engineering report PDF</button>
              </div>
            </article>
          </section>
        </main>
      )}

      {activeTab === 'bom' && (
        <main className="content-page">
          <div className="page-heading"><h1>Bill of Materials</h1><span>Catalogue values are not manufacturer-certified selections</span></div>
          <div className="table-wrap">
            <table className="full-table">
              <thead><tr><th>Tag</th><th>Item</th><th>Rating / size</th><th>Qty</th><th>Verification status</th></tr></thead>
              <tbody>{bom.map((item) => <tr key={item.tag}><td>{item.tag}</td><td>{item.item}</td><td>{item.rating}</td><td>{item.quantity}</td><td>{item.status}</td></tr>)}</tbody>
            </table>
          </div>
        </main>
      )}

      {activeTab === 'validation' && (
        <main className="content-page">
          <div className="page-heading"><h1>Engineering validation</h1><span>Preliminary screening - not certification or approval</span></div>
          <div className="validation-list">
            <div className={validation.inputValidity.valid ? 'validation-pass' : 'validation-error'}>
              Input validity: {validation.inputValidity.status}
            </div>
            {validation.inputValidity.errors.map((item) => <div className="validation-error" key={item}>Input error: {item}</div>)}
            <div className={validation.engineeringCompleteness.status === 'incomplete' ? 'validation-warning' : 'validation-pass'}>
              Engineering completeness: {validation.engineeringCompleteness.status}. Missing verification inputs are listed below.
            </div>
            <div className={drawingGeneration.status === 'success' ? 'validation-pass' : 'validation-error'}>
              Drawing generation: {drawingGeneration.status}
              {drawingGeneration.errors.length ? ` - ${drawingGeneration.errors.join('; ')}` : ''}
            </div>
            <div className="validation-warning">Engineering review status: required. No engineering approval has been performed.</div>
            <div className="validation-warning">Physical placement: not verified. GA compartments are schematic; manufacturer dimensions and clearance data are unavailable.</div>
          </div>
          {validation.engineeringCompleteness.missingInformation.length > 0 && (
            <article className="context-card">
              <h2>Information required for engineering completion</h2>
              <ul>{validation.engineeringCompleteness.missingInformation.map((item) => <li key={item}>{item}</li>)}</ul>
            </article>
          )}
          <div className="validation-list">
            {validation.warnings.map((item) => <div className="validation-warning" key={item}>{item}</div>)}
          </div>
          {issueContext && (
            <article className="context-card">
              <h2>Jira work item context</h2>
              <dl>
                <dt>Key</dt><dd>{issueContext.key}</dd>
                <dt>Project</dt><dd>{issueContext.project || 'Unavailable'}</dd>
                <dt>Summary</dt><dd>{issueContext.summary || 'Unavailable'}</dd>
                <dt>Type</dt><dd>{issueContext.issueType || 'Unavailable'}</dd>
                <dt>Status</dt><dd>{issueContext.status || 'Unavailable'}</dd>
                <dt>Assignee</dt><dd>{issueContext.assignee || 'Unassigned'}</dd>
              </dl>
            </article>
          )}
        </main>
      )}
    </div>
  );
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (character) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  })[character]);
}

export default App;
