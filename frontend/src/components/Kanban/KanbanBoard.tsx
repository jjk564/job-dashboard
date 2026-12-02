import React, { useState, useMemo, useEffect } from 'react';
import { 
  Bookmark, 
  Send, 
  Clock, 
  MessageSquare, 
  Award, 
  XCircle, 
  Search, 
  Filter, 
  SlidersHorizontal,
  RefreshCw,
  AlertTriangle,
  Archive,
  ChevronLeft,
  ChevronRight,
  Layers,
  Bot,
  Zap
} from 'lucide-react';
import { Job, JobStatus, SearchProfile } from '../../types';
import { JobCard } from './JobCard';
import { api } from '../../api/client';

interface KanbanBoardProps {
  jobs: Job[];
  onSelectJob: (job: Job) => void;
  onUpdateJobStatus: (id: number, newStatus: JobStatus) => void;
  onDeleteJob: (id: number) => void;
  onJobsRefreshed?: (jobs: Job[]) => void;
  updatingJobIds?: Set<number>;
}

interface ColumnConfig {
  id: JobStatus;
  title: string;
  icon: React.ReactNode;
  colorClass: string;
  headerBg: string;
}

const COLUMNS: ColumnConfig[] = [
  {
    id: 'TO_APPLY',
    title: 'Need to Apply',
    icon: <Clock className="w-4 h-4 text-blue-400" />,
    colorClass: 'border-blue-500/30 text-blue-300',
    headerBg: 'bg-blue-950/20',
  },
  {
    id: 'APPLIED',
    title: 'Applied',
    icon: <Send className="w-4 h-4 text-amber-400" />,
    colorClass: 'border-amber-500/30 text-amber-300',
    headerBg: 'bg-amber-950/20',
  },
  {
    id: 'INTERVIEWING',
    title: 'Interviewing',
    icon: <MessageSquare className="w-4 h-4 text-cyan-400" />,
    colorClass: 'border-cyan-500/30 text-cyan-300',
    headerBg: 'bg-cyan-950/20',
  },
  {
    id: 'OFFER',
    title: 'Offers',
    icon: <Award className="w-4 h-4 text-emerald-400" />,
    colorClass: 'border-emerald-500/30 text-emerald-300',
    headerBg: 'bg-emerald-950/20',
  },
  {
    id: 'REJECTED',
    title: 'Archive',
    icon: <Archive className="w-4 h-4 text-slate-400" />,
    colorClass: 'border-slate-500/30 text-slate-300',
    headerBg: 'bg-slate-950/20',
  },
];

const STATUS_ORDER: JobStatus[] = ['TO_APPLY', 'APPLIED', 'INTERVIEWING', 'OFFER', 'REJECTED'];

export const KanbanBoard: React.FC<KanbanBoardProps> = ({
  jobs,
  onSelectJob,
  onUpdateJobStatus,
  onDeleteJob,
  onJobsRefreshed,
  updatingJobIds,
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [workplaceFilter, setWorkplaceFilter] = useState<string>('all');
  const [trackFilter, setTrackFilter] = useState<'all' | 'ic' | 'manager'>('all');
  const [minFitScore, setMinFitScore] = useState<number>(0);
  const [isArchivingExpired, setIsArchivingExpired] = useState(false);
  const [isVerifying, setIsVerifying] = useState(false);
  const [isRunningAutopilot, setIsRunningAutopilot] = useState(false);
  const [isSpeedRunning, setIsSpeedRunning] = useState(false);
  const [speedRunMode, setSpeedRunMode] = useState<'native_chrome' | 'playwright'>('native_chrome');
  const [verifyMessage, setVerifyMessage] = useState<string | null>(null);
  const [searchProfiles, setSearchProfiles] = useState<SearchProfile[]>([]);
  const [activeProfileId, setActiveProfileId] = useState<number | 'all'>('all');

  useEffect(() => {
    api.getSearchProfiles()
      .then((list) => setSearchProfiles(list))
      .catch(() => {});
  }, []);

  const handleSelectSearchProfile = async (val: string) => {
    if (val === 'all') {
      setActiveProfileId('all');
      setTrackFilter('all');
      setWorkplaceFilter('all');
      return;
    }
    const id = Number(val);
    setActiveProfileId(id);
    const prof = searchProfiles.find((p) => p.id === id);
    if (prof) {
      if (prof.track === 'ic' || prof.track === 'manager') {
        setTrackFilter(prof.track);
      } else {
        setTrackFilter('all');
      }
      if (prof.remote_pref && prof.remote_pref !== 'any') {
        setWorkplaceFilter(prof.remote_pref);
      } else {
        setWorkplaceFilter('all');
      }
      try {
        const res = await api.scorePipelineWithProfile(prof.id);
        if (onJobsRefreshed && res.jobs) {
          onJobsRefreshed(res.jobs);
        }
        setVerifyMessage(`Scored against "${prof.name}"`);
        setTimeout(() => setVerifyMessage(null), 3500);
      } catch (err) {
        console.error('Failed to score pipeline:', err);
      }
    }
  };

  // Archive column discrete/collapsed toggle (remembered in localStorage, defaults to hidden/collapsed)
  const [isArchiveExpanded, setIsArchiveExpanded] = useState<boolean>(() => {
    try {
      const saved = localStorage.getItem('jobpulse_archive_expanded');
      return saved !== null ? JSON.parse(saved) : false;
    } catch {
      return false;
    }
  });

  const toggleArchive = () => {
    if (isDraggingRef.current) return;
    setIsArchiveExpanded((prev) => {
      const next = !prev;
      try {
        localStorage.setItem('jobpulse_archive_expanded', JSON.stringify(next));
      } catch {
        // ignore
      }
      return next;
    });
  };

  // Drag and drop state
  const [draggedJob, setDraggedJob] = useState<Job | null>(null);
  const [dragOverColumnId, setDragOverColumnId] = useState<JobStatus | null>(null);
  const isDraggingRef = React.useRef(false);

  const handleDragStart = (e: React.DragEvent, job: Job) => {
    isDraggingRef.current = true;
    setDraggedJob(job);
    e.dataTransfer.setData('text/plain', job.id.toString());
    e.dataTransfer.effectAllowed = 'move';
  };

  const handleDragEnd = () => {
    setTimeout(() => {
      isDraggingRef.current = false;
    }, 150);
    setDraggedJob(null);
    setDragOverColumnId(null);
  };

  const handleDragOverColumn = (e: React.DragEvent, colId: JobStatus) => {
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
    if (dragOverColumnId !== colId) {
      setDragOverColumnId(colId);
    }
  };

  const handleDragLeaveColumn = (e: React.DragEvent, colId: JobStatus) => {
    if (!e.currentTarget.contains(e.relatedTarget as Node)) {
      if (dragOverColumnId === colId) {
        setDragOverColumnId(null);
      }
    }
  };

  const handleDropOnColumn = (e: React.DragEvent, targetColId: JobStatus) => {
    e.preventDefault();
    const jobIdStr = e.dataTransfer.getData('text/plain');
    const jobId = jobIdStr ? parseInt(jobIdStr, 10) : draggedJob?.id;

    if (jobId) {
      const targetJob = jobs.find((j) => j.id === jobId);
      if (targetJob) {
        const isSame =
          targetJob.status === targetColId ||
          (targetColId === 'TO_APPLY' && targetJob.status === 'WISHLIST');
        if (!isSame) {
          onUpdateJobStatus(targetJob.id, targetColId);
        }
      }
    }

    setDraggedJob(null);
    setDragOverColumnId(null);
    setTimeout(() => {
      isDraggingRef.current = false;
    }, 150);
  };

  const handleCardSelect = (job: Job) => {
    if (isDraggingRef.current) return;
    onSelectJob(job);
  };

  const handleVerifyPostings = async () => {
    setIsVerifying(true);
    setVerifyMessage(null);
    try {
      const res = await api.checkAllJobStatuses();
      if (onJobsRefreshed && res.jobs) {
        onJobsRefreshed(res.jobs);
      }
      setVerifyMessage(`Scanned ${res.checked} listings: ${res.expired_found} expired.`);
      setTimeout(() => setVerifyMessage(null), 5000);
    } catch (err) {
      console.error('Failed to verify postings:', err);
      setVerifyMessage('Failed to check postings.');
      setTimeout(() => setVerifyMessage(null), 4000);
    } finally {
      setIsVerifying(false);
    }
  };

  const activeExpiredCount = useMemo(() => {
    return jobs.filter((j) => j.is_expired && j.status !== 'REJECTED' && j.status !== 'ARCHIVED').length;
  }, [jobs]);

  const handleArchiveExpired = async () => {
    setIsArchivingExpired(true);
    setVerifyMessage(null);
    try {
      const res = await api.archiveExpiredJobs();
      if (onJobsRefreshed && res.jobs) {
        onJobsRefreshed(res.jobs);
      }
      setVerifyMessage(
        res.archived > 0
          ? `Archived ${res.archived} expired posting${res.archived === 1 ? '' : 's'}.`
          : 'No active expired postings to archive.'
      );
      setTimeout(() => setVerifyMessage(null), 4500);
    } catch (err) {
      console.error('Failed to archive expired jobs:', err);
      setVerifyMessage('Failed to archive expired postings.');
      setTimeout(() => setVerifyMessage(null), 4000);
    } finally {
      setIsArchivingExpired(false);
    }
  };

  const handleQuickAutopilot = async () => {
    setIsRunningAutopilot(true);
    setVerifyMessage('Autopilot running: scraping, tailoring docs, answering Q&A, and applying...');
    try {
      const savedProvider = localStorage.getItem('job_pulse_ai_provider') || 'hadoku';
      const savedApiKey = localStorage.getItem('job_pulse_api_key') || undefined;
      const res = await api.runAutopilotCycle({
        scrape_new: true,
        process_existing_queue: true,
        search_profile_id: activeProfileId === 'all' ? undefined : activeProfileId,
        ai_provider: savedProvider,
        api_key: savedApiKey,
      });
      if (onJobsRefreshed && res.jobs) {
        onJobsRefreshed(res.jobs);
      }
      setVerifyMessage(
        `Autopilot: ${res.summary.auto_applied_count} applied, ${res.summary.routed_to_need_to_apply_count} routed to Need to Apply.`
      );
      setTimeout(() => setVerifyMessage(null), 6000);
    } catch (err) {
      console.error('Quick Autopilot failed:', err);
      setVerifyMessage('Autopilot run failed.');
      setTimeout(() => setVerifyMessage(null), 4000);
    } finally {
      setIsRunningAutopilot(false);
    }
  };

  const handleStartSpeedRun = async (specificJobIds?: number[], modeOverride?: 'native_chrome' | 'playwright') => {
    const activeMode = modeOverride || speedRunMode;
    setIsSpeedRunning(true);
    setVerifyMessage(
      activeMode === 'native_chrome'
        ? '⚡ Opening Speed-Run in Regular Chrome (Zero CAPTCHA loops)...'
        : '⚡ Starting Playwright Speed-Run Queue...'
    );
    try {
      const res = await api.startSpeedRun(specificJobIds, activeMode);
      if (res.success) {
        setVerifyMessage(res.message || `⚡ Speed-Run active (${res.count} jobs)!`);
      } else {
        setVerifyMessage(res.message);
      }
      setTimeout(() => setVerifyMessage(null), 9000);
    } catch (err: any) {
      console.error('Failed to start speed run:', err);
      setVerifyMessage(err?.message || 'Failed to start Speed-Run');
      setTimeout(() => setVerifyMessage(null), 5000);
    } finally {
      setIsSpeedRunning(false);
    }
  };

  // Filter jobs based on search term, workplace, fit score, and expired status
  const filteredJobs = useMemo(() => {
    return jobs.filter((job) => {
      const matchesSearch =
        job.title.toLowerCase().includes(searchTerm.toLowerCase()) ||
        job.company.toLowerCase().includes(searchTerm.toLowerCase()) ||
        (job.location && job.location.toLowerCase().includes(searchTerm.toLowerCase()));

      const matchesWorkplace =
        workplaceFilter === 'all' ||
        (job.workplace_type && job.workplace_type.toLowerCase() === workplaceFilter.toLowerCase());

      const matchesTrack =
        trackFilter === 'all' ||
        (job.role_track && job.role_track.toLowerCase() === trackFilter.toLowerCase());

      const matchesScore =
        minFitScore === 0 || (job.fit_score && job.fit_score >= minFitScore);

      return matchesSearch && matchesWorkplace && matchesTrack && matchesScore;
    });
  }, [jobs, searchTerm, workplaceFilter, trackFilter, minFitScore]);

  const archiveJobsCount = useMemo(() => {
    return filteredJobs.filter((j) => j.status === 'REJECTED' || j.status === 'ARCHIVED').length;
  }, [filteredJobs]);

  const hasActiveFilters = Boolean(
    searchTerm ||
    workplaceFilter !== 'all' ||
    trackFilter !== 'all' ||
    minFitScore > 0 ||
    activeProfileId !== 'all'
  );

  const handleMoveStatus = (job: Job, direction: 'prev' | 'next') => {
    let idx = STATUS_ORDER.indexOf(job.status);
    if (idx === -1) {
      if (job.status === 'WISHLIST') idx = 0;
      else return;
    }

    if (direction === 'prev' && idx > 0) {
      onUpdateJobStatus(job.id, STATUS_ORDER[idx - 1]);
    } else if (direction === 'next' && idx < STATUS_ORDER.length - 1) {
      onUpdateJobStatus(job.id, STATUS_ORDER[idx + 1]);
    }
  };

  return (
    <div className="flex flex-col h-[calc(100vh-4rem)] overflow-hidden">
      {/* Top Filter & Search Bar */}
      <div className="bg-slate-900/90 border-b border-slate-800 px-6 py-3 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center space-x-3 flex-1 max-w-md">
          <div className="relative w-full">
            <Search className="w-4 h-4 absolute left-3 top-2.5 text-slate-400" />
            <input
              type="text"
              placeholder="Search by role, company, or keyword..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="w-full pl-9 pr-4 py-1.5 bg-slate-800/80 border border-slate-700 rounded-lg text-sm text-slate-200 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/50"
            />
          </div>
        </div>

        <div className="flex items-center space-x-3 text-xs flex-wrap gap-y-2">
          {/* Quick Run Autopilot Button */}
          <button
            onClick={handleQuickAutopilot}
            disabled={isRunningAutopilot}
            className="flex items-center space-x-1.5 bg-emerald-600/20 hover:bg-emerald-600/30 px-3 py-1.5 rounded-lg border border-emerald-500/40 text-emerald-300 hover:text-emerald-200 font-semibold transition text-xs shadow-xs disabled:opacity-50"
            title="Scrape suitable jobs, generate tailored resumes & cover letters, answer questions, and auto-submit or route to Need to Apply"
          >
            <Bot className={`w-3.5 h-3.5 text-emerald-400 ${isRunningAutopilot ? 'animate-spin' : ''}`} />
            <span>{isRunningAutopilot ? 'Autopilot Running...' : 'Run Autopilot'}</span>
          </button>

          {/* Speed-Run Queue Apply Button + Mode Selector */}
          <div className="flex items-center rounded-lg border border-blue-500/50 overflow-hidden bg-slate-900">
            <button
              onClick={() => handleStartSpeedRun()}
              disabled={isSpeedRunning}
              className="flex items-center space-x-1.5 bg-gradient-to-r from-blue-600/35 to-indigo-600/35 hover:from-blue-600/50 hover:to-indigo-600/50 px-3 py-1.5 text-blue-200 hover:text-white font-semibold transition text-xs disabled:opacity-50 cursor-pointer"
              title={
                speedRunMode === 'native_chrome'
                  ? 'Opens Speed-Run in your regular Chrome browser (with JobPulse Extension — zero CAPTCHA interference!)'
                  : 'Opens Speed-Run in managed Playwright Chromium window'
              }
            >
              <Zap className={`w-3.5 h-3.5 text-yellow-400 fill-yellow-400 ${isSpeedRunning ? 'animate-bounce' : ''}`} />
              <span>{isSpeedRunning ? 'Opening...' : '⚡ Speed-Run'}</span>
            </button>
            <select
              value={speedRunMode}
              onChange={(e) => setSpeedRunMode(e.target.value as 'native_chrome' | 'playwright')}
              className="bg-slate-900 border-l border-blue-500/40 px-2 py-1.5 text-[11px] text-sky-300 font-semibold focus:outline-none cursor-pointer"
              title="Choose Regular Chrome (Native Extension — Zero CAPTCHA Loops) or Playwright"
            >
              <option value="native_chrome">Chrome Ext</option>
              <option value="playwright">Playwright</option>
            </select>
          </div>

          {/* Verify Postings Button */}
          <button
            onClick={handleVerifyPostings}
            disabled={isVerifying}
            className="flex items-center space-x-1.5 bg-slate-800/80 hover:bg-slate-700/80 px-3 py-1.5 rounded-lg border border-slate-700 text-slate-300 hover:text-white font-medium transition text-xs shadow-xs disabled:opacity-50"
            title="Scan active pipeline postings to detect expired or closed roles"
          >
            <RefreshCw className={`w-3.5 h-3.5 text-emerald-400 ${isVerifying ? 'animate-spin' : ''}`} />
            <span>{isVerifying ? 'Verifying...' : 'Verify Postings'}</span>
          </button>

          {/* Archive Expired Button */}
          <button
            onClick={handleArchiveExpired}
            disabled={isArchivingExpired || activeExpiredCount === 0}
            className={`flex items-center space-x-1.5 px-3 py-1.5 rounded-lg border font-medium transition text-xs shadow-xs disabled:opacity-50 ${
              activeExpiredCount > 0
                ? 'bg-amber-500/15 hover:bg-amber-500/25 border-amber-500/40 text-amber-200 hover:text-white cursor-pointer'
                : 'bg-slate-800/80 border-slate-700 text-slate-400 cursor-not-allowed'
            }`}
            title={
              activeExpiredCount > 0
                ? `Move ${activeExpiredCount} expired job${activeExpiredCount === 1 ? '' : 's'} into Archive`
                : 'No active expired postings to archive'
            }
          >
            <Archive className={`w-3.5 h-3.5 ${activeExpiredCount > 0 ? 'text-amber-400' : 'text-slate-500'}`} />
            <span>
              {isArchivingExpired
                ? 'Archiving...'
                : activeExpiredCount > 0
                  ? `Archive Expired (${activeExpiredCount})`
                  : 'Archive Expired'}
            </span>
          </button>

          {verifyMessage && (
            <span className="text-xs text-emerald-400 font-medium animate-fadeIn">
              {verifyMessage}
            </span>
          )}

          {/* Active Search Profile Switcher */}
          {searchProfiles.length > 0 && (
            <div className="flex items-center space-x-1.5 bg-slate-800/80 px-2.5 py-1.5 rounded-lg border border-slate-700">
              <Layers className="w-3.5 h-3.5 text-emerald-400" />
              <span className="text-slate-300 font-medium">Profile:</span>
              <select
                value={activeProfileId}
                onChange={(e) => handleSelectSearchProfile(e.target.value)}
                className="bg-slate-900 border border-slate-700 rounded px-2 py-0.5 text-slate-200 text-xs focus:outline-none"
                title="Switch active Search Profile to filter & re-score pipeline"
              >
                <option value="all">All Profiles</option>
                {searchProfiles.map((sp) => (
                  <option key={sp.id} value={sp.id}>
                    {sp.name} ({sp.track.toUpperCase()})
                  </option>
                ))}
              </select>
            </div>
          )}

          {/* Orthogonal Role Track Filter */}
          <div className="flex items-center space-x-1 bg-slate-800/80 p-1 rounded-lg border border-slate-700" title="Filter by Role Track (IC vs People Manager)">
            {([
              { id: 'all', label: 'All Tracks' },
              { id: 'ic', label: 'IC' },
              { id: 'manager', label: 'Mgr' },
            ] as const).map((trk) => (
              <button
                key={trk.id}
                onClick={() => setTrackFilter(trk.id)}
                className={`px-2 py-1 rounded font-medium transition ${
                  trackFilter === trk.id
                    ? 'bg-emerald-600 text-white shadow-xs'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                {trk.label}
              </button>
            ))}
          </div>

          {/* Workplace Filter */}
          <div className="flex items-center space-x-1.5 bg-slate-800/80 p-1 rounded-lg border border-slate-700">
            <Filter className="w-3.5 h-3.5 text-slate-400 ml-1" />
            {(['all', 'remote', 'hybrid', 'onsite'] as const).map((type) => (
              <button
                key={type}
                onClick={() => setWorkplaceFilter(type)}
                className={`px-2 py-1 rounded capitalize font-medium transition ${
                  workplaceFilter === type
                    ? 'bg-emerald-600 text-white shadow-xs'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                {type}
              </button>
            ))}
          </div>

          {/* Min Fit Score */}
          <div className="flex items-center space-x-2 bg-slate-800/80 px-3 py-1.5 rounded-lg border border-slate-700">
            <SlidersHorizontal className="w-3.5 h-3.5 text-emerald-400" />
            <span className="text-slate-300 font-medium">Min Match:</span>
            <select
              value={minFitScore}
              onChange={(e) => setMinFitScore(Number(e.target.value))}
              className="bg-slate-900 border border-slate-700 rounded px-2 py-0.5 text-slate-200 text-xs focus:outline-none"
            >
              <option value={0}>Any Match</option>
              <option value={50}>50% +</option>
              <option value={70}>70% +</option>
              <option value={85}>85% +</option>
            </select>
          </div>

          {/* Archive Toggle Button */}
          <button
            onClick={toggleArchive}
            className={`flex items-center space-x-1.5 px-3 py-1.5 rounded-lg border text-xs font-medium transition cursor-pointer select-none ${
              isArchiveExpanded
                ? 'bg-slate-800 border-slate-600 text-slate-200 shadow-xs'
                : 'bg-slate-800/80 hover:bg-slate-700/80 border-slate-700 text-slate-400 hover:text-slate-200'
            }`}
            title={isArchiveExpanded ? 'Hide / Collapse Archive column' : 'Show / Expand Archive column'}
          >
            <Archive className="w-3.5 h-3.5 text-slate-400" />
            <span>Archive</span>
            <span className={`text-[10px] px-1.5 py-0.2 rounded-full font-bold border ${
              isArchiveExpanded
                ? 'bg-slate-700/80 border-slate-600 text-slate-200'
                : 'bg-slate-900 border-slate-700 text-slate-400'
            }`}>
              {archiveJobsCount}
            </span>
            {isArchiveExpanded ? (
              <ChevronRight className="w-3.5 h-3.5 text-slate-400" />
            ) : (
              <ChevronLeft className="w-3.5 h-3.5 text-slate-500" />
            )}
          </button>

          {/* Active Filter Reset Indicator */}
          {hasActiveFilters && (
            <button
              onClick={() => {
                setSearchTerm('');
                setWorkplaceFilter('all');
                setTrackFilter('all');
                setMinFitScore(0);
                setActiveProfileId('all');
              }}
              className="flex items-center space-x-1.5 px-2.5 py-1.5 rounded-lg bg-amber-500/10 hover:bg-amber-500/20 border border-amber-500/30 text-amber-300 text-xs transition cursor-pointer select-none"
              title="Click to reset filters and show all jobs in all columns"
            >
              <XCircle className="w-3.5 h-3.5" />
              <span>Reset Filters ({filteredJobs.length}/{jobs.length})</span>
            </button>
          )}
        </div>
      </div>

      {/* Kanban Columns */}
      <div className="flex-1 overflow-x-auto p-6 bg-slate-950/40">
        <div className={`flex gap-4 h-full transition-all duration-200 ${isArchiveExpanded ? 'min-w-[1280px]' : 'min-w-[1040px]'}`}>
          {COLUMNS.map((col) => {
            const columnJobs = filteredJobs
              .filter((j) =>
                col.id === 'TO_APPLY'
                  ? (j.status === 'TO_APPLY' || j.status === 'WISHLIST')
                  : col.id === 'REJECTED'
                    ? (j.status === 'REJECTED' || j.status === 'ARCHIVED')
                    : j.status === col.id
              )
              .sort((a, b) => {
                const timeA = a.updated_at ? new Date(a.updated_at).getTime() : 0;
                const timeB = b.updated_at ? new Date(b.updated_at).getTime() : 0;
                if (timeB !== timeA) return timeB - timeA;
                return b.id - a.id;
              });

            const columnExpiredCount = columnJobs.filter((j) => j.is_expired).length;
            const isTargetColumn = dragOverColumnId === col.id;
            const isSourceColumn =
              draggedJob?.status === col.id ||
              (col.id === 'TO_APPLY' && draggedJob?.status === 'WISHLIST');
            const canDropHere = Boolean(draggedJob && !isSourceColumn);

            // Collapsed Discrete Archive Column View
            if (col.id === 'REJECTED' && !isArchiveExpanded) {
              return (
                <div
                  key={col.id}
                  onDragOver={(e) => handleDragOverColumn(e, col.id)}
                  onDragLeave={(e) => handleDragLeaveColumn(e, col.id)}
                  onDrop={(e) => handleDropOnColumn(e, col.id)}
                  onClick={toggleArchive}
                  className={`w-14 shrink-0 flex flex-col items-center py-4 rounded-2xl border transition-all duration-200 select-none cursor-pointer group ${
                    isTargetColumn && canDropHere
                      ? 'ring-2 ring-slate-400 bg-slate-800/95 border-slate-500 shadow-lg shadow-slate-950/60 scale-[1.02]'
                      : draggedJob && canDropHere
                      ? 'border-slate-700/90 bg-slate-900/80 border-dashed hover:border-slate-600'
                      : 'bg-slate-900/40 hover:bg-slate-900/70 border-slate-800/80 hover:border-slate-700/90'
                  }`}
                  title="Archive column (Click to expand)"
                >
                  {/* Top Icon & Count */}
                  <div className="flex flex-col items-center space-y-2">
                    <div className="p-2 rounded-xl bg-slate-800/80 border border-slate-700/60 text-slate-400 group-hover:text-slate-200 group-hover:border-slate-600 transition shadow-xs">
                      <Archive className="w-4 h-4" />
                    </div>
                    <span className={`text-[11px] font-bold px-1.5 py-0.5 rounded-full border ${col.colorClass}`}>
                      {columnJobs.length}
                    </span>
                  </div>

                  {/* Middle drop state or vertical label */}
                  <div className="flex-1 flex flex-col items-center justify-center my-4">
                    {isTargetColumn && canDropHere ? (
                      <div className="text-[11px] font-bold text-slate-200 bg-slate-700/80 px-2 py-4 rounded-lg border border-slate-500 animate-pulse [writing-mode:vertical-rl] rotate-180 tracking-wider">
                        DROP TO ARCHIVE
                      </div>
                    ) : (
                      <div className="flex flex-col items-center justify-center space-y-1">
                        <span className="text-xs font-semibold text-slate-400 group-hover:text-slate-200 transition [writing-mode:vertical-rl] rotate-180 tracking-widest uppercase text-[11px]">
                          Archive
                        </span>
                      </div>
                    )}
                  </div>

                  {/* Bottom expand chevron */}
                  <div className="p-1.5 rounded-lg text-slate-500 group-hover:text-slate-300 transition group-hover:bg-slate-800/60" title="Expand Archive column">
                    <ChevronLeft className="w-4 h-4" />
                  </div>
                </div>
              );
            }

            // Standard / Expanded Column View
            return (
              <div
                key={col.id}
                onDragOver={(e) => handleDragOverColumn(e, col.id)}
                onDragLeave={(e) => handleDragLeaveColumn(e, col.id)}
                onDrop={(e) => handleDropOnColumn(e, col.id)}
                className={`flex-1 flex flex-col rounded-2xl border overflow-hidden shadow-sm transition-all duration-150 ${
                  isTargetColumn && canDropHere
                    ? 'ring-2 ring-emerald-500 bg-emerald-950/20 border-emerald-500/80 shadow-emerald-950/40 shadow-lg'
                    : isTargetColumn && isSourceColumn
                    ? 'ring-1 ring-slate-600 bg-slate-900/80 border-slate-700'
                    : draggedJob && canDropHere
                    ? 'border-slate-700/80 bg-slate-900/70 border-dashed'
                    : 'bg-slate-900/60 border-slate-800/80'
                }`}
              >
                {/* Column Header */}
                <div className={`px-4 py-3 border-b border-slate-800 flex items-center justify-between ${col.headerBg}`}>
                  <div className="flex items-center space-x-2 font-semibold text-sm">
                    {col.icon}
                    <span className="text-slate-200">{col.title}</span>
                  </div>
                  <div className="flex items-center space-x-1.5">
                    {isTargetColumn && canDropHere && (
                      <span className="text-[10px] px-2 py-0.5 rounded-full font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/50 animate-pulse">
                        Drop Here
                      </span>
                    )}
                    {columnExpiredCount > 0 && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded-full font-bold bg-rose-500/20 text-rose-300 border border-rose-500/40" title={`${columnExpiredCount} expired postings in this column`}>
                        {columnExpiredCount} Expired
                      </span>
                    )}
                    <span className={`text-xs px-2 py-0.5 rounded-full font-bold border ${col.colorClass}`}>
                      {columnJobs.length}
                    </span>
                    {col.id === 'TO_APPLY' && columnJobs.length > 0 && (
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          handleStartSpeedRun();
                        }}
                        disabled={isSpeedRunning}
                        className="flex items-center space-x-1 px-2 py-0.5 rounded-md bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 text-white font-bold text-[11px] shadow-sm transition cursor-pointer disabled:opacity-50 ml-1"
                        title="Start rapid sequential application queue for this column"
                      >
                        <Zap className="w-3 h-3 text-yellow-300 fill-yellow-300" />
                        <span>Speed-Run</span>
                      </button>
                    )}
                    {col.id === 'REJECTED' && (
                      <button
                        onClick={toggleArchive}
                        className="p-1 rounded-md text-slate-400 hover:text-slate-200 hover:bg-slate-800/80 transition ml-1 cursor-pointer"
                        title="Hide / Collapse Archive column"
                      >
                        <ChevronRight className="w-4 h-4" />
                      </button>
                    )}
                  </div>
                </div>

                {/* Cards Container */}
                <div className="flex-1 overflow-y-auto p-3 space-y-3">
                  {columnJobs.length === 0 ? (
                    <div className={`h-32 border-2 border-dashed rounded-xl flex items-center justify-center text-xs transition-all ${
                      isTargetColumn && canDropHere
                        ? 'border-emerald-500/70 bg-emerald-500/10 text-emerald-300 font-semibold scale-[1.01]'
                        : 'border-slate-800/60 text-slate-500'
                    }`}>
                      {isTargetColumn && canDropHere ? (
                        <span>Release to move here</span>
                      ) : (
                        <span>No jobs in this stage</span>
                      )}
                    </div>
                  ) : (
                    columnJobs.map((job) => (
                      <JobCard
                        key={job.id}
                        job={job}
                        onSelect={handleCardSelect}
                        onMoveStatus={handleMoveStatus}
                        onDelete={onDeleteJob}
                        onArchive={(j) => onUpdateJobStatus(j.id, 'REJECTED')}
                        isUpdating={updatingJobIds?.has(job.id)}
                        onDragStart={handleDragStart}
                        onDragEnd={handleDragEnd}
                        isDragging={draggedJob?.id === job.id}
                      />
                    ))
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
