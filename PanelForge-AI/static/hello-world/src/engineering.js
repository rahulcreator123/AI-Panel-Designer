export const DISCLAIMER =
  'PRELIMINARY DESIGN - NOT FOR CONSTRUCTION OR APPROVAL. Qualified engineering review is required.';

export function finitePositive(name, value) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value <= 0) {
    throw new Error(`${name} must be a finite number greater than zero`);
  }
  return value;
}

export function threePhaseCurrent(powerKw, voltageV, powerFactor, efficiency = 1) {
  finitePositive('Power', powerKw);
  finitePositive('Voltage', voltageV);
  finitePositive('Power factor', powerFactor);
  finitePositive('Efficiency', efficiency);
  if (powerFactor > 1 || efficiency > 1) {
    throw new Error('Power factor and efficiency cannot exceed 1');
  }
  const current = (powerKw * 1000) / (Math.sqrt(3) * voltageV * powerFactor * efficiency);
  return {
    value: current,
    unit: 'A',
    formula: 'I = P / (sqrt(3) x V x PF x efficiency)',
    assumptions: ['Balanced three-phase load', 'Line-to-line RMS voltage'],
  };
}

export function singlePhaseCurrent(powerKw, voltageV, powerFactor, efficiency = 1) {
  finitePositive('Power', powerKw);
  finitePositive('Voltage', voltageV);
  finitePositive('Power factor', powerFactor);
  finitePositive('Efficiency', efficiency);
  if (powerFactor > 1 || efficiency > 1) {
    throw new Error('Power factor and efficiency cannot exceed 1');
  }
  const current = (powerKw * 1000) / (voltageV * powerFactor * efficiency);
  return {
    value: current,
    unit: 'A',
    formula: 'I = P / (V x PF x efficiency)',
    assumptions: ['Single-phase load', 'RMS voltage'],
  };
}

export function voltageDrop({ currentA, lengthM, resistance, reactance, voltageV, powerFactor }) {
  [currentA, lengthM, voltageV, powerFactor].forEach((value, index) => {
    finitePositive(['Current', 'Length', 'Voltage', 'Power factor'][index], value);
  });
  if (typeof resistance !== 'number' || typeof reactance !== 'number' ||
      !Number.isFinite(resistance) || !Number.isFinite(reactance) ||
      resistance < 0 || reactance < 0) {
    throw new Error('Resistance and reactance must be finite non-negative values');
  }
  if (powerFactor > 1) {
    throw new Error('Power factor cannot exceed 1');
  }
  const sinPhi = Math.sqrt(1 - powerFactor * powerFactor);
  const dropV = Math.sqrt(3) * currentA * lengthM / 1000 *
    (resistance * powerFactor + reactance * sinPhi);
  return {
    value: dropV,
    percent: (dropV / voltageV) * 100,
    unit: 'V',
    formula: 'dV = sqrt(3) x I x L x (R x PF + X x sin(phi))',
  };
}

export function cableProtectionCheck({
  designCurrentA,
  tabulatedCableA,
  protectiveRatingA,
  ambientFactor = 1,
  groupingFactor = 1,
  installationFactor = 1,
  breakingCapacityKa,
  prospectiveFaultKa,
}) {
  [designCurrentA, tabulatedCableA, protectiveRatingA].forEach((value) => {
    finitePositive('Protection current', value);
  });
  [ambientFactor, groupingFactor, installationFactor].forEach((value) => {
    finitePositive('Correction factor', value);
    if (value > 1) throw new Error('Correction factors cannot exceed 1');
  });

  const effectiveCable = tabulatedCableA * ambientFactor * groupingFactor * installationFactor;
  const checks = [
    {
      name: 'Design current <= protective-device rating',
      passed: designCurrentA <= protectiveRatingA,
      actual: designCurrentA,
      limit: protectiveRatingA,
      unit: 'A',
    },
    {
      name: 'Protective-device rating <= effective cable rating',
      passed: protectiveRatingA <= effectiveCable,
      actual: protectiveRatingA,
      limit: effectiveCable,
      unit: 'A',
    },
  ];
  if (breakingCapacityKa != null || prospectiveFaultKa != null) {
    if (breakingCapacityKa == null || prospectiveFaultKa == null) {
      throw new Error('Provide both breaking capacity and prospective fault current');
    }
    finitePositive('Breaking capacity', breakingCapacityKa);
    finitePositive('Prospective fault current', prospectiveFaultKa);
    checks.push({
      name: 'Breaking capacity >= prospective fault current',
      passed: breakingCapacityKa >= prospectiveFaultKa,
      actual: breakingCapacityKa,
      limit: prospectiveFaultKa,
      unit: 'kA',
    });
  }
  const failed = checks.filter((check) => !check.passed);
  return {
    status: failed.length ? 'FAIL' : 'PASS_WITH_SCOPE_LIMITATIONS',
    effectiveCableA: effectiveCable,
    checks,
    failedChecks: failed,
  };
}

export function parseRequirements(prompt) {
  const text = String(prompt || '').replace(/\r/g, ' ').trim();
  if (text.length < 10) throw new Error('Enter at least 10 characters of panel requirements.');
  if (text.length > 10000) throw new Error('Requirements must be 10,000 characters or fewer.');

  const result = {
    projectName: 'Jira Panel Design',
    panelName: 'Electrical Distribution Panel',
    category: 'MDB',
    voltageV: null,
    frequencyHz: null,
    phaseCount: null,
    faultLevelKa: null,
    dimensions: { width: null, height: null, depth: null },
    incomerA: null,
    incomerDevice: null,
    feeders: [],
    accessories: [],
    neutralBusbarSpecified: false,
    earthBarSpecified: false,
    requirementWarnings: [],
  };

  const voltage = text.match(/\b(\d{3,4})\s*V\b/i);
  const frequency = text.match(/\b(50|60)\s*Hz\b/i);
  const fault = text.match(/\b(\d+(?:\.\d+)?)\s*kA\b/i);
  const threePhase = /\b(3[- ]phase|3P|three phase)\b/i.test(text);
  const singlePhase = /\b(1[- ]phase|1P|single phase)\b/i.test(text);
  const dimensions = text.match(/\b(\d{3,5})\s*(?:mm)?\s*[xX×*]\s*(\d{3,5})\s*(?:mm)?\s*[xX×*]\s*(\d{2,5})\s*(?:mm)?\b/i);
  const incomer = text.match(/\b(\d{2,4})\s*A\b[^\n,;]{0,40}\b(ACB|MCCB|MCB)\b/i);
  const category = text.match(/\b(MDB|SMDB|MCC|APFC|PLC|VFD|DB|ACDB|DCDB)\b/i);
  const namedPanel = text.match(
    /\b(?:draw|design|build|generate|create)\s+(?:a|an)\s+(?:\d{2,4}\s*A\s+)?([^.;\n]{3,100}?\bPANEL)\b/i
  );
  const panelName = namedPanel || text.match(/\b([A-Z][A-Z0-9 -]{2,70}PANEL)\b/i);

  if (voltage) result.voltageV = Number(voltage[1]);
  if (frequency) result.frequencyHz = Number(frequency[1]);
  if (fault) result.faultLevelKa = Number(fault[1]);
  if (threePhase) result.phaseCount = 3;
  else if (singlePhase) result.phaseCount = 1;
  if (dimensions) {
    result.dimensions = {
      width: Number(dimensions[1]),
      height: Number(dimensions[2]),
      depth: Number(dimensions[3]),
    };
  }
  if (incomer) {
    result.incomerA = Number(incomer[1]);
    result.incomerDevice = incomer[2].toUpperCase();
  }
  if (category) result.category = category[1].toUpperCase();
  if (panelName) result.panelName = panelName[1].trim().replace(/\s+/g, ' ');

  const accessoryQuantity = (pattern) => {
    const match = text.match(pattern);
    return match ? Math.max(1, Number(match[1] || match[2] || 1)) : 0;
  };
  const mfmQuantity = accessoryQuantity(
    /\b(\d+)\s*(?:x|×)?\s*(?:MFM|multi[- ]function meter)\b|\b(?:MFM|multi[- ]function meter)\b(?:\s*[x×]\s*(\d+))?/i
  );
  const rybQuantity = accessoryQuantity(
    /\b(\d+)\s*(?:sets?\s+of\s+)?RYB\s+(?:indication\s+)?lamps?\b|\bRYB\s+(?:indication\s+)?lamps?\b(?:\s*[x×]\s*(\d+))?/i
  );
  if (mfmQuantity) result.accessories.push({ type: 'MFM', quantity: mfmQuantity });
  if (rybQuantity) result.accessories.push({ type: 'RYB_LAMPS', quantity: rybQuantity });
  result.neutralBusbarSpecified = /\bneutral\b[^.;\n]{0,40}\b(?:bus|bar|terminal|connection)\b/i.test(text);
  result.earthBarSpecified = /\b(?:earth|ground)\b[^.;\n]{0,40}\b(?:bus|bar|terminal|connection)\b/i.test(text);

  const maxFeeders = 250;
  const feederSection = text.match(/\bfeeders?\s*[:\-]\s*([^\n;.]*)/i);
  if (feederSection) {
    const feederRegex = /(\d{1,4})\s*A(?:\s*[x×]\s*(\d{1,3}))?\b/gi;
    let match;
    let feederIndex = 1;
    while ((match = feederRegex.exec(feederSection[1])) !== null) {
      const quantity = Number(match[2] || 1);
      if (result.feeders.length + quantity > maxFeeders) {
        result.requirementWarnings.push(
          `Only the first ${maxFeeders} of the requested feeder set are represented; the remaining feeders require a separate design.`
        );
      }
      for (let index = 0; index < quantity && result.feeders.length < maxFeeders; index += 1) {
        result.feeders.push({
          tag: `FDR-${String(feederIndex).padStart(2, '0')}`,
          ratingA: Number(match[1]),
          powerKw: null,
        });
        feederIndex += 1;
      }
      if (result.feeders.length >= maxFeeders && quantity > 0) break;
    }
  }

  const explicitCount = text.match(/\b(\d{1,3})\s+(?:outgoing\s+)?feeders?\b/i);
  if (!result.feeders.length && explicitCount) {
    const requestedCount = Number(explicitCount[1]);
    const count = Math.min(maxFeeders, requestedCount);
    for (let index = 1; index <= count; index += 1) {
      result.feeders.push({ tag: `FDR-${String(index).padStart(2, '0')}`, ratingA: null, powerKw: null });
    }
    if (requestedCount > maxFeeders) {
      result.requirementWarnings.push(`Only the first ${maxFeeders} of ${requestedCount} requested feeders are represented.`);
    }
  }

  const unsupportedPatterns = [
    /\b(?:busbars?|busbar sizing)\b[^.;\n]*/i,
    /\bcable\s*(?:size|sizing|cross[- ]section)\b[^.;\n]*/i,
    /\bprotection settings?\b[^.;\n]*/i,
    /\bshort[- ]circuit\b[^.;\n]*/i,
    /\bmanufacturer\b[^.;\n]*/i,
    /\bIP\s*\d{2}\b[^.;\n]*/i,
    /\b(?:demand|diversity)\s*(?:factor|assumption|of)?\s*\d*%?\b[^.;\n]*/i,
  ];
  unsupportedPatterns.forEach((pattern) => {
    const match = text.match(pattern);
    if (match) {
      result.requirementWarnings.push(
        `Not calculated or selected by this parser: "${match[0].trim()}". Provide verified project/manufacturer data.`
      );
    }
  });
  result.requirementWarnings.push(
    'Deterministic parsing is limited to the displayed supported fields. Review the source requirements; unrecognized statements are not applied automatically.'
  );
  return result;
}

export function validateSpecification(spec) {
  const errors = [];
  const warnings = [];
  const missingInformation = [];
  const dimensions = spec && spec.dimensions && typeof spec.dimensions === 'object' ? spec.dimensions : {};
  const feeders = spec && Array.isArray(spec.feeders) ? spec.feeders : [];
  if (!spec || typeof spec !== 'object') {
    errors.push('Provide a panel specification.');
  }
  if (typeof spec?.projectName !== 'string' || !spec.projectName.trim() || spec.projectName.length > 120) {
    errors.push('Project name is required and must be 120 characters or fewer.');
  }
  if (typeof spec?.panelName !== 'string' || !spec.panelName.trim() || spec.panelName.length > 120) {
    errors.push('Panel name is required and must be 120 characters or fewer.');
  }
  if (![1, 3].includes(spec?.phaseCount)) {
    missingInformation.push('System phase count');
  }
  if (!Number.isFinite(spec?.voltageV) || spec.voltageV <= 0) {
    missingInformation.push('System voltage');
  }
  if (!Number.isFinite(spec?.frequencyHz) || spec.frequencyHz <= 0) {
    missingInformation.push('System frequency');
  }
  if (spec?.faultLevelKa != null && (!Number.isFinite(spec.faultLevelKa) || spec.faultLevelKa <= 0)) {
    errors.push('Fault level must be greater than zero.');
  }
  const { width, height, depth } = dimensions;
  if (![width, height, depth].every((value) => Number.isFinite(value) && value > 0)) {
    missingInformation.push('Enclosure width, height and depth');
    warnings.push('Enclosure dimensions are incomplete; the GA uses schematic geometry.');
  } else if (width < 300 || width > 20000 || height < 500 || height > 8000 || depth < 150 || depth > 3000) {
    errors.push('Dimensions are outside the supported preliminary GA range.');
  }
  if (!feeders.length) errors.push('Add at least one outgoing feeder.');
  if (feeders.length > 250) errors.push('The preliminary drawing supports at most 250 feeders.');
  feeders.forEach((feeder, index) => {
    if (!feeder || typeof feeder.tag !== 'string' || !feeder.tag.trim() || feeder.tag.length > 80) {
      errors.push(`Feeder ${index + 1} needs a valid tag of 80 characters or fewer.`);
    }
    if (feeder && feeder.ratingA != null && (!Number.isFinite(feeder.ratingA) || feeder.ratingA <= 0)) {
      errors.push(`Feeder ${feeder.tag} has an invalid rating.`);
    }
    if (!feeder || !Number.isFinite(feeder.ratingA) || feeder.ratingA <= 0) {
      missingInformation.push(`Protective-device rating for feeder ${feeder?.tag || index + 1}`);
    }
  });
  if (!Number.isFinite(spec?.incomerA) || spec.incomerA <= 0) missingInformation.push('Incomer rating');
  if (!spec?.incomerDevice) missingInformation.push('Incomer protective-device type');
  if (spec?.faultLevelKa == null) missingInformation.push('Prospective fault level');
  if (feeders.some((feeder) => !Number.isFinite(feeder?.powerKw) || feeder.powerKw <= 0)) {
    missingInformation.push('Verified load currents or demand assumptions');
  }
  if (feeders.some((feeder) => !feeder?.crossSection)) {
    missingInformation.push('Calculated cable sizes and installation data');
  }
  missingInformation.push('Verified component/manufacturer dimensions and clearances');
  missingInformation.push('Calculated busbar rating, short-circuit withstand and protection settings');

  const ratedFeeders = feeders.filter((feeder) => Number.isFinite(feeder?.ratingA) && feeder.ratingA > 0);
  const outgoingRatingTotalA = ratedFeeders.reduce((sum, feeder) => sum + feeder.ratingA, 0);
  if (Number.isFinite(spec?.incomerA) && spec.incomerA > 0 && outgoingRatingTotalA > spec.incomerA) {
    warnings.push(
      `Outgoing protective-device ratings total ${outgoingRatingTotalA} A, above the ${spec.incomerA} A incomer rating. Review demand and diversity assumptions; device ratings are not actual load currents.`
    );
  }
  if (spec?.requirementWarnings && Array.isArray(spec.requirementWarnings)) {
    warnings.push(...spec.requirementWarnings);
  }
  warnings.push('Component ratings, cable ampacity, busbar sizing and protection coordination are not certified.');
  if (feeders.some((feeder) => Number.isFinite(feeder?.powerKw) && feeder.powerKw > 0)) {
    warnings.push('Calculated current estimates use the stated power factor/efficiency; verify both assumptions and actual loads.');
  }
  warnings.push('Qualified engineering review is required before construction or approval.');
  const inputValidity = {
    status: errors.length ? 'invalid' : 'valid',
    valid: errors.length === 0,
    errors,
  };
  return {
    inputValidity,
    drawingGeneration: { status: 'not-generated', errors: [] },
    engineeringCompleteness: {
      status: missingInformation.length ? 'incomplete' : 'inputs-complete-review-required',
      missingInformation: Array.from(new Set(missingInformation)),
      outgoingRatingTotalA,
    },
    engineeringReviewStatus: 'required',
    errors,
    warnings,
  };
}

export function calculateLoadSummary(spec) {
  return spec.feeders.map((feeder) => {
    const powerKw = finitePositiveSafe(feeder.powerKw);
    let currentA = null;
    let calculation = null;
    if (powerKw && spec.voltageV && spec.phaseCount) {
      try {
        calculation = spec.phaseCount === 3
          ? threePhaseCurrent(powerKw, spec.voltageV, feeder.powerFactor || 0.85, feeder.efficiency || 1)
          : singlePhaseCurrent(powerKw, spec.voltageV, feeder.powerFactor || 0.85, feeder.efficiency || 1);
        currentA = calculation.value;
      } catch (error) {
        calculation = { error: error.message };
      }
    }
    return { ...feeder, powerKw, currentA, calculation };
  }).filter(Boolean);
}

function finitePositiveSafe(value) {
  return typeof value === 'number' && Number.isFinite(value) && value > 0 ? value : null;
}

export function generateBom(spec) {
  const items = [];
  if (spec.incomerA || spec.incomerDevice) {
    items.push({
      tag: 'QF-IN',
      item: spec.incomerDevice || 'Incomer device',
      rating: spec.incomerA ? `${spec.incomerA} A` : 'Rating TBD',
      quantity: 1,
      status: 'Preliminary - no verified catalogue selection',
    });
  }
  spec.feeders.forEach((feeder, index) => {
    items.push({
      tag: feeder.tag,
      item: 'Outgoing protective device',
      rating: feeder.ratingA ? `${feeder.ratingA} A` : 'Rating TBD',
      quantity: 1,
      status: 'Verify manufacturer rating and datasheet',
    });
  });
  (Array.isArray(spec.accessories) ? spec.accessories : []).forEach((accessory, index) => {
    const quantity = Number.isFinite(accessory.quantity) && accessory.quantity > 0
      ? Math.floor(accessory.quantity)
      : 1;
    if (accessory.type === 'MFM') {
      items.push({
        tag: 'MFM-01',
        item: 'Multifunction meter (MFM)',
        rating: 'TBD',
        quantity,
        status: 'Requested - verify manufacturer, CT ratio and wiring details',
      });
    } else if (accessory.type === 'RYB_LAMPS') {
      items.push({
        tag: 'HL-RYB',
        item: 'RYB indication lamps (red, yellow, blue)',
        rating: 'TBD',
        quantity: quantity * 3,
        status: 'Requested - verify voltage, type and wiring details',
      });
    }
  });
  if (spec.neutralBusbarSpecified) {
    items.push({
      tag: 'N-BUS',
      item: 'Neutral busbar',
      rating: 'Not sized',
      quantity: 1,
      status: 'Requested - sizing and connections require engineering review',
    });
  }
  if (spec.earthBarSpecified) {
    items.push({
      tag: 'PE-BUS',
      item: 'Protective earth bar',
      rating: 'Not sized',
      quantity: 1,
      status: 'Requested - sizing and connections require engineering review',
    });
  }
  items.push({
    tag: 'ENCL',
    item: 'Electrical enclosure',
    rating: `${spec.dimensions.width || '?'} x ${spec.dimensions.height || '?'} x ${spec.dimensions.depth || '?'} mm`,
    quantity: 1,
    status: 'Schematic - verify IP, thermal and clearance',
  });
  items.push({
    tag: 'BUS',
    item: 'Busbar assembly',
    rating: 'Not selected',
    quantity: 1,
    status: 'Requires verified short-circuit and thermal calculation',
  });
  return items;
}

export function calculateSldLayout(spec) {
  const feeders = Array.isArray(spec.feeders) ? spec.feeders : [];
  const deviceX = 560;
  const deviceWidth = Math.max(
    180,
    ...feeders.map((feeder) => estimateTextWidth(`${feeder.tag || 'Feeder'} ${feeder.ratingA || 'TBD'} A`, 12) + 28)
  );
  const loadX = deviceX + deviceWidth + 90;
  const loadWidth = Math.max(
    240,
    ...feeders.map((feeder) => estimateTextWidth(feeder.description || 'Outgoing load', 13) + 36)
  );
  const busX = 480;
  const rowStartY = 250;
  const rowHeight = 76;
  const lastRowY = feeders.length ? rowStartY + (feeders.length - 1) * rowHeight : rowStartY;
  const footerY = lastRowY + 72;
  const width = Math.ceil(Math.max(
    1080,
    loadX + loadWidth + 60,
    estimateTextWidth(spec.panelName || 'Electrical distribution panel', 19) + 80
  ));
  const height = Math.ceil(Math.max(430, footerY + 88));
  return {
    deviceX,
    deviceWidth,
    loadX,
    loadWidth,
    busX,
    rowStartY,
    rowHeight,
    lastRowY,
    footerY,
    width,
    height,
    feederCount: feeders.length,
  };
}

export function makeSldSvg(spec) {
  const feeders = Array.isArray(spec.feeders) ? spec.feeders : [];
  const layout = calculateSldLayout(spec);
  const {
    deviceX,
    deviceWidth,
    loadX,
    loadWidth,
    busX,
    rowStartY,
    rowHeight,
    lastRowY,
    footerY,
    width,
    height,
  } = layout;
  const accessories = Array.isArray(spec.accessories) ? spec.accessories : [];
  const mfm = accessories.find((accessory) => accessory.type === 'MFM');
  const ryb = accessories.find((accessory) => accessory.type === 'RYB_LAMPS');
  const accessoryMarkup = mfm || ryb
    ? `<g aria-label="Specified metering and indication, wiring not defined">
        <rect x="${width - 315}" y="94" width="275" height="116" rx="4" class="annotation"/>
        <text x="${width - 300}" y="116" class="section-label">METERING / INDICATION</text>
        ${mfm ? `<rect x="${width - 300}" y="130" width="82" height="40" rx="3" class="accessory"/>
          <text x="${width - 259}" y="155" text-anchor="middle" class="small">MFM x${mfm.quantity}</text>` : ''}
        ${ryb ? `<circle cx="${width - 186}" cy="148" r="9" class="lamp-red"/>
          <circle cx="${width - 156}" cy="148" r="9" class="lamp-yellow"/>
          <circle cx="${width - 126}" cy="148" r="9" class="lamp-blue"/>
          <text x="${width - 156}" y="178" text-anchor="middle" class="tiny">RYB x${ryb.quantity} set${ryb.quantity === 1 ? '' : 's'}</text>` : ''}
        <text x="${width - 300}" y="197" class="tiny">Accessory arrangement only; wiring not specified.</text>
      </g>`
    : `<text x="${width - 300}" y="120" class="muted">Metering / indication not specified</text>`;
  const rows = feeders.map((feeder, index) => {
    const y = rowStartY + index * rowHeight;
    const tag = feeder.tag || `FDR-${String(index + 1).padStart(2, '0')}`;
    const description = feeder.description || 'Outgoing load';
    const rating = Number.isFinite(feeder.ratingA) && feeder.ratingA > 0
      ? `${feeder.ratingA} A`
      : 'Rating TBD';
    const power = Number.isFinite(feeder.powerKw) && feeder.powerKw > 0
      ? `${feeder.powerKw} kW`
      : 'Load TBD';
    return `<g class="feeder">
      <path d="M${busX} ${y} H${deviceX}" class="wire"/>
      <rect x="${deviceX}" y="${y - 27}" width="${deviceWidth}" height="54" rx="3" class="device"/>
      <line x1="${deviceX + 10}" y1="${y}" x2="${deviceX + 28}" y2="${y}" class="symbol"/>
      <line x1="${deviceX + 28}" y1="${y + 10}" x2="${deviceX + 48}" y2="${y - 10}" class="symbol"/>
      <line x1="${deviceX + 48}" y1="${y}" x2="${deviceX + 60}" y2="${y}" class="symbol"/>
      <text x="${deviceX + 72}" y="${y - 4}" class="small">${escapeXml(tag)}</text>
      <text x="${deviceX + 72}" y="${y + 15}" class="rating">${escapeXml(rating)}</text>
      <path d="M${deviceX + deviceWidth} ${y} H${loadX}" class="wire"/>
      <rect x="${loadX}" y="${y - 27}" width="${loadWidth}" height="54" rx="3" class="load"/>
      <text x="${loadX + 14}" y="${y - 4}" class="small">${escapeXml(description)}</text>
      <text x="${loadX + 14}" y="${y + 15}" class="rating">${escapeXml(power)}</text>
    </g>`;
  }).join('');
  const optionalBuses = [
    spec.neutralBusbarSpecified ? `<g><line x1="42" y1="${footerY}" x2="158" y2="${footerY}" class="bus-neutral"/>
      <text x="42" y="${footerY + 19}" class="small">N bus specified; connections TBD</text></g>` : '',
    spec.earthBarSpecified ? `<g><line x1="200" y1="${footerY}" x2="316" y2="${footerY}" class="bus-earth"/>
      <text x="200" y="${footerY + 19}" class="small">PE bar specified; connections TBD</text></g>` : '',
  ].join('');
  const busEndY = feeders.length ? lastRowY : rowStartY;

  return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img" aria-labelledby="sld-title sld-description">
    <title id="sld-title">Preliminary single-line diagram - ${escapeXml(spec.panelName || 'Electrical distribution panel')}</title>
    <desc id="sld-description">${feeders.length} outgoing feeder branches. Ratings are protective-device ratings; actual load currents and detailed connections require engineering review.</desc>
    <style>
      text{font-family:Arial,Helvetica,sans-serif;fill:#172b4d}
      .background{fill:#fff}.title{font-size:19px;font-weight:700}.meta{font-size:13px;fill:#44546f}
      .small{font-size:12px;font-weight:700}.rating{font-size:11px;fill:#344563}.tiny{font-size:9px;fill:#505f79}
      .section-label{font-size:11px;font-weight:700;letter-spacing:.4px}
      .wire,.symbol{fill:none;stroke:#172b4d;stroke-width:2}.bus{fill:none;stroke:#172b4d;stroke-width:5}
      .device,.incoming,.load,.annotation,.accessory{fill:#fff;stroke:#172b4d;stroke-width:2}
      .annotation{stroke:#6b778c;stroke-dasharray:5 4}.bus-neutral{stroke:#44546f;stroke-width:3;stroke-dasharray:7 4}
      .bus-earth{stroke:#216e4e;stroke-width:3;stroke-dasharray:7 4}
      .lamp-red{fill:#fff;stroke:#ae2e24;stroke-width:3}.lamp-yellow{fill:#fff;stroke:#7f5f01;stroke-width:3}
      .lamp-blue{fill:#fff;stroke:#1558bc;stroke-width:3}.safety{font-size:10px;font-weight:700;fill:#5d1f1a}
    </style>
    <rect class="background" x="0" y="0" width="${width}" height="${height}"/>
    <text x="40" y="40" class="title">${escapeXml(spec.panelName || 'Electrical distribution panel')} - SINGLE LINE DIAGRAM</text>
    <text x="40" y="64" class="meta">${escapeXml(`${spec.voltageV || 'TBD'} V | ${spec.phaseCount || 'TBD'} phase | ${spec.frequencyHz || 'TBD'} Hz`)}</text>
    <text x="40" y="84" class="meta">${feeders.length} outgoing feeders | REV 0 | PRELIMINARY - NOT FOR CONSTRUCTION</text>
    <rect x="40" y="108" width="150" height="64" rx="3" class="incoming"/>
    <text x="115" y="133" text-anchor="middle" class="small">INCOMING SUPPLY</text>
    <text x="115" y="153" text-anchor="middle" class="rating">Source details TBD</text>
    <path d="M190 140 H240" class="wire"/>
    <rect x="240" y="108" width="160" height="64" rx="3" class="device"/>
    <line x1="252" y1="140" x2="270" y2="140" class="symbol"/>
    <line x1="270" y1="150" x2="290" y2="130" class="symbol"/>
    <line x1="290" y1="140" x2="305" y2="140" class="symbol"/>
    <text x="313" y="134" class="small">MAIN ${escapeXml(spec.incomerDevice || 'DEVICE TBD')}</text>
    <text x="313" y="154" class="rating">${escapeXml(spec.incomerA ? `${spec.incomerA} A` : 'Rating TBD')}</text>
    <path d="M400 140 H${busX} V${busEndY}" class="wire"/>
    <line x1="${busX}" y1="${Math.min(210, rowStartY)}" x2="${busX}" y2="${busEndY}" class="bus"/>
    <text x="${busX - 8}" y="200" text-anchor="end" class="small">MAIN BUSBAR</text>
    ${accessoryMarkup}
    ${rows}
    ${optionalBuses}
    <text x="40" y="${height - 43}" class="safety">${escapeXml(DISCLAIMER)}</text>
    <text x="40" y="${height - 24}" class="tiny">Protective-device ratings are not load currents. Feeder connections and accessory wiring are not fully specified.</text>
  </svg>`;
}

export function calculateGaLayout(spec) {
  const dimensions = spec.dimensions || {};
  const widthMm = Number.isFinite(dimensions.width) && dimensions.width > 0 ? dimensions.width : 1200;
  const heightMm = Number.isFinite(dimensions.height) && dimensions.height > 0 ? dimensions.height : 2000;
  const depthMm = Number.isFinite(dimensions.depth) && dimensions.depth > 0 ? dimensions.depth : 600;
  const dimensionsComplete = [dimensions.width, dimensions.height, dimensions.depth]
    .every((value) => Number.isFinite(value) && value > 0);
  const scale = Math.min(0.35, 900 / widthMm, 600 / heightMm);
  const frontWidth = widthMm * scale;
  const frontHeight = heightMm * scale;
  const incomerWidth = frontWidth * 0.22;
  const meteringWidth = frontWidth * 0.18;
  const busbarWidth = frontWidth * 0.14;
  const feederAreaWidth = Math.max(0, frontWidth - incomerWidth - meteringWidth - busbarWidth);
  const feederAreaHeight = frontHeight;
  const feeders = Array.isArray(spec.feeders) ? spec.feeders : [];
  const tagWidth = Math.max(
    108,
    ...feeders.map((feeder) => estimateTextWidth(feeder.tag || 'FDR', 10) + 28)
  );
  const feederColumns = Math.floor(feederAreaWidth / tagWidth);
  const feederRows = Math.floor(feederAreaHeight / 38);
  const capacity = feederColumns > 0 && feederRows > 0 ? feederColumns * feederRows : 0;
  const placedFeeders = feeders.slice(0, capacity).map((feeder, index) => ({
    feeder,
    column: Math.floor(index / feederRows),
    row: index % feederRows,
  }));
  return {
    widthMm,
    heightMm,
    depthMm,
    dimensionsComplete,
    scale,
    frontWidth,
    frontHeight,
    incomerWidth,
    meteringWidth,
    busbarWidth,
    feederAreaWidth,
    feederAreaHeight,
    feederColumns,
    feederRows,
    capacity,
    placedFeeders,
    overflowFeeders: feeders.slice(placedFeeders.length),
    physicalPlacementStatus: 'not-verified',
  };
}

export function makeGaSvg(spec) {
  const layout = calculateGaLayout(spec);
  const margin = 58;
  const frontX = margin + 30;
  const topY = 154;
  const frontW = layout.frontWidth;
  const frontH = layout.frontHeight;
  const sideGap = 96;
  const sideX = frontX + frontW + sideGap;
  const sideW = layout.depthMm * layout.scale;
  const accessoryList = Array.isArray(spec.accessories) ? spec.accessories : [];
  const feederBoxMarkup = layout.placedFeeders.map(({ feeder, column, row }) => {
    const cellW = layout.feederAreaWidth / layout.feederColumns;
    const cellH = layout.feederAreaHeight / layout.feederRows;
    const x = frontX + layout.incomerWidth + layout.meteringWidth + layout.busbarWidth + column * cellW;
    const y = topY + row * cellH;
    const tag = feeder.tag || 'Feeder';
    const rating = Number.isFinite(feeder.ratingA) && feeder.ratingA > 0 ? `${feeder.ratingA} A` : 'TBD';
    return `<g class="feeder-cell">
      <rect x="${x + 2}" y="${y + 2}" width="${Math.max(1, cellW - 4)}" height="${Math.max(1, cellH - 4)}" class="feeder-compartment"/>
      <text x="${x + cellW / 2}" y="${y + cellH / 2 - 3}" text-anchor="middle" class="feeder-tag">${escapeXml(tag)}</text>
      <text x="${x + cellW / 2}" y="${y + cellH / 2 + 11}" text-anchor="middle" class="feeder-rating">${escapeXml(rating)}</text>
    </g>`;
  }).join('');
  const overflowColumns = 3;
  const overflowRows = Math.ceil(layout.overflowFeeders.length / overflowColumns);
  const overflowX = sideX + sideW + sideGap;
  const overflowCellW = Math.max(
    220,
    ...layout.overflowFeeders.map((feeder) =>
      estimateTextWidth(`${feeder.tag || 'Feeder'} - ${feeder.ratingA || 'Rating TBD'} A`, 10) + 36
    )
  );
  const overflowCellH = 24;
  const overflowMarkup = layout.overflowFeeders.length
    ? `<g>
        <text x="${overflowX}" y="${topY}" class="section-label">UNPLACED FEEDER REGISTER</text>
        <text x="${overflowX}" y="${topY + 17}" class="note">Shown outside the physical outline; available layout area is insufficient at the displayed label size.</text>
        <rect x="${overflowX - 8}" y="${topY + 28}" width="${overflowColumns * overflowCellW + 8}" height="${overflowRows * overflowCellH + 16}" rx="3" class="overflow-outline"/>
        ${layout.overflowFeeders.map((feeder, index) => {
          const column = Math.floor(index / overflowRows);
          const row = index % overflowRows;
          const x = overflowX + column * overflowCellW;
          const y = topY + 50 + row * overflowCellH;
          return `<text x="${x}" y="${y}" class="overflow-item">${escapeXml(feeder.tag || 'Feeder')} - ${escapeXml(
            Number.isFinite(feeder.ratingA) && feeder.ratingA > 0 ? `${feeder.ratingA} A` : 'Rating TBD'
          )}</text>`;
        }).join('')}
      </g>`
    : '';
  const overflowHeight = layout.overflowFeeders.length
    ? topY + 52 + overflowRows * overflowCellH
    : 0;
  const bottomY = topY + frontH;
  const height = Math.ceil(Math.max(overflowHeight, bottomY + 142, 440));
  const width = Math.ceil(Math.max(
    sideX + sideW + margin,
    layout.overflowFeeders.length
      ? overflowX + overflowColumns * overflowCellW + margin
      : 0,
    estimateTextWidth(spec.panelName || 'Electrical distribution panel', 18) + 100
  ));
  const displayedDimensions = `${spec.dimensions.width || 'TBD'} W x ${spec.dimensions.height || 'TBD'} H x ${spec.dimensions.depth || 'TBD'} D mm`;
  const scaleNote = layout.dimensionsComplete
    ? `Schematic at consistent scale from stated envelope (${displayedDimensions}). Physical fit and manufacturer clearances are not verified.`
    : `Dimensions incomplete (${displayedDimensions}); outline is indicative and NOT TO SCALE.`;
  const frontCompartments = [
    { x: frontX, w: layout.incomerWidth, title: 'I' },
    { x: frontX + layout.incomerWidth, w: layout.meteringWidth, title: 'M' },
    { x: frontX + layout.incomerWidth + layout.meteringWidth, w: layout.busbarWidth, title: 'B' },
  ].map(({ x, w, title }) => `<rect x="${x}" y="${topY}" width="${w}" height="${frontH}" class="zone"/>
    <text x="${x + w / 2}" y="${topY + 15}" text-anchor="middle" class="zone-label">${title}</text>`).join('');
  const meteringItems = accessoryList.map((accessory) => {
    if (accessory.type === 'MFM') return `MFM x${accessory.quantity}`;
    if (accessory.type === 'RYB_LAMPS') return `RYB lamps x${accessory.quantity}`;
    return '';
  }).filter(Boolean);
  const accessorySummary = meteringItems.length ? meteringItems.join(', ') : 'none specified';
  const sideCompartments = [
    { y: topY, h: frontH * 0.28, name: 'BUSBAR' },
    { y: topY + frontH * 0.28, h: frontH * 0.36, name: 'CABLE' },
    { y: topY + frontH * 0.64, h: frontH * 0.36, name: 'SERVICE' },
  ].map(({ y, h, name }) => `<rect x="${sideX}" y="${y}" width="${sideW}" height="${h}" class="side-compartment"/>
    ${sideW > 90 && h > 24 ? `<text x="${sideX + sideW / 2}" y="${y + h / 2}" text-anchor="middle" class="zone-label">${name}</text>` : ''}`).join('');
  const dimensionLine = (x1, y1, x2, y2, text, tx, ty) =>
    `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" class="dimension-line" marker-start="url(#dim-arrow)" marker-end="url(#dim-arrow)"/>
     <text x="${tx}" y="${ty}" text-anchor="middle" class="dimension-text">${escapeXml(text)}</text>`;
  const heightValue = spec.dimensions.height || 'TBD';
  const widthValue = spec.dimensions.width || 'TBD';
  const depthValue = spec.dimensions.depth || 'TBD';
  const layoutNotice = layout.overflowFeeders.length
    ? `${layout.overflowFeeders.length} feeder(s) are outside the schematic enclosure layout because the available diagram area cannot fit their labels. Physical fit requires review.`
    : 'Component locations are schematic only; physical placement is not verified.';

  return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img" aria-labelledby="ga-title ga-description">
    <title id="ga-title">Preliminary general arrangement - ${escapeXml(spec.panelName || 'Electrical distribution panel')}</title>
    <desc id="ga-description">Front and side elevation using the stated enclosure envelope where complete. ${layout.overflowFeeders.length} feeders are listed outside the outline. Physical placement is not verified.</desc>
    <defs><marker id="dim-arrow" markerWidth="8" markerHeight="8" refX="4" refY="4" orient="auto-start-reverse">
      <path d="M0 0 L8 4 L0 8 Z" class="dimension-arrow"/>
    </marker></defs>
    <style>
      text{font-family:Arial,Helvetica,sans-serif;fill:#172b4d}
      .background{fill:#fff}.title{font-size:18px;font-weight:700}.subtitle{font-size:12px;fill:#44546f}
      .section-label{font-size:11px;font-weight:700;letter-spacing:.35px}.zone-label{font-size:9px;font-weight:700}
      .outline{fill:#fff;stroke:#172b4d;stroke-width:2.5}.zone,.side-compartment{fill:#f4f5f7;stroke:#44546f;stroke-width:1.5}
      .side-compartment:nth-of-type(even){fill:#fff}
      .feeder-compartment{fill:#fff;stroke:#44546f;stroke-width:1.4}
      .feeder-tag{font-size:10px;font-weight:700}.feeder-rating{font-size:9px;fill:#44546f}
      .dimension-line{stroke:#6b778c;stroke-width:1;fill:none}.dimension-arrow{fill:#6b778c}
      .dimension-text{font-size:11px;font-weight:700}.note{font-size:10px;fill:#44546f}
      .overflow-outline{fill:#fff;stroke:#ae2e24;stroke-width:1.5;stroke-dasharray:6 4}
      .overflow-item{font-size:10px}.safety{font-size:10px;font-weight:700;fill:#5d1f1a}
    </style>
    <rect class="background" width="${width}" height="${height}"/>
    <text x="${frontX}" y="34" class="title">${escapeXml(spec.panelName || 'Electrical distribution panel')} - GENERAL ARRANGEMENT</text>
    <text x="${frontX}" y="56" class="subtitle">${escapeXml(scaleNote)}</text>
    <text x="${frontX}" y="76" class="subtitle">${escapeXml(layoutNotice)}</text>
    <text x="${frontX + frontW / 2}" y="${topY - 15}" text-anchor="middle" class="section-label">FRONT ELEVATION</text>
    <text x="${sideX + sideW / 2}" y="${topY - 15}" text-anchor="middle" class="section-label">SIDE ELEVATION</text>
    <rect x="${frontX}" y="${topY}" width="${frontW}" height="${frontH}" class="outline"/>
    ${frontCompartments}
    <rect x="${frontX + layout.incomerWidth + layout.meteringWidth + layout.busbarWidth}" y="${topY}"
      width="${layout.feederAreaWidth}" height="${frontH}" class="zone"/>
    ${feederBoxMarkup}
    <rect x="${sideX}" y="${topY}" width="${sideW}" height="${frontH}" class="outline"/>
    ${sideCompartments}
    ${layout.incomerWidth >= estimateTextWidth('INCOMER', 9) + 8
      ? `<text x="${frontX + layout.incomerWidth / 2}" y="${topY + frontH / 2}" text-anchor="middle" class="zone-label">INCOMER</text>`
      : ''}
    ${layout.meteringWidth >= estimateTextWidth('METERING', 9) + 8
      ? `<text x="${frontX + layout.incomerWidth + layout.meteringWidth / 2}" y="${topY + frontH / 2 - 8}" text-anchor="middle" class="zone-label">METERING</text>`
      : ''}
    ${meteringItems.filter((item) => layout.meteringWidth >= estimateTextWidth(item, 8) + 8).map((item, index) =>
      `<text x="${frontX + layout.incomerWidth + layout.meteringWidth / 2}" y="${topY + frontH / 2 + 8 + index * 12}" text-anchor="middle" class="zone-label">${escapeXml(item)}</text>`
    ).join('')}
    ${layout.busbarWidth >= estimateTextWidth('BUSBAR', 9) + 8
      ? `<text x="${frontX + layout.incomerWidth + layout.meteringWidth + layout.busbarWidth / 2}" y="${topY + frontH / 2}" text-anchor="middle" class="zone-label">BUSBAR</text>`
      : ''}
    ${layout.feederAreaWidth >= estimateTextWidth('OUTGOING FEEDER COMPARTMENTS', 8) + 12
      ? `<text x="${frontX + layout.incomerWidth + layout.meteringWidth + layout.busbarWidth + layout.feederAreaWidth / 2}" y="${topY + frontH - 8}" text-anchor="middle" class="zone-label">OUTGOING FEEDER COMPARTMENTS</text>`
      : ''}
    ${dimensionLine(frontX, bottomY + 23, frontX + frontW, bottomY + 23, `${widthValue} mm`, frontX + frontW / 2, bottomY + 18)}
    <line x1="${frontX - 20}" y1="${topY}" x2="${frontX - 20}" y2="${bottomY}" class="dimension-line" marker-start="url(#dim-arrow)" marker-end="url(#dim-arrow)"/>
    <text x="${frontX - 28}" y="${topY + frontH / 2}" text-anchor="middle" class="dimension-text" transform="rotate(-90 ${frontX - 28} ${topY + frontH / 2})">${escapeXml(`${heightValue} mm`)}</text>
    ${dimensionLine(sideX, bottomY + 23, sideX + sideW, bottomY + 23, `${depthValue} mm`, sideX + sideW / 2, bottomY + 18)}
    <text x="${frontX}" y="${bottomY + 73}" class="note">Compartments: I incomer | M metering | B busbar | outgoing feeder bays. Accessories: ${escapeXml(accessorySummary)}.</text>
    <text x="${frontX}" y="${bottomY + 91}" class="note">Dimensions are ${layout.dimensionsComplete ? 'stated, not manufacturer-verified' : 'incomplete'}.</text>
    <text x="${frontX}" y="${height - 39}" class="safety">${escapeXml(DISCLAIMER)}</text>
    <text x="${frontX}" y="${height - 20}" class="note">Manufacturer dimensions, cable space, component clearances and physical placement require verification.</text>
    ${overflowMarkup}
  </svg>`;
}

function estimateTextWidth(value, fontSize) {
  return Array.from(String(value ?? '')).length * fontSize * 0.64;
}

export function escapeXml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (character) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  })[character]);
}

export function cableSchedule(spec) {
  return spec.feeders.map((feeder, index) => ({
    circuit: feeder.tag,
    from: 'Main busbar',
    to: feeder.description || 'Outgoing load',
    cores: feeder.cores || 'TBD',
    crossSection: feeder.crossSection || 'TBD',
    length: feeder.lengthM ? `${feeder.lengthM} m` : 'TBD',
    cableNumber: `C-${String(index + 1).padStart(2, '0')}`,
  }));
}
