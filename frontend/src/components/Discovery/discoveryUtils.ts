import { DiscoveredJob, Job } from '../../types';

export const normalizeUrl = (rawUrl?: string): string => {
  if (!rawUrl) return '';
  try {
    const parsed = new URL(rawUrl);
    const keepParams = new URLSearchParams();
    for (const [key, val] of parsed.searchParams.entries()) {
      if (
        !['utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content', 'ref', 'source', 'from', 'fbclid', 'gclid', 'jid'].includes(key.toLowerCase())
      ) {
        keepParams.append(key, val);
      }
    }
    const cleanSearch = keepParams.toString() ? `?${keepParams.toString()}` : '';
    return `${parsed.hostname}${parsed.pathname.replace(/\/+$/, '')}${cleanSearch}`.toLowerCase();
  } catch {
    return rawUrl.replace(/^https?:\/\//i, '').replace(/\/+$/, '').toLowerCase();
  }
};

export const normalizeJobText = (text?: string): string => {
  return (text || '')
    .toLowerCase()
    .replace(/[^\w\s]/g, '')
    .replace(/\s+/g, ' ')
    .trim();
};

export const findMatchingPipelineJob = (
  discovered: DiscoveredJob,
  pipelineJobs: Job[]
): Job | undefined => {
  if (!pipelineJobs || pipelineJobs.length === 0) return undefined;
  const discUrlNorm = normalizeUrl(discovered.url);
  const discTitleNorm = normalizeJobText(discovered.title);
  const discCompNorm = normalizeJobText(discovered.company);

  return pipelineJobs.find((pj) => {
    // 1. Direct or normalized URL match
    if (pj.url) {
      if (pj.url === discovered.url) return true;
      const pjUrlNorm = normalizeUrl(pj.url);
      if (pjUrlNorm && discUrlNorm && pjUrlNorm === discUrlNorm) return true;
    }

    // 2. Exact Title + Company match
    const pjTitleNorm = normalizeJobText(pj.title);
    const pjCompNorm = normalizeJobText(pj.company);
    if (
      discTitleNorm &&
      pjTitleNorm &&
      discCompNorm &&
      pjCompNorm &&
      discTitleNorm === pjTitleNorm &&
      discCompNorm === pjCompNorm
    ) {
      return true;
    }

    // 3. Substring Title match within same company
    if (discCompNorm && pjCompNorm && discCompNorm === pjCompNorm) {
      if (
        (discTitleNorm.length > 5 && pjTitleNorm.includes(discTitleNorm)) ||
        (pjTitleNorm.length > 5 && discTitleNorm.includes(pjTitleNorm))
      ) {
        return true;
      }
    }

    return false;
  });
};

export const PIPELINE_STATUS_LABELS: Record<string, string> = {
  TO_APPLY: 'To Apply',
  APPLIED: 'Applied',
  INTERVIEWING: 'Interviewing',
  OFFER: 'Offer',
  REJECTED: 'Rejected',
  ARCHIVED: 'Archived',
  WISHLIST: 'To Apply',
};

export const parseSalaryStringToAnnual = (str: string): number | null => {
  if (!str) return null;
  const clean = str.trim().toLowerCase();

  // Hourly pattern e.g. $35/hr, $35 / hour, 35/hr
  const hourlyMatch = clean.match(/\$?(\d+(?:\.\d{2})?)\s*(?:\/|\s*(?:per|an)\s*)?(?:hr|hour)\b/);
  if (hourlyMatch) {
    const num = parseFloat(hourlyMatch[1]);
    if (!isNaN(num) && num > 0) return Math.round(num * 2080);
  }

  // Range pattern e.g. $80k - $120k or $80,000 - $120,000
  const rangeMatch = clean.match(/\$?(\d+(?:,\d{3})*(?:\.\d+)?)\s*k?\s*(?:-|to)\s*\$?(\d+(?:,\d{3})*(?:\.\d+)?)\s*(k?)/);
  if (rangeMatch) {
    let num = parseFloat(rangeMatch[1].replace(/,/g, ''));
    if (rangeMatch[3] === 'k' || clean.includes('k')) {
      if (num < 1000) num *= 1000;
    }
    if (!isNaN(num) && num > 0) {
      if (num < 200) num *= 2080;
      return Math.round(num);
    }
  }

  // Single annual figure e.g. $85k, 85000, $85,000
  const singleMatch = clean.match(/\$?(\d+(?:,\d{3})*(?:\.\d+)?)\s*(k?)/);
  if (singleMatch) {
    let num = parseFloat(singleMatch[1].replace(/,/g, ''));
    if (singleMatch[2] === 'k' || clean.includes('k')) {
      if (num < 1000) num *= 1000;
    }
    if (!isNaN(num) && num > 0) {
      if (num < 200) num *= 2080;
      return Math.round(num);
    }
  }

  return null;
};

export const formatSalaryBadge = (
  min?: number,
  max?: number,
  currency = 'USD',
  rateType: 'annual' | 'hourly' = 'annual'
): string | null => {
  if (!min && !max) return null;

  if (rateType === 'hourly') {
    const hMin = min ? Math.round(min / 2080) : null;
    const hMax = max ? Math.round(max / 2080) : null;
    if (hMin && hMax && hMin !== hMax) {
      return `$${hMin} - $${hMax}/hr`;
    }
    if (hMin) return `$${hMin}/hr+`;
    if (hMax) return `Up to $${hMax}/hr`;
  } else {
    const kMin = min ? Math.round(min / 1000) : null;
    const kMax = max ? Math.round(max / 1000) : null;
    if (kMin && kMax && kMin !== kMax) {
      return `$${kMin}k - $${kMax}k`;
    }
    if (kMin) return `$${kMin}k+`;
    if (kMax) return `Up to $${kMax}k`;
  }
  return null;
};

export const getSourceBadge = (source: string): string => {
  switch (source.toLowerCase()) {
    case 'hadoku':
      return 'bg-emerald-950/70 text-emerald-300 border-emerald-500/60';
    case 'bigtech':
      return 'bg-amber-950/70 text-amber-300 border-amber-700/60';
    case 'company_boards':
      return 'bg-fuchsia-950/70 text-fuchsia-300 border-fuchsia-700/60';
    case 'simplify':
      return 'bg-cyan-950/70 text-cyan-300 border-cyan-700/60';
    case 'linkedin':
      return 'bg-sky-950/70 text-sky-300 border-sky-700/60';
    case 'glassdoor':
      return 'bg-lime-950/70 text-lime-300 border-lime-700/60';
    case 'themuse':
      return 'bg-violet-950/70 text-violet-300 border-violet-700/60';
    case 'indeed':
      return 'bg-blue-950/60 text-blue-300 border-blue-800/50';
    case 'ziprecruiter':
      return 'bg-green-950/60 text-green-300 border-green-800/50';
    case 'himalayas':
      return 'bg-indigo-950/60 text-indigo-300 border-indigo-800/50';
    case 'hackernews':
      return 'bg-orange-950/60 text-orange-300 border-orange-800/50';
    case 'adzuna':
      return 'bg-emerald-950/60 text-emerald-300 border-emerald-800/50';
    case 'arbeitnow':
      return 'bg-sky-950/60 text-sky-300 border-sky-800/50';
    case 'jobicy':
      return 'bg-teal-950/60 text-teal-300 border-teal-800/50';
    default:
      return 'bg-slate-900/80 text-slate-400 border-slate-700/50';
  }
};
