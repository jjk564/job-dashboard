import React, { useState, useEffect, useMemo, useRef } from 'react';
import {
  Briefcase,
  ChevronLeft,
  ChevronRight,
  Compass,
  Eye,
  EyeOff,
  RefreshCw,
} from 'lucide-react';
import { DiscoveredJob, Job } from '../../types';
import { api } from '../../api/client';
import { checkJobLocationMatchesRange } from '../../utils/locationMatcher';
import {
  findMatchingPipelineJob,
  parseSalaryStringToAnnual,
} from './discoveryUtils';
import {
  ALL_FILTER_OPTIONS,
  FILTER_GROUPS,
  getEffectiveSearchQuery,
  matchesOption,
} from './discoveryFilters';
import { DiscoverySidebar } from './DiscoverySidebar';
import { DiscoverySearchHeader } from './DiscoverySearchHeader';
import { DiscoveryJobCard } from './DiscoveryJobCard';
import { HiddenUndoToast, ManageHiddenModal } from './ManageHiddenModal';

export {
  PIPELINE_STATUS_LABELS,
  findMatchingPipelineJob,
  formatSalaryBadge,
  normalizeJobText,
  normalizeUrl,
  parseSalaryStringToAnnual,
} from './discoveryUtils';
export type { FilterGroupConfig, FilterOption } from './discoveryFilters';

export interface JobDiscoveryProps {
  pipelineJobs?: Job[];
  onJobAdded: (job: Job) => void;
  onOpenSettings?: (tab?: 'ai' | 'hidden') => void;
}

export const JobDiscovery: React.FC<JobDiscoveryProps> = ({ pipelineJobs, onJobAdded, onOpenSettings }) => {
  const [internalPipelineJobs, setInternalPipelineJobs] = useState<Job[]>([]);
  const [hidePipelineJobs, setHidePipelineJobs] = useState<boolean>(() => {
    try {
      const stored = localStorage.getItem('job_pulse_hide_pipeline_jobs');
      return stored !== null ? JSON.parse(stored) : true;
    } catch {
      return true;
    }
  });

  const toggleHidePipelineJobs = () => {
    const nextVal = !hidePipelineJobs;
    setHidePipelineJobs(nextVal);
    try {
      localStorage.setItem('job_pulse_hide_pipeline_jobs', JSON.stringify(nextVal));
    } catch (err) {
      console.error('Failed to save hidePipelineJobs preference:', err);
    }
  };

  // Fetch pipeline jobs on mount to guarantee fresh pipeline data
  useEffect(() => {
    const syncPipeline = async () => {
      try {
        const data = await api.getJobs();
        setInternalPipelineJobs(data);
      } catch (err) {
        console.error('Failed to fetch pipeline jobs in Discovery:', err);
      }
    };
    syncPipeline();
  }, []);

  const allPipelineJobs = useMemo(() => {
    const combined = [...(pipelineJobs || []), ...internalPipelineJobs];
    const seen = new Set<number>();
    return combined.filter((j) => {
      if (seen.has(j.id)) return false;
      seen.add(j.id);
      return true;
    });
  }, [pipelineJobs, internalPipelineJobs]);

  const [query, setQuery] = useState<string>(() => {
    return localStorage.getItem('job_pulse_discover_query') || '';
  });
  const [selectedFilters, setSelectedFilters] = useState<string[]>(() => {
    try {
      const raw = localStorage.getItem('job_pulse_discover_filters');
      return raw ? JSON.parse(raw) : [];
    } catch {
      return [];
    }
  });
  const [selectedSource, setSelectedSource] = useState<string>(() => {
    return localStorage.getItem('job_pulse_discover_source') || 'all';
  });
  const [activeTrack, setActiveTrack] = useState<'all' | 'software' | 'it_admin'>(() => {
    const saved = localStorage.getItem('job_pulse_discover_track');
    return saved === 'software' || saved === 'it_admin' ? saved : 'all';
  });
  const [usOnly, setUsOnly] = useState<boolean>(() => {
    const saved = localStorage.getItem('job_pulse_discover_us_only');
    return saved !== null ? saved === 'true' : true;
  });
  const [isFiltersExpanded, setIsFiltersExpanded] = useState(true);
  const [loading, setLoading] = useState(false);
  const [jobs, setJobs] = useState<DiscoveredJob[]>(() => {
    try {
      const cached = sessionStorage.getItem('job_pulse_discover_cached_jobs');
      return cached ? JSON.parse(cached) : [];
    } catch {
      return [];
    }
  });
  const [addedUrls, setAddedUrls] = useState<Set<string>>(new Set());
  const [addingUrl, setAddingUrl] = useState<string | null>(null);

  useEffect(() => {
    try {
      localStorage.setItem('job_pulse_discover_query', query);
      localStorage.setItem('job_pulse_discover_filters', JSON.stringify(selectedFilters));
      localStorage.setItem('job_pulse_discover_source', selectedSource);
      localStorage.setItem('job_pulse_discover_track', activeTrack);
      localStorage.setItem('job_pulse_discover_us_only', String(usOnly));
    } catch {
      // Ignore storage errors
    }
  }, [query, selectedFilters, selectedSource, activeTrack, usOnly]);

  // Location & Radius Filtering State (persisted in localStorage)
  const [searchLocation, setSearchLocation] = useState<string>(() => {
    return localStorage.getItem('job_pulse_search_location') || '';
  });
  const [searchRadius, setSearchRadius] = useState<number>(() => {
    const saved = localStorage.getItem('job_pulse_search_radius');
    return saved !== null ? Number(saved) : 25; // default 25 miles
  });
  const [includeRemote, setIncludeRemote] = useState<boolean>(() => {
    const saved = localStorage.getItem('job_pulse_include_remote');
    return saved !== null ? saved === 'true' : true; // default true
  });
  const [profileLocation, setProfileLocation] = useState<string>('');
  const [detectingLocation, setDetectingLocation] = useState<boolean>(false);

  // Salary / Hourly Compensation Filter State (persisted in localStorage)
  const [salaryRateType, setSalaryRateType] = useState<'annual' | 'hourly'>(() => {
    return (localStorage.getItem('job_pulse_salary_rate_type') as 'annual' | 'hourly') || 'annual';
  });
  const [minSalary, setMinSalary] = useState<number>(() => {
    const saved = localStorage.getItem('job_pulse_min_salary');
    return saved !== null ? Number(saved) : 0; // 0 = no minimum
  });
  const [includeUnlistedSalary, setIncludeUnlistedSalary] = useState<boolean>(() => {
    const saved = localStorage.getItem('job_pulse_include_unlisted_salary');
    return saved !== null ? saved === 'true' : true; // default true
  });
  const [profileSalary, setProfileSalary] = useState<string>('');

  // Map of discovered job URL -> matching pipeline Job
  const pipelineMatchMap = useMemo(() => {
    const map = new Map<string, Job>();
    for (const job of jobs) {
      const match = findMatchingPipelineJob(job, allPipelineJobs);
      if (match) {
        map.set(job.url, match);
      }
    }
    return map;
  }, [jobs, allPipelineJobs]);

  // Count of discovered jobs that match pipeline
  const inPipelineCount = useMemo(() => {
    return pipelineMatchMap.size;
  }, [pipelineMatchMap]);

  // Hidden Jobs State (persisted in localStorage)
  const [hiddenJobsMap, setHiddenJobsMap] = useState<Record<string, DiscoveredJob & { hiddenAt: string }>>(() => {
    try {
      const raw = localStorage.getItem('job_pulse_hidden_jobs');
      return raw ? JSON.parse(raw) : {};
    } catch {
      return {};
    }
  });

  // Blocked Companies & Recruiters (persisted in localStorage)
  const [blockedCompanies, setBlockedCompanies] = useState<string[]>(() => {
    try {
      const raw = localStorage.getItem('job_pulse_blocked_companies');
      return raw ? JSON.parse(raw) : [];
    } catch {
      return [];
    }
  });

  const [showHiddenOnly, setShowHiddenOnly] = useState(false);
  const [isManageHiddenOpen, setIsManageHiddenOpen] = useState(false);
  const [toastJob, setToastJob] = useState<DiscoveredJob | null>(null);

  // Pagination State (Limit 30 listings per page)
  const ITEMS_PER_PAGE = 30;
  const [currentPage, setCurrentPage] = useState(1);
  const mainScrollRef = useRef<HTMLElement | null>(null);

  const debounceTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const queryDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const toastTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const fetchSequenceRef = useRef<number>(0);
  const lastFetchedQueryRef = useRef<string>('');

  const hiddenUrls = useMemo(() => new Set(Object.keys(hiddenJobsMap)), [hiddenJobsMap]);
  const hiddenCount = hiddenUrls.size;

  const saveHiddenMap = (newMap: Record<string, DiscoveredJob & { hiddenAt: string }>) => {
    setHiddenJobsMap(newMap);
    try {
      localStorage.setItem('job_pulse_hidden_jobs', JSON.stringify(newMap));
      window.dispatchEvent(new Event('job_pulse_storage_updated'));
    } catch (err) {
      console.error('Failed to save hidden jobs to localStorage:', err);
    }
  };

  // Sync hidden jobs and company blacklist whenever modified from Settings modal or other components
  useEffect(() => {
    const handleStorageUpdate = () => {
      try {
        const rawHidden = localStorage.getItem('job_pulse_hidden_jobs');
        setHiddenJobsMap(rawHidden ? JSON.parse(rawHidden) : {});
        const rawBlocked = localStorage.getItem('job_pulse_blocked_companies');
        setBlockedCompanies(rawBlocked ? JSON.parse(rawBlocked) : []);
      } catch (err) {
        console.error('Failed to sync storage:', err);
      }
    };

    window.addEventListener('storage', handleStorageUpdate);
    window.addEventListener('job_pulse_storage_updated', handleStorageUpdate);
    return () => {
      window.removeEventListener('storage', handleStorageUpdate);
      window.removeEventListener('job_pulse_storage_updated', handleStorageUpdate);
    };
  }, []);

  const handleHideJob = (job: DiscoveredJob) => {
    const updated = {
      ...hiddenJobsMap,
      [job.url]: {
        ...job,
        hiddenAt: new Date().toISOString(),
      },
    };
    saveHiddenMap(updated);

    if (toastTimeoutRef.current) clearTimeout(toastTimeoutRef.current);
    setToastJob(job);
    toastTimeoutRef.current = setTimeout(() => {
      setToastJob(null);
    }, 6000);
  };

  const handleUnhideJob = (jobUrl: string) => {
    const updated = { ...hiddenJobsMap };
    delete updated[jobUrl];
    saveHiddenMap(updated);
  };

  const handleUnhideAll = () => {
    saveHiddenMap({});
    setShowHiddenOnly(false);
    setIsManageHiddenOpen(false);
  };

  const handleUndoHide = () => {
    if (toastJob) {
      handleUnhideJob(toastJob.url);
      setToastJob(null);
    }
  };

  const fetchJobs = async (
    searchQuery: string = query,
    source: string = selectedSource,
    isUsOnly: boolean = usOnly,
    loc: string = searchLocation,
    rad: number = searchRadius,
    incRemote: boolean = includeRemote,
    minSal: number = minSalary,
    incUnlisted: boolean = includeUnlistedSalary,
    forceRefresh: boolean = false
  ) => {
    const currentFetchId = ++fetchSequenceRef.current;
    lastFetchedQueryRef.current = searchQuery.trim();
    if (jobs.length === 0 || forceRefresh) {
      setLoading(true);
    }
    try {
      const adzunaId = localStorage.getItem('job_pulse_adzuna_app_id') || undefined;
      const adzunaKey = localStorage.getItem('job_pulse_adzuna_app_key') || undefined;
      const requiresFallback = ['indeed', 'glassdoor', 'ziprecruiter'].includes(source.toLowerCase());
      const effectiveQuery =
        searchQuery.trim() || (requiresFallback ? (activeTrack === 'it_admin' ? 'it support' : 'developer') : '');
      const effectiveRad = rad > 0 ? rad : undefined;
      const effectiveLoc = loc.trim() ? loc.trim() : undefined;
      const results = await api.searchDiscoveredJobs(
        effectiveQuery,
        source,
        adzunaId,
        adzunaKey,
        isUsOnly,
        effectiveLoc,
        effectiveRad,
        incRemote,
        minSal > 0 ? minSal : undefined,
        incUnlisted,
        forceRefresh
      );
      if (currentFetchId === fetchSequenceRef.current) {
        setJobs(results);
        try {
          sessionStorage.setItem('job_pulse_discover_cached_jobs', JSON.stringify(results));
        } catch {
          // Ignore sessionStorage quota errors
        }
      }
    } catch (err) {
      if (currentFetchId === fetchSequenceRef.current) {
        console.error('Failed to search jobs:', err);
      }
    } finally {
      if (currentFetchId === fetchSequenceRef.current) {
        setLoading(false);
      }
    }
  };

  useEffect(() => {
    const savedLoc = localStorage.getItem('job_pulse_search_location') || '';
    const savedRad = localStorage.getItem('job_pulse_search_radius');
    const radNum = savedRad !== null ? Number(savedRad) : 25;
    const savedIncRemote = localStorage.getItem('job_pulse_include_remote');
    const incRemoteBool = savedIncRemote !== null ? savedIncRemote === 'true' : true;
    const initialEffectiveQuery = getEffectiveSearchQuery(query, selectedFilters, activeTrack);

    fetchJobs(initialEffectiveQuery, selectedSource, usOnly, savedLoc, radNum, incRemoteBool, minSalary, includeUnlistedSalary);

    // Load profile location & compensation for quick suggestions
    api
      .getProfile()
      .then((prof) => {
        if (prof && prof.location) {
          setProfileLocation(prof.location);
        }
        if (prof && prof.desired_salary) {
          setProfileSalary(prof.desired_salary);
        }
      })
      .catch(() => {});

    return () => {
      if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
      if (queryDebounceRef.current) clearTimeout(queryDebounceRef.current);
      if (toastTimeoutRef.current) clearTimeout(toastTimeoutRef.current);
    };
  }, []);

  const handleLocationChange = (newLoc: string) => {
    setSearchLocation(newLoc);
    localStorage.setItem('job_pulse_search_location', newLoc);
  };

  const handleRadiusChange = (newRad: number) => {
    setSearchRadius(newRad);
    localStorage.setItem('job_pulse_search_radius', String(newRad));
    if (searchLocation.trim()) {
      const effectiveQuery = getEffectiveSearchQuery(query, selectedFilters);
      fetchJobs(effectiveQuery, selectedSource, usOnly, searchLocation, newRad, includeRemote);
    }
  };

  const handleIncludeRemoteToggle = () => {
    const nextVal = !includeRemote;
    setIncludeRemote(nextVal);
    localStorage.setItem('job_pulse_include_remote', String(nextVal));
    const effectiveQuery = getEffectiveSearchQuery(query, selectedFilters);
    fetchJobs(effectiveQuery, selectedSource, usOnly, searchLocation, searchRadius, nextVal);
  };

  const handleClearLocation = () => {
    setSearchLocation('');
    localStorage.removeItem('job_pulse_search_location');
    const effectiveQuery = getEffectiveSearchQuery(query, selectedFilters);
    fetchJobs(effectiveQuery, selectedSource, usOnly, '', searchRadius, includeRemote);
  };

  const handleDetectLocation = () => {
    if (!navigator.geolocation) {
      alert('Geolocation is not supported by your browser.');
      return;
    }
    setDetectingLocation(true);
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        try {
          const { latitude, longitude } = pos.coords;
          const res = await fetch(
            `https://nominatim.openstreetmap.org/reverse?format=json&lat=${latitude}&lon=${longitude}&zoom=10`
          );
          let locStr = '';
          if (res.ok) {
            const data = await res.json();
            const addr = data.address || {};
            const city = addr.city || addr.town || addr.village || addr.county || '';
            const state = addr.state || '';
            locStr = city && state ? `${city}, ${state}` : city || state || `${latitude.toFixed(2)}, ${longitude.toFixed(2)}`;
          } else {
            locStr = `${latitude.toFixed(2)}, ${longitude.toFixed(2)}`;
          }
          if (locStr) {
            setSearchLocation(locStr);
            localStorage.setItem('job_pulse_search_location', locStr);
            const effectiveQuery = getEffectiveSearchQuery(query, selectedFilters);
            fetchJobs(effectiveQuery, selectedSource, usOnly, locStr, searchRadius, includeRemote);
          }
        } catch (err) {
          console.error('Failed to reverse geocode:', err);
        } finally {
          setDetectingLocation(false);
        }
      },
      (err) => {
        console.warn('Geolocation error:', err);
        setDetectingLocation(false);
        alert('Could not determine your location automatically. Please type your city or ZIP code.');
      },
      { timeout: 8000 }
    );
  };

  const handleQueryChange = (val: string) => {
    setQuery(val);
    if (queryDebounceRef.current) {
      clearTimeout(queryDebounceRef.current);
    }
    const trimmed = val.trim();
    // Debounce live fetch when user pauses typing
    queryDebounceRef.current = setTimeout(() => {
      const effective = getEffectiveSearchQuery(trimmed, selectedFilters);
      fetchJobs(effective, selectedSource, usOnly, searchLocation, searchRadius, includeRemote, minSalary, includeUnlistedSalary);
    }, 550);
  };

  const handleClearQuery = () => {
    setQuery('');
    const effective = getEffectiveSearchQuery('', selectedFilters);
    fetchJobs(effective, selectedSource, usOnly, searchLocation, searchRadius, includeRemote);
  };

  const handleFilterToggle = (filterId: string) => {
    const nextFilters = selectedFilters.includes(filterId)
      ? selectedFilters.filter((id) => id !== filterId)
      : [...selectedFilters, filterId];
    setSelectedFilters(nextFilters);

    const trimmedQuery = query.trim();
    if (trimmedQuery && trimmedQuery.toLowerCase() !== lastFetchedQueryRef.current.toLowerCase()) {
      if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
      if (queryDebounceRef.current) clearTimeout(queryDebounceRef.current);
      const effectiveQuery = getEffectiveSearchQuery(trimmedQuery, nextFilters);
      fetchJobs(effectiveQuery, selectedSource, usOnly, searchLocation, searchRadius, includeRemote, minSalary, includeUnlistedSalary);
      return;
    }

    if (!trimmedQuery) {
      if (debounceTimerRef.current) {
        clearTimeout(debounceTimerRef.current);
      }
      debounceTimerRef.current = setTimeout(() => {
        const effectiveQuery = getEffectiveSearchQuery('', nextFilters);
        fetchJobs(effectiveQuery, selectedSource, usOnly, searchLocation, searchRadius, includeRemote, minSalary, includeUnlistedSalary);
      }, 450);
    }
  };

  const handleClearGroup = (groupId: string) => {
    const group = FILTER_GROUPS.find((g) => g.id === groupId);
    if (!group) return;
    const groupOptionIds = new Set(group.options.map((o) => o.id));
    const nextFilters = selectedFilters.filter((id) => !groupOptionIds.has(id));
    setSelectedFilters(nextFilters);

    const trimmedQuery = query.trim();
    if (trimmedQuery && trimmedQuery.toLowerCase() !== lastFetchedQueryRef.current.toLowerCase()) {
      if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
      if (queryDebounceRef.current) clearTimeout(queryDebounceRef.current);
      const effectiveQuery = getEffectiveSearchQuery(trimmedQuery, nextFilters);
      fetchJobs(effectiveQuery, selectedSource, usOnly, searchLocation, searchRadius, includeRemote, minSalary, includeUnlistedSalary);
      return;
    }

    if (!trimmedQuery) {
      if (debounceTimerRef.current) {
        clearTimeout(debounceTimerRef.current);
      }
      debounceTimerRef.current = setTimeout(() => {
        const effectiveQuery = getEffectiveSearchQuery('', nextFilters);
        fetchJobs(effectiveQuery, selectedSource, usOnly, searchLocation, searchRadius, includeRemote, minSalary, includeUnlistedSalary);
      }, 450);
    }
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
    }
    if (queryDebounceRef.current) {
      clearTimeout(queryDebounceRef.current);
    }
    const effectiveQuery = getEffectiveSearchQuery(query, selectedFilters);
    fetchJobs(effectiveQuery, selectedSource, usOnly, searchLocation, searchRadius, includeRemote, minSalary, includeUnlistedSalary, true);
  };

  const handleSourceSelect = (sourceId: string) => {
    const nextSource = selectedSource === sourceId && sourceId !== 'all' ? 'all' : sourceId;
    setSelectedSource(nextSource);
    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
    }
    const effectiveQuery = getEffectiveSearchQuery(query, selectedFilters);
    fetchJobs(effectiveQuery, nextSource, usOnly, searchLocation, searchRadius, includeRemote);
  };

  const handleSelectTrack = (track: 'all' | 'software' | 'it_admin') => {
    setActiveTrack(track);
    let newFilters: string[] = [];
    const newQuery = '';

    if (track === 'software') {
      newFilters = ['backend'];
    } else if (track === 'it_admin') {
      newFilters = ['it_support'];
    } else {
      newFilters = [];
    }

    setSelectedFilters(newFilters);
    setQuery(newQuery);

    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
    }
    const effectiveQuery = getEffectiveSearchQuery(newQuery, newFilters, track);
    fetchJobs(effectiveQuery, selectedSource, usOnly, searchLocation, searchRadius, includeRemote);
  };

  const handleSalaryRateTypeChange = (type: 'annual' | 'hourly') => {
    setSalaryRateType(type);
    localStorage.setItem('job_pulse_salary_rate_type', type);
  };

  const handleMinSalaryChange = (val: number) => {
    const cleaned = Math.max(0, val);
    setMinSalary(cleaned);
    localStorage.setItem('job_pulse_min_salary', String(cleaned));
  };

  const handleIncludeUnlistedSalaryToggle = () => {
    const nextVal = !includeUnlistedSalary;
    setIncludeUnlistedSalary(nextVal);
    localStorage.setItem('job_pulse_include_unlisted_salary', String(nextVal));
  };

  const handleApplyProfileSalary = () => {
    if (!profileSalary) return;
    const parsed = parseSalaryStringToAnnual(profileSalary);
    if (parsed && parsed > 0) {
      handleMinSalaryChange(parsed);
    }
  };

  const handleResetFilters = () => {
    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
    }
    setQuery('');
    setSelectedFilters([]);
    setSelectedSource('all');
    setActiveTrack('all');
    setMinSalary(0);
    localStorage.removeItem('job_pulse_min_salary');
    fetchJobs('developer', 'all', usOnly, searchLocation, searchRadius, includeRemote, 0, includeUnlistedSalary);
  };

  // Compound client-side filtering:
  const filteredJobs = useMemo(() => {
    const pool = showHiddenOnly
      ? Object.values(hiddenJobsMap)
      : jobs.filter((job) => !hiddenUrls.has(job.url));

    return pool.filter((job) => {
      if (!showHiddenOnly && hidePipelineJobs && pipelineMatchMap.has(job.url)) {
        return false;
      }

      if (!showHiddenOnly && blockedCompanies.length > 0) {
        const comp = (job.company || '').toLowerCase();
        if (blockedCompanies.some((b) => b && comp.includes(b.toLowerCase()))) {
          return false;
        }
      }

      if (!showHiddenOnly && searchLocation.trim()) {
        if (!checkJobLocationMatchesRange(job, searchLocation, searchRadius, includeRemote)) {
          return false;
        }
      }

      if (!showHiddenOnly && minSalary > 0) {
        const salMin = job.salary_min;
        const salMax = job.salary_max;
        const hasSalary =
          (salMin !== undefined && salMin !== null && salMin > 0) ||
          (salMax !== undefined && salMax !== null && salMax > 0);

        if (hasSalary) {
          const effectiveMax = salMax && salMax > 0 ? salMax : (salMin ?? 0);
          if (effectiveMax < minSalary) {
            return false;
          }
        } else if (!includeUnlistedSalary) {
          return false;
        }
      }

      if (selectedSource !== 'all' && job.source.toLowerCase() !== selectedSource.toLowerCase()) {
        return false;
      }

      const titleLower = (job.title || '').toLowerCase();
      const compLower = (job.company || '').toLowerCase();
      const locLower = (job.location || '').toLowerCase();
      const descLower = (job.description || '').toLowerCase();
      const tagsStr = (job.tags || []).join(' ').toLowerCase();
      const fullText = `${titleLower} ${compLower} ${locLower} ${tagsStr} ${descLower}`;

      if (query.trim()) {
        const normalizedQ = query
          .toLowerCase()
          .trim()
          .replace(/\bentry[\s-]+level\b/g, 'junior')
          .replace(/\bnew\s+grad(?:uate)?\b/g, 'junior')
          .replace(/\brecent\s+grad(?:uate)?\b/g, 'junior')
          .replace(/\bearly[\s-]+career\b/g, 'junior')
          .replace(/\bfull[\s-]+stack\b/g, 'fullstack')
          .replace(/\bfront[\s-]+end\b/g, 'frontend')
          .replace(/\bback[\s-]+end\b/g, 'backend')
          .replace(/\bwork\s+from\s+home\b/g, 'remote')
          .replace(/[/,()"+-]/g, ' ');

        const stopWords = new Set(['and', 'or', 'the', 'for', 'with', 'in', 'level', 'role', 'position', 'job', 'jobs']);
        const words = normalizedQ
          .split(/\s+/)
          .filter((w) => w.length > 1 && !stopWords.has(w));

        const matchesAll = words.every((w) => {
          if (['junior', 'jr', 'entry', 'associate', 'intern', 'internship', 'apprentice'].includes(w)) {
            return matchesOption('junior', fullText, job);
          }
          if (['developer', 'engineer', 'dev', 'programmer', 'software', 'coder', 'engineering', 'development'].includes(w)) {
            return /\b(developer|engineer|dev|programmer|software|coder|engineering|development|swe|sde|consultant|specialist|architect)\b/i.test(fullText);
          }
          if (['solutions', 'solution'].includes(w)) {
            return /\b(solution|solutions)\b/i.test(fullText);
          }
          if (['remote', 'wfh', 'telecommute'].includes(w)) {
            return matchesOption('remote', fullText, job);
          }
          if (
            [
              'fullstack', 'frontend', 'backend', 'devops', 'python', 'javascript',
              'typescript', 'react', 'nodejs', 'golang', 'java', 'csharp', 'cpp',
              'rust', 'sql', 'aws',
            ].includes(w)
          ) {
            return matchesOption(w, fullText, job);
          }
          if (fullText.includes(w)) return true;
          if (w.endsWith('s') && fullText.includes(w.slice(0, -1))) return true;
          if (!w.endsWith('s') && fullText.includes(w + 's')) return true;
          return false;
        });
        if (!matchesAll) return false;
      }

      for (const group of FILTER_GROUPS) {
        const selectedInGroup = group.options.filter((opt) => selectedFilters.includes(opt.id));
        if (selectedInGroup.length > 0) {
          const matchesAnyInGroup = selectedInGroup.some((opt) => matchesOption(opt.id, fullText, job));
          if (!matchesAnyInGroup) {
            return false;
          }
        }
      }

      return true;
    });
  }, [
    jobs,
    hiddenJobsMap,
    hiddenUrls,
    showHiddenOnly,
    selectedSource,
    selectedFilters,
    query,
    blockedCompanies,
    hidePipelineJobs,
    pipelineMatchMap,
    searchLocation,
    searchRadius,
    includeRemote,
    minSalary,
    includeUnlistedSalary,
  ]);

  useEffect(() => {
    setCurrentPage(1);
  }, [
    query,
    selectedFilters,
    selectedSource,
    usOnly,
    showHiddenOnly,
    hidePipelineJobs,
    searchLocation,
    searchRadius,
    includeRemote,
    minSalary,
    includeUnlistedSalary,
  ]);

  const totalPages = Math.max(1, Math.ceil(filteredJobs.length / ITEMS_PER_PAGE));
  const safePage = Math.min(currentPage, totalPages);
  const startIndex = (safePage - 1) * ITEMS_PER_PAGE;
  const endIndex = Math.min(startIndex + ITEMS_PER_PAGE, filteredJobs.length);

  const paginatedJobs = useMemo(() => {
    return filteredJobs.slice(startIndex, endIndex);
  }, [filteredJobs, startIndex, endIndex]);

  const handlePageChange = (newPage: number) => {
    if (newPage < 1 || newPage > totalPages || newPage === safePage) return;
    setCurrentPage(newPage);
    mainScrollRef.current?.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const getPageNumbers = () => {
    const pages: (number | string)[] = [];
    if (totalPages <= 7) {
      for (let i = 1; i <= totalPages; i++) pages.push(i);
    } else {
      if (safePage <= 4) {
        pages.push(1, 2, 3, 4, 5, '...', totalPages);
      } else if (safePage >= totalPages - 3) {
        pages.push(1, '...', totalPages - 4, totalPages - 3, totalPages - 2, totalPages - 1, totalPages);
      } else {
        pages.push(1, '...', safePage - 1, safePage, safePage + 1, '...', totalPages);
      }
    }
    return pages;
  };

  const handleAddJob = async (job: DiscoveredJob) => {
    setAddingUrl(job.url);
    try {
      const created = await api.createJob({
        title: job.title,
        company: job.company,
        location: job.location || 'Remote',
        workplace_type: job.workplace_type || 'remote',
        url: job.url,
        salary_min: job.salary_min,
        salary_max: job.salary_max,
        salary_currency: job.salary_currency || 'USD',
        description: job.description,
        source: job.source,
        status: 'TO_APPLY',
      });
      setAddedUrls((prev) => new Set(prev).add(job.url));
      setInternalPipelineJobs((prev) => [created, ...prev]);
      onJobAdded(created);
    } catch (err) {
      console.error('Failed to add job:', err);
    } finally {
      setAddingUrl(null);
    }
  };

  return (
    <div className="flex-1 min-h-0 flex flex-col lg:flex-row h-full max-h-full overflow-hidden w-full bg-slate-900">
      <DiscoverySidebar
        isFiltersExpanded={isFiltersExpanded}
        onToggleFiltersExpanded={() => setIsFiltersExpanded(!isFiltersExpanded)}
        query={query}
        selectedFilters={selectedFilters}
        selectedSource={selectedSource}
        usOnly={usOnly}
        onToggleUsOnly={() => {
          const newVal = !usOnly;
          setUsOnly(newVal);
          fetchJobs(query.trim(), selectedSource, newVal);
        }}
        showHiddenOnly={showHiddenOnly}
        hiddenCount={hiddenCount}
        onToggleShowHiddenOnly={() => setShowHiddenOnly(!showHiddenOnly)}
        onOpenManageHidden={() => (onOpenSettings ? onOpenSettings('hidden') : setIsManageHiddenOpen(true))}
        hidePipelineJobs={hidePipelineJobs}
        inPipelineCount={inPipelineCount}
        onToggleHidePipelineJobs={toggleHidePipelineJobs}
        searchLocation={searchLocation}
        searchRadius={searchRadius}
        includeRemote={includeRemote}
        profileLocation={profileLocation}
        detectingLocation={detectingLocation}
        onLocationChange={handleLocationChange}
        onLocationEnter={() => {
          const effectiveQuery = getEffectiveSearchQuery(query, selectedFilters);
          fetchJobs(effectiveQuery, selectedSource, usOnly, searchLocation, searchRadius, includeRemote);
        }}
        onApplyProfileLocation={() => {
          handleLocationChange(profileLocation);
          const effectiveQuery = getEffectiveSearchQuery(query, selectedFilters);
          fetchJobs(effectiveQuery, selectedSource, usOnly, profileLocation, searchRadius, includeRemote);
        }}
        onClearLocation={handleClearLocation}
        onDetectLocation={handleDetectLocation}
        onRadiusChange={handleRadiusChange}
        onIncludeRemoteToggle={handleIncludeRemoteToggle}
        salaryRateType={salaryRateType}
        minSalary={minSalary}
        includeUnlistedSalary={includeUnlistedSalary}
        profileSalary={profileSalary}
        onSalaryRateTypeChange={handleSalaryRateTypeChange}
        onMinSalaryChange={handleMinSalaryChange}
        onIncludeUnlistedSalaryToggle={handleIncludeUnlistedSalaryToggle}
        onApplyProfileSalary={handleApplyProfileSalary}
        onSourceSelect={handleSourceSelect}
        onFilterToggle={handleFilterToggle}
        onClearGroup={handleClearGroup}
        onResetFilters={handleResetFilters}
      />

      {/* Right Main Content Area: Independent Vertical Scroll Container */}
      <main
        ref={mainScrollRef}
        className="flex-1 min-w-0 min-h-0 flex flex-col h-full max-h-full overflow-y-auto overscroll-contain p-4 sm:p-6 lg:p-8 space-y-6"
      >
        <DiscoverySearchHeader
          activeTrack={activeTrack}
          onSelectTrack={handleSelectTrack}
          query={query}
          onQueryChange={handleQueryChange}
          onClearQuery={handleClearQuery}
          searchLocation={searchLocation}
          onLocationChange={handleLocationChange}
          onClearLocation={handleClearLocation}
          detectingLocation={detectingLocation}
          onDetectLocation={handleDetectLocation}
          searchRadius={searchRadius}
          onRadiusChange={handleRadiusChange}
          loading={loading}
          onSearchSubmit={handleSearchSubmit}
          selectedFilters={selectedFilters}
          onFilterToggle={handleFilterToggle}
          selectedSource={selectedSource}
          onSourceSelect={handleSourceSelect}
          usOnly={usOnly}
          minSalary={minSalary}
          salaryRateType={salaryRateType}
          includeUnlistedSalary={includeUnlistedSalary}
          onMinSalaryChange={handleMinSalaryChange}
          hidePipelineJobs={hidePipelineJobs}
          inPipelineCount={inPipelineCount}
          onToggleHidePipelineJobs={toggleHidePipelineJobs}
          onResetFilters={handleResetFilters}
        />

        {/* Hidden Listings Active Banner */}
        {showHiddenOnly && (
          <div className="bg-amber-950/40 border border-amber-800/50 rounded-2xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs text-amber-200 shrink-0">
            <div className="flex items-center space-x-2.5">
              <EyeOff className="w-4 h-4 text-amber-400 shrink-0" />
              <div>
                <span className="font-bold text-amber-300">Viewing Hidden Listings</span>
                <span className="text-amber-200/80 ml-1.5">
                  ({filteredJobs.length} hidden {filteredJobs.length === 1 ? 'listing' : 'listings'} match active filters)
                </span>
              </div>
            </div>
            <div className="flex items-center space-x-3">
              {hiddenCount > 0 && (
                <button
                  type="button"
                  onClick={handleUnhideAll}
                  className="text-slate-300 hover:text-white underline font-medium transition"
                >
                  Unhide All ({hiddenCount})
                </button>
              )}
              <button
                type="button"
                onClick={() => setShowHiddenOnly(false)}
                className="px-3 py-1.5 bg-amber-500/20 hover:bg-amber-500/30 text-amber-200 border border-amber-500/40 rounded-xl font-bold transition flex items-center space-x-1.5"
              >
                <Eye className="w-3.5 h-3.5" />
                <span>Return to Active Listings</span>
              </button>
            </div>
          </div>
        )}

        {/* Results Counter */}
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400 px-1">
          <div className="flex items-center flex-wrap gap-1.5">
            <span>
              Found <strong className="text-slate-200">{filteredJobs.length}</strong>{' '}
              {showHiddenOnly ? 'hidden' : 'matching'} listings
              {filteredJobs.length > 0 && totalPages > 1 && (
                <span className="text-slate-400">
                  {' '}
                  • Showing <strong className="text-emerald-400">{startIndex + 1}–{endIndex}</strong> (Page {safePage} of{' '}
                  {totalPages})
                </span>
              )}
            </span>

            {/* In-Pipeline indicator badge/button */}
            {!showHiddenOnly && inPipelineCount > 0 && (
              <button
                type="button"
                onClick={toggleHidePipelineJobs}
                className={`inline-flex items-center space-x-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border transition ${
                  hidePipelineJobs
                    ? 'bg-purple-950/60 text-purple-300 border-purple-800/60 hover:bg-purple-900/60'
                    : 'bg-slate-800 text-slate-300 border-slate-700 hover:text-white'
                }`}
                title={
                  hidePipelineJobs
                    ? 'Click to show in-pipeline jobs in discovery feed'
                    : 'Click to hide in-pipeline jobs from discovery feed'
                }
              >
                <Briefcase className="w-3 h-3 text-purple-400" />
                <span>
                  {hidePipelineJobs
                    ? `${inPipelineCount} in pipeline (hidden)`
                    : `Showing ${inPipelineCount} in pipeline (click to hide)`}
                </span>
              </button>
            )}

            {!showHiddenOnly && jobs.length !== filteredJobs.length && (
              <span className="text-slate-500"> (filtered from {jobs.length} total)</span>
            )}
            {(selectedFilters.length > 0 || query.trim()) && (
              <span className="text-slate-400">
                for{' '}
                <span className="text-emerald-400 font-semibold">
                  {[
                    query.trim() ? `"${query}"` : '',
                    ...selectedFilters.map((id) => ALL_FILTER_OPTIONS.find((o) => o.id === id)?.label).filter(Boolean),
                  ]
                    .filter(Boolean)
                    .join(', ')}
                </span>
              </span>
            )}
          </div>
          {loading && <span className="text-emerald-400 animate-pulse font-medium">Fetching fresh jobs across boards...</span>}
        </div>

        {/* Empty State */}
        {filteredJobs.length === 0 && !loading ? (
          <div className="text-center py-16 bg-slate-900/40 rounded-2xl border border-slate-800 space-y-3">
            {showHiddenOnly ? (
              <>
                <EyeOff className="w-10 h-10 text-slate-600 mx-auto" />
                <p className="text-slate-300 font-medium text-sm">No hidden listings found</p>
                <p className="text-slate-500 text-xs max-w-md mx-auto">
                  {hiddenCount === 0
                    ? 'You have not hidden any job listings yet. Click the "Hide" button on any job card to hide it from your feed.'
                    : 'None of your hidden listings match the current active search and filters.'}
                </p>
                <div className="pt-2 flex justify-center">
                  <button
                    type="button"
                    onClick={() => setShowHiddenOnly(false)}
                    className="px-4 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold transition flex items-center space-x-1.5 shadow-md"
                  >
                    <span>Return to Active Listings</span>
                  </button>
                </div>
              </>
            ) : (
              <>
                <Compass className="w-10 h-10 text-slate-600 mx-auto" />
                <p className="text-slate-300 font-medium text-sm">
                  No jobs found matching your active filter combination
                </p>
                <p className="text-slate-500 text-xs max-w-md mx-auto">
                  Try toggling off one or more filters, or search the live boards directly for this combination.
                </p>
                <div className="pt-2 flex justify-center gap-3">
                  <button
                    type="button"
                    onClick={() => {
                      const effective = getEffectiveSearchQuery(query, selectedFilters);
                      fetchJobs(
                        effective,
                        selectedSource,
                        usOnly,
                        searchLocation,
                        searchRadius,
                        includeRemote,
                        minSalary,
                        includeUnlistedSalary,
                        true
                      );
                    }}
                    className="px-4 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold transition flex items-center space-x-1.5 shadow-md"
                  >
                    <RefreshCw className="w-3.5 h-3.5" />
                    <span>Fetch Live Across Boards</span>
                  </button>
                  <button
                    type="button"
                    onClick={handleResetFilters}
                    className="px-4 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-medium border border-slate-700 transition"
                  >
                    Reset All Filters
                  </button>
                </div>
              </>
            )}
          </div>
        ) : (
          <div className="space-y-6">
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
              {paginatedJobs.map((job, idx) => {
                const matchingPipelineJob =
                  pipelineMatchMap.get(job.url) ||
                  (addedUrls.has(job.url) ? ({ status: 'TO_APPLY' } as Job) : undefined);
                const isAdded = Boolean(matchingPipelineJob || addedUrls.has(job.url));
                const isAddingThis = addingUrl === job.url;

                return (
                  <DiscoveryJobCard
                    key={`${job.company}-${job.title}-${idx}`}
                    job={job}
                    matchingPipelineJob={matchingPipelineJob}
                    isAdded={isAdded}
                    isAddingThis={isAddingThis}
                    salaryRateType={salaryRateType}
                    showHiddenOnly={showHiddenOnly}
                    onHideJob={handleHideJob}
                    onUnhideJob={handleUnhideJob}
                    onAddJob={handleAddJob}
                  />
                );
              })}
            </div>

            {/* Pagination Controls Bar */}
            {totalPages > 1 && (
              <div className="pt-3 pb-8 border-t border-slate-800 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs">
                <div className="text-slate-400">
                  Showing <strong className="text-slate-200">{startIndex + 1}</strong> to{' '}
                  <strong className="text-slate-200">{endIndex}</strong> of{' '}
                  <strong className="text-slate-200">{filteredJobs.length}</strong> listings
                </div>

                <div className="flex items-center space-x-1.5">
                  <button
                    type="button"
                    onClick={() => handlePageChange(safePage - 1)}
                    disabled={safePage <= 1}
                    className="flex items-center space-x-1 px-3 py-1.5 rounded-xl border border-slate-700 bg-slate-800/80 hover:bg-slate-700 disabled:opacity-30 disabled:pointer-events-none text-slate-300 hover:text-white transition font-medium"
                    title="Previous page"
                  >
                    <ChevronLeft className="w-4 h-4" />
                    <span>Prev</span>
                  </button>

                  <div className="flex items-center space-x-1 px-1">
                    {getPageNumbers().map((p, idx) => {
                      if (typeof p === 'string') {
                        return (
                          <span key={`ellipsis-${idx}`} className="px-2 text-slate-500 font-bold select-none">
                            ...
                          </span>
                        );
                      }
                      const isCurrent = p === safePage;
                      return (
                        <button
                          key={p}
                          type="button"
                          onClick={() => handlePageChange(p)}
                          className={`min-w-[32px] h-8 px-2 rounded-xl text-xs font-semibold border transition flex items-center justify-center ${
                            isCurrent
                              ? 'bg-emerald-600 border-emerald-500 text-white shadow-sm ring-1 ring-emerald-500/40'
                              : 'bg-slate-800/70 border-slate-700/70 text-slate-300 hover:text-white hover:bg-slate-700'
                          }`}
                        >
                          {p}
                        </button>
                      );
                    })}
                  </div>

                  <button
                    type="button"
                    onClick={() => handlePageChange(safePage + 1)}
                    disabled={safePage >= totalPages}
                    className="flex items-center space-x-1 px-3 py-1.5 rounded-xl border border-slate-700 bg-slate-800/80 hover:bg-slate-700 disabled:opacity-30 disabled:pointer-events-none text-slate-300 hover:text-white transition font-medium"
                    title="Next page"
                  >
                    <span>Next</span>
                    <ChevronRight className="w-4 h-4" />
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </main>

      <ManageHiddenModal
        isOpen={isManageHiddenOpen}
        hiddenCount={hiddenCount}
        hiddenJobsMap={hiddenJobsMap}
        onClose={() => setIsManageHiddenOpen(false)}
        onUnhideJob={handleUnhideJob}
        onUnhideAll={handleUnhideAll}
      />

      <HiddenUndoToast
        toastJob={toastJob}
        onUndo={handleUndoHide}
        onDismiss={() => setToastJob(null)}
      />
    </div>
  );
};
