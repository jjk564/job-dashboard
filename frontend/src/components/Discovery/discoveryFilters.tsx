import React from 'react';
import { Briefcase, Code, Compass, Globe } from 'lucide-react';
import { DiscoveredJob } from '../../types';

export interface FilterOption {
  id: string;
  label: string;
  category: 'experience' | 'language' | 'role' | 'workplace';
}

export interface FilterGroupConfig {
  id: 'experience' | 'language' | 'role' | 'workplace';
  title: string;
  icon: React.ReactNode;
  options: FilterOption[];
}

export const FILTER_GROUPS: FilterGroupConfig[] = [
  {
    id: 'experience',
    title: 'Experience Level',
    icon: <Briefcase className="w-4 h-4 text-purple-400" />,
    options: [
      { id: 'junior', label: 'Junior / Entry', category: 'experience' },
      { id: 'mid', label: 'Mid-Level', category: 'experience' },
      { id: 'senior', label: 'Senior', category: 'experience' },
      { id: 'lead', label: 'Lead / Staff', category: 'experience' },
      { id: 'manager', label: 'Manager / Director', category: 'experience' },
    ],
  },
  {
    id: 'language',
    title: 'Languages & Core Tech',
    icon: <Code className="w-4 h-4 text-emerald-400" />,
    options: [
      { id: 'python', label: 'Python', category: 'language' },
      { id: 'sql', label: 'SQL', category: 'language' },
      { id: 'golang', label: 'Go / Golang', category: 'language' },
      { id: 'active_directory', label: 'Active Directory / IAM', category: 'language' },
      { id: 'm365', label: 'Microsoft 365 / Entra', category: 'language' },
      { id: 'servicenow', label: 'ServiceNow / CRM', category: 'language' },
      { id: 'linux_admin', label: 'Linux / Bash', category: 'language' },
      { id: 'networking', label: 'TCP/IP & VPN', category: 'language' },
      { id: 'javascript', label: 'JavaScript', category: 'language' },
      { id: 'typescript', label: 'TypeScript', category: 'language' },
      { id: 'react', label: 'React', category: 'language' },
      { id: 'nodejs', label: 'Node.js', category: 'language' },
      { id: 'aws', label: 'AWS / Cloud', category: 'language' },
      { id: 'java', label: 'Java', category: 'language' },
      { id: 'csharp', label: 'C# / .NET', category: 'language' },
      { id: 'cpp', label: 'C / C++', category: 'language' },
      { id: 'rust', label: 'Rust', category: 'language' },
    ],
  },
  {
    id: 'role',
    title: 'Role & Discipline',
    icon: <Compass className="w-4 h-4 text-cyan-400" />,
    options: [
      { id: 'it_support', label: 'IT Support & Help Desk', category: 'role' },
      { id: 'sysadmin', label: 'Systems Administration', category: 'role' },
      { id: 'backend', label: 'Backend', category: 'role' },
      { id: 'data_ai', label: 'Data & ETL / AI', category: 'role' },
      { id: 'network', label: 'Network & Infrastructure', category: 'role' },
      { id: 'security', label: 'Cybersecurity / SOC', category: 'role' },
      { id: 'fullstack', label: 'Full Stack', category: 'role' },
      { id: 'frontend', label: 'Frontend', category: 'role' },
      { id: 'devops', label: 'DevOps / SRE', category: 'role' },
      { id: 'qa', label: 'QA / Testing', category: 'role' },
      { id: 'mobile', label: 'Mobile', category: 'role' },
    ],
  },
  {
    id: 'workplace',
    title: 'Workplace & Type',
    icon: <Globe className="w-4 h-4 text-amber-400" />,
    options: [
      { id: 'remote', label: 'Remote', category: 'workplace' },
      { id: 'hybrid', label: 'Hybrid', category: 'workplace' },
      { id: 'onsite', label: 'On-site', category: 'workplace' },
      { id: 'fulltime', label: 'Full-Time', category: 'workplace' },
      { id: 'contract', label: 'Contract', category: 'workplace' },
      { id: 'internship', label: 'Internship', category: 'workplace' },
    ],
  },
];

export const ALL_FILTER_OPTIONS: FilterOption[] = FILTER_GROUPS.flatMap((g) => g.options);

export const SOURCE_FILTERS = [
  { id: 'all', label: 'All Sources' },
  { id: 'hadoku', label: 'Hadoku Scraper (200+ ATS Boards)' },
  { id: 'bigtech', label: 'Big Tech (Google, MSFT, AMZN...)' },
  { id: 'company_boards', label: 'Top Tech ATS (OpenAI, Stripe...)' },
  { id: 'simplify', label: 'SimplifyJobs (Entry-Level)' },
  { id: 'linkedin', label: 'LinkedIn' },
  { id: 'glassdoor', label: 'Glassdoor' },
  { id: 'indeed', label: 'Indeed' },
  { id: 'ziprecruiter', label: 'ZipRecruiter' },
  { id: 'themuse', label: 'The Muse' },
  { id: 'arbeitnow', label: 'Arbeitnow' },
  { id: 'jobicy', label: 'Jobicy' },
  { id: 'himalayas', label: 'Himalayas' },
  { id: 'hackernews', label: 'HN "Who is Hiring?"' },
  { id: 'adzuna', label: 'Adzuna API' },
];

// Helper to detect explicit entry-level / junior job titles
export const hasExplicitJuniorTitle = (title: string): boolean => {
  const t = (title || '').toLowerCase();
  if (
    /\b(junior|jr\.?|entry[\s-]level|entrylevel|new\s+grad(?:uate)?|recent\s+grad(?:uate)?|fresh\s+grad(?:uate)?|early[\s-]career|earlycareer|apprentice|apprenticeship|intern|internship|trainee|rotational|campus|university\s+grad(?:uate)?|college\s+grad(?:uate)?|graduate\s+program|emerging\s+talent)\b/i.test(t)
  ) {
    return true;
  }
  if (
    /\bassociate\b/i.test(t) &&
    !/\b(director|vp|vice\s+president|partner|principal|counsel|dean|professor|budtender|retail|store|warehouse|cashier)\b/i.test(t) &&
    /\b(developer|engineer|engineering|programmer|software|web|frontend|backend|full[\s-]stack|data|analyst|qa|devops|cloud|cyber|security|it|systems|tech|technology|technical|application|support|scientist|consultant|designer|product|solution|solutions)\b/i.test(t)
  ) {
    return true;
  }
  if (
    /\b(software\s+engineer|developer|engineer|analyst|programmer|specialist|technician|administrator|consultant|scientist|designer|qa|sdet|devops|support|swe|sde|solutions?\s+engineer|solutions?\s+consultant|technical\s+solutions?\s+engineer)\s*(?:-\s*)?(?:i|1)\b/i.test(t) ||
    /\b(?:level|tier)\s*(?:i|1)\b/i.test(t)
  ) {
    return true;
  }
  return false;
};

// Helper to detect senior, lead, staff, principal, or executive titles
export const isSeniorOrStaffTitle = (title: string): boolean => {
  const t = (title || '').toLowerCase();
  if (
    /\b(staff|senior|sr\.?|principal|lead|tech\s+lead|team\s+lead|manager|director|vp|vice\s+president|head\s+of|distinguished|fellow|partner|chief|cto|cio)\b/i.test(t) ||
    /\b(?:enterprise|principal|senior|sr\.?|lead|chief|staff|head)\s+(?:[\w-]+\s+)?architect\b/i.test(t)
  ) {
    if (!/\b(junior|jr\.?|entry[\s-]level|intern|apprentice)\b/i.test(t)) {
      return true;
    }
  }
  if (hasExplicitJuniorTitle(t)) {
    return false;
  }
  return (
    /\b(iii|iv|v|vi)\b/i.test(t) ||
    /\b(?:engineer|developer|programmer|analyst|specialist|scientist|technician|level|tier|swe|sde)\s*(?:-\s*)?(?:3|4|5|6)\b/i.test(t)
  );
};

// Strip company history blurbs and age requirements before checking candidate experience
export const cleanExperienceText = (desc: string): string => {
  return (desc || '')
    .toLowerCase()
    .replace(/\b(?:must\s+be\s+|at\s+least\s+)?\d{2}\s*(?:years?|yrs?)\s+of\s+age\b/gi, '')
    .replace(
      /\b(?:company|team|organization|firm|business|industry|leader|legacy|history|combined)\s+(?:with|of|for|celebrating|bringing)\s+(?:more\s+than\s+|over\s+)?\d+\+?\s*(?:years?|yrs?)\b/gi,
      ''
    )
    .replace(/\b(?:more\s+than|over)\s+(?:1[5-9]|[2-9]\d)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:experience|exp)?\b/gi, '');
};

// Helper to detect high experience requirements (e.g. 6+, 7+, 8+, 10+, 12+ years)
export const requiresSeniorExperience = (desc: string): boolean => {
  const t = cleanExperienceText(desc);
  if (
    /\b(?:(?:minimum|at\s+least|over|requires?)\s+(?:of\s+)?)?([6-9]|1[0-5])\s*\+?\s*(?:(?:to|-|–|—)\s*\d+\s*)?(?:years?|yrs?)\s+(?:of\s+)?(?:[\w/-]+\s+){0,3}?(?:experience|exp|hands-on|background|development|engineering|programming)\b/i.test(t)
  ) {
    if (!/\b[0-3]\s*(?:to|-|–|—)\s*[4-7]\s*(?:years?|yrs?)\b/i.test(t)) {
      return true;
    }
  }
  if (/\b(6-8|6-10|7-10|8-10|8-12|10-15)\s*(?:years?|yrs?)\b/i.test(t)) {
    return true;
  }
  return false;
};

// Helper to detect mid or senior experience requirements (4+, 5+ years) that disqualify entry level
export const requiresMidOrSeniorExperience = (desc: string): boolean => {
  const t = cleanExperienceText(desc);
  // If the posting explicitly specifies entry-level requirements (0-2, 1-3 years), do not let preferred 4+ years disqualify
  const hasEntryReq =
    /\b[0-3]\s*(?:to|-|–|—)\s*[1-3]\s*(?:years?|yrs?)\b/i.test(t) ||
    /\b[0-2]\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:[\w/-]+\s+){0,3}?(?:experience|exp)\b/i.test(t);
  if (hasEntryReq) {
    return false;
  }

  if (
    /\b(?:(?:minimum|at\s+least|over|requires?)\s+(?:of\s+)?)?([4-9]|1[0-5])\s*\+?\s*(?:(?:to|-|–|—)\s*\d+\s*)?(?:years?|yrs?)\s+(?:of\s+)?(?:[\w/-]+\s+){0,3}?(?:experience|exp|hands-on|background|development|engineering|programming)\b/i.test(t)
  ) {
    if (!/\b[0-2]\s*(?:to|-|–|—)\s*[1-4]\s*(?:years?|yrs?)\b/i.test(t)) {
      return true;
    }
  }
  if (/\b(4-6|4-7|5-7|5-8)\s*(?:years?|yrs?)\b/i.test(t)) {
    return true;
  }
  return requiresSeniorExperience(desc);
};

export const matchesOption = (optionId: string, fullText: string, job: DiscoveredJob): boolean => {
  const loc = (job.location || '').toLowerCase();
  const title = (job.title || '').toLowerCase();
  const workplace = (job.workplace_type || '').toLowerCase();

  switch (optionId) {
    // Experience Level
    case 'junior': {
      // 1. Strict Exclusions for Entry Level:
      // A) Title cannot be senior, staff, lead, principal, manager, architect, Level 3+
      if (isSeniorOrStaffTitle(title)) {
        return false;
      }
      // B) Explicit Mid-Level / Level II / 2 in title is mid-level, not junior
      if (
        !hasExplicitJuniorTitle(title) &&
        (/\b(mid[\s-]level|intermediate|ii)\b/i.test(title) ||
          /\b(?:engineer|developer|programmer|analyst|specialist|scientist|technician|level|tier|swe|sde)\s*(?:-\s*)?2\b/i.test(title))
      ) {
        return false;
      }

      // 2. Explicit Junior Title Match (trusted immediately unless senior title)
      if (hasExplicitJuniorTitle(title)) {
        return true;
      }

      // 3. Description & Salary Exclusions for untitled roles:
      if (requiresMidOrSeniorExperience(fullText)) {
        return false;
      }
      if ((job.salary_min && job.salary_min >= 170000) || (job.salary_max && job.salary_max >= 195000)) {
        return false;
      }

      // Filter out mentorship phrasing false-positives (e.g., 'mentor junior developers')
      const cleanDesc = fullText
        .replace(
          /\b(?:mentor|mentoring|mentors|lead|leading|leads|coach|coaching|coaches|supervise|supervising|guide|guiding)\s+(?:and\s+\w+\s+)?(?:to\s+)?(?:junior|entry|intern|early[\s-]career)\b/gi,
          ''
        )
        .replace(/\bgraduate\s+degree\b/gi, ''); // "graduate degree" means MS/PhD, not entry-level

      if (
        /\b(junior|jr\.?|entry[\s-]level|entrylevel|new\s+grad(?:uate)?|recent\s+grad(?:uate)?|fresh\s+grad(?:uate)?|early[\s-]career|earlycareer|apprentice|apprenticeship|intern|internship|trainee|campus\s+hire|rotational\s+program|university\s+grad(?:uate)?|college\s+grad(?:uate)?|bootcamp|associate)\b/i.test(
          cleanDesc
        ) ||
        /\b(software\s+engineer|developer|engineer|analyst|programmer|specialist|technician|solutions?\s+engineer|solutions?\s+consultant)\s+(?:i|1)\b/i.test(cleanDesc) ||
        /\b(?:level|tier)\s+(?:i|1)\b/i.test(cleanDesc) ||
        /\b[0-3]\s*(?:to|-|–|—)\s*[1-4]\s*(?:years?|yrs?)\b/i.test(cleanDesc) ||
        /\b[0-3]\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:[\w/-]+\s+){0,4}?(?:experience|exp|hands-on|development|engineering|technical|customer|sales|support|consulting|saas|cloud)\b/i.test(
          cleanDesc
        ) ||
        /\b(?:minimum|at\s+least|up\s+to|under|less\s+than|no\s+more\s+than)\s+(?:of\s+)?[1-3]\s*(?:years?|yrs?)\b/i.test(cleanDesc) ||
        /\b(?:no\s+(?:prior\s+)?experience\s+required|little\s+to\s+no\s+experience|willing\s+to\s+train|on-the-job\s+training|on-job-training)\b/i.test(cleanDesc)
      ) {
        return true;
      }

      // Entry-level compensation band signal when job title is clearly a technical/software/solutions role
      const isTechTitle =
        /\b(developer|engineer|programmer|software|web|frontend|front-end|backend|back-end|full[\s-]stack|data|analyst|qa|devops|cloud|cyber|security|it|systems|network|ai|ml|solution|solutions)\b/i.test(
          title
        );
      if (isTechTitle) {
        if (job.salary_max && job.salary_max >= 45000 && job.salary_max <= 155000) {
          return true;
        }
        if (
          job.salary_min &&
          job.salary_min >= 45000 &&
          job.salary_min <= 135000 &&
          (!job.salary_max || job.salary_max <= 180000)
        ) {
          return true;
        }
      }

      return false;
    }

    case 'mid': {
      // 1. Strict Exclusions for Mid Level:
      // A) Title cannot be senior, staff, lead, principal, manager, Level 3+
      if (isSeniorOrStaffTitle(title)) {
        return false;
      }
      // B) Title cannot be junior, entry, intern
      if (/\b(junior|jr\.?|entry|intern|internship|apprentice)\b/i.test(title)) {
        return false;
      }
      // C) Cannot require 6+, 7+, 8+, 10+ years senior experience (unless it also explicitly accepts 2-4 or 3-5 years)
      if (requiresSeniorExperience(fullText)) {
        const hasMidExpRequirement = /\b([1-4])\+?\s*(?:(?:to|-|–|—)\s*[3-5]\s*)?(?:years?|yrs?)\s+(?:of\s+)?(?:[\w/-]+\s+){0,3}?(?:experience|exp|hands-on|background)\b/i.test(fullText);
        if (!hasMidExpRequirement) {
          return false;
        }
      }
      // D) High salary ceiling for mid-level:
      // Top-tier companies (OpenAI, Stripe, Datadog) pay mid-level Solutions Engineers $180k-$260k base.
      // Only reject if starting salary is strictly executive level (e.g. >= $285k)
      if (job.salary_min && job.salary_min >= 285000 && !/\b(mid|intermediate|ii|2)\b/i.test(title)) {
        return false;
      }

      // 2. Positive Matching:
      return (
        fullText.includes('mid-level') ||
        fullText.includes('mid level') ||
        fullText.includes('intermediate') ||
        fullText.includes('2-5 years') ||
        fullText.includes('3-5 years') ||
        fullText.includes('2-4 years') ||
        fullText.includes('3-6 years') ||
        /\b(ii|2)\b/i.test(title) ||
        (!isSeniorOrStaffTitle(title) && !/\b(junior|jr\.?|entry|intern|apprentice)\b/i.test(title))
      );
    }

    case 'senior': {
      return (
        title.includes('senior') ||
        /\bsr\.?\b/i.test(title) ||
        fullText.includes('senior engineer') ||
        fullText.includes('senior developer') ||
        fullText.includes('5+ years') ||
        fullText.includes('6+ years') ||
        fullText.includes('7+ years') ||
        fullText.includes('8+ years') ||
        fullText.includes('10+ years') ||
        requiresSeniorExperience(fullText)
      );
    }

    case 'lead': {
      return (
        title.includes('lead') ||
        title.includes('staff') ||
        title.includes('principal') ||
        title.includes('architect') ||
        title.includes('distinguished') ||
        fullText.includes('tech lead') ||
        fullText.includes('team lead') ||
        fullText.includes('staff engineer') ||
        fullText.includes('principal engineer')
      );
    }

    case 'manager': {
      return (
        title.includes('manager') ||
        title.includes('director') ||
        title.includes('vp') ||
        title.includes('head of') ||
        fullText.includes('engineering manager')
      );
    }

    // Languages & Core Tech
    case 'python':
      return (
        fullText.includes('python') ||
        fullText.includes('django') ||
        fullText.includes('fastapi') ||
        fullText.includes('flask') ||
        fullText.includes('pytorch')
      );
    case 'javascript':
      return fullText.includes('javascript') || /\bjs\b/i.test(fullText);
    case 'typescript':
      return fullText.includes('typescript') || /\bts\b/i.test(fullText);
    case 'react':
      return fullText.includes('react') || fullText.includes('next.js') || fullText.includes('nextjs');
    case 'nodejs':
      return (
        fullText.includes('node.js') ||
        fullText.includes('nodejs') ||
        /\bnode\b/i.test(fullText) ||
        fullText.includes('express')
      );
    case 'golang':
      return fullText.includes('golang') || /\bgo\b/i.test(title) || /\bgolang\b/i.test(fullText);
    case 'java':
      return (/\bjava\b/i.test(fullText) && !fullText.includes('javascript')) || fullText.includes('spring boot');
    case 'csharp':
      return (
        fullText.includes('c#') ||
        fullText.includes('.net') ||
        fullText.includes('dotnet') ||
        fullText.includes('csharp')
      );
    case 'cpp':
      return fullText.includes('c++') || fullText.includes('cpp') || /\bc\b/i.test(title);
    case 'rust':
      return /\brust\b/i.test(fullText) || fullText.includes('cargo');
    case 'sql':
      return (
        fullText.includes('sql') ||
        fullText.includes('postgres') ||
        fullText.includes('postgresql') ||
        fullText.includes('mysql') ||
        fullText.includes('database')
      );
    case 'aws':
      return (
        fullText.includes('aws') ||
        fullText.includes('cloud') ||
        fullText.includes('azure') ||
        fullText.includes('gcp') ||
        fullText.includes('kubernetes') ||
        fullText.includes('terraform')
      );
    case 'active_directory':
      return (
        fullText.includes('active directory') ||
        fullText.includes('azure ad') ||
        fullText.includes('entra') ||
        fullText.includes('ldap') ||
        fullText.includes('identity') ||
        fullText.includes('iam')
      );
    case 'm365':
      return (
        fullText.includes('m365') ||
        fullText.includes('microsoft 365') ||
        fullText.includes('office 365') ||
        fullText.includes('exchange') ||
        fullText.includes('intune') ||
        fullText.includes('teams')
      );
    case 'servicenow':
      return (
        fullText.includes('servicenow') ||
        fullText.includes('dynamics 365') ||
        fullText.includes('dynamics') ||
        fullText.includes('ticketing') ||
        fullText.includes('itsm') ||
        fullText.includes('jira service')
      );
    case 'linux_admin':
      return (
        fullText.includes('linux') ||
        fullText.includes('ubuntu') ||
        fullText.includes('debian') ||
        fullText.includes('bash') ||
        fullText.includes('red hat') ||
        fullText.includes('centos') ||
        fullText.includes('shell')
      );
    case 'networking':
      return (
        fullText.includes('tcp/ip') ||
        fullText.includes('vpn') ||
        fullText.includes('dns') ||
        fullText.includes('dhcp') ||
        fullText.includes('lan/wan') ||
        fullText.includes('lan') ||
        fullText.includes('wan') ||
        fullText.includes('firewall') ||
        fullText.includes('wi-fi') ||
        fullText.includes('wifi') ||
        fullText.includes('router') ||
        fullText.includes('switch')
      );

    // Role & Discipline
    case 'it_support':
      return (
        fullText.includes('it support') ||
        fullText.includes('technical support') ||
        fullText.includes('tech support') ||
        fullText.includes('help desk') ||
        fullText.includes('helpdesk') ||
        fullText.includes('desktop support') ||
        fullText.includes('service desk') ||
        fullText.includes('field technician') ||
        fullText.includes('support specialist') ||
        fullText.includes('it technician') ||
        fullText.includes('endpoint support')
      );
    case 'sysadmin':
      return (
        fullText.includes('sysadmin') ||
        fullText.includes('systems administrator') ||
        fullText.includes('system administrator') ||
        fullText.includes('systems admin') ||
        fullText.includes('system admin') ||
        fullText.includes('endpoint administrator') ||
        fullText.includes('it administrator') ||
        fullText.includes('windows administrator')
      );
    case 'network':
      return (
        fullText.includes('network') ||
        fullText.includes('noc') ||
        fullText.includes('lan/wan') ||
        fullText.includes('cisco') ||
        fullText.includes('firewall') ||
        fullText.includes('router') ||
        fullText.includes('switch') ||
        fullText.includes('dns') ||
        fullText.includes('dhcp') ||
        fullText.includes('vpn')
      );
    case 'fullstack':
      return fullText.includes('fullstack') || fullText.includes('full-stack') || fullText.includes('full stack');
    case 'frontend':
      return (
        fullText.includes('frontend') ||
        fullText.includes('front-end') ||
        fullText.includes('front end') ||
        fullText.includes('react') ||
        fullText.includes('vue') ||
        fullText.includes('angular') ||
        fullText.includes('ui')
      );
    case 'backend':
      return (
        fullText.includes('backend') ||
        fullText.includes('back-end') ||
        fullText.includes('back end') ||
        fullText.includes('api') ||
        fullText.includes('server') ||
        fullText.includes('microservices')
      );
    case 'devops':
      return (
        fullText.includes('devops') ||
        fullText.includes('sre') ||
        fullText.includes('infrastructure') ||
        fullText.includes('cloud engineer') ||
        fullText.includes('platform engineer') ||
        fullText.includes('ci/cd') ||
        fullText.includes('kubernetes')
      );
    case 'data_ai':
      return (
        fullText.includes('data') ||
        fullText.includes('machine learning') ||
        fullText.includes('ml') ||
        fullText.includes('ai') ||
        fullText.includes('data engineer') ||
        fullText.includes('data scientist') ||
        fullText.includes('llm')
      );
    case 'mobile':
      return (
        fullText.includes('mobile') ||
        fullText.includes('ios') ||
        fullText.includes('android') ||
        fullText.includes('react native') ||
        fullText.includes('flutter') ||
        fullText.includes('swift') ||
        fullText.includes('kotlin')
      );
    case 'security':
      return (
        fullText.includes('security') ||
        fullText.includes('cyber') ||
        fullText.includes('infosec') ||
        fullText.includes('appsec')
      );
    case 'qa':
      return (
        fullText.includes('qa') ||
        fullText.includes('quality assurance') ||
        fullText.includes('test automation') ||
        fullText.includes('testing') ||
        fullText.includes('sdet')
      );

    // Workplace & Type
    case 'remote':
      if (workplace === 'hybrid' || workplace === 'onsite' || /hybrid|onsite|on-site|in-office/i.test(loc + ' ' + title)) {
        return false;
      }
      return (
        workplace === 'remote' ||
        loc.includes('remote') ||
        title.includes('remote') ||
        fullText.includes('work from home') ||
        fullText.includes('wfh') ||
        fullText.includes('anywhere') ||
        fullText.includes('telecommute') ||
        Boolean(job.tags && job.tags.some((t) => t.toLowerCase().includes('remote')))
      );
    case 'hybrid':
      return (
        workplace === 'hybrid' ||
        loc.includes('hybrid') ||
        title.includes('hybrid') ||
        fullText.includes('flexible')
      );
    case 'onsite':
      return (
        workplace === 'onsite' ||
        workplace === 'in-office' ||
        (!loc.includes('remote') && !title.includes('remote'))
      );
    case 'fulltime':
      return (
        fullText.includes('full-time') ||
        fullText.includes('fulltime') ||
        fullText.includes('permanent')
      );
    case 'contract':
      return (
        fullText.includes('contract') ||
        fullText.includes('freelance') ||
        fullText.includes('contractor') ||
        fullText.includes('1099') ||
        fullText.includes('c2c')
      );
    case 'internship':
      return (
        fullText.includes('intern') ||
        fullText.includes('internship') ||
        fullText.includes('co-op')
      );

    default:
      return fullText.includes(optionId.toLowerCase());
  }
};

export const FILTER_SEARCH_TERMS: Record<string, string> = {
  // Experience
  junior: 'junior',
  mid: 'mid-level',
  senior: 'senior',
  lead: 'lead',
  manager: 'manager',

  // Workplace
  remote: 'remote',
  hybrid: 'hybrid',
  onsite: 'onsite',
  contract: 'contract',
  internship: 'intern',
  fulltime: 'full-time',

  // Role
  it_support: 'it support',
  sysadmin: 'systems administrator',
  backend: 'backend developer',
  data_ai: 'data pipeline',
  network: 'network technician',
  security: 'cybersecurity',
  fullstack: 'full stack',
  frontend: 'frontend',
  devops: 'devops',
  mobile: 'mobile',
  qa: 'qa',

  // Tech / Language
  python: 'python',
  sql: 'sql',
  golang: 'golang',
  active_directory: 'active directory',
  m365: 'microsoft 365',
  servicenow: 'servicenow',
  linux_admin: 'linux',
  networking: 'network',
  javascript: 'javascript',
  typescript: 'typescript',
  react: 'react',
  nodejs: 'nodejs',
  java: 'java',
  csharp: 'c#',
  cpp: 'c++',
  rust: 'rust',
  aws: 'aws',
};

export const getEffectiveSearchQuery = (
  customQuery: string,
  activeFilterIds: string[],
  track: 'all' | 'software' | 'it_admin' = 'all'
): string => {
  const trimmed = customQuery.trim();
  // When a user provides an explicit search query (e.g. "Solutions Engineer"), use that pure term
  // for upstream board search engines so queries aren't polluted with experience terms like "junior"
  // which causes external scrapers (Indeed, LinkedIn, Glassdoor, ZipRecruiter) to return 0 or very few results.
  if (trimmed) {
    return trimmed;
  }

  const parts: string[] = [];

  // 1. Experience keywords
  const expFilters = activeFilterIds.filter((id) =>
    ['junior', 'mid', 'senior', 'lead', 'manager'].includes(id)
  );
  if (expFilters.length > 0) {
    parts.push(FILTER_SEARCH_TERMS[expFilters[0]] || expFilters[0]);
  }

  // 2. Tech / Language keywords
  const langFilters = activeFilterIds.filter((id) =>
    [
      'python', 'sql', 'golang', 'active_directory', 'm365', 'servicenow',
      'linux_admin', 'networking', 'javascript', 'typescript', 'react',
      'nodejs', 'java', 'csharp', 'cpp', 'rust', 'aws'
    ].includes(id)
  );
  if (langFilters.length > 0) {
    parts.push(FILTER_SEARCH_TERMS[langFilters[0]] || langFilters[0]);
  }

  // 3. Role keywords
  const roleFilters = activeFilterIds.filter((id) =>
    [
      'it_support', 'sysadmin', 'backend', 'data_ai', 'network', 'security',
      'fullstack', 'frontend', 'devops', 'mobile', 'qa'
    ].includes(id)
  );
  if (roleFilters.length > 0) {
    parts.push(FILTER_SEARCH_TERMS[roleFilters[0]] || roleFilters[0]);
  } else if (langFilters.length === 0) {
    if (track === 'it_admin') {
      parts.push('it support');
    } else {
      parts.push('developer');
    }
  }

  // 4. Workplace keywords (e.g. remote)
  const wpFilters = activeFilterIds.filter((id) =>
    ['remote', 'hybrid', 'contract', 'internship'].includes(id)
  );
  if (wpFilters.length > 0) {
    parts.push(FILTER_SEARCH_TERMS[wpFilters[0]] || wpFilters[0]);
  }

  const fallback = track === 'it_admin' ? 'it support' : (track === 'software' ? 'developer' : '');
  return parts.join(' ').trim() || fallback;
};
