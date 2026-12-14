import React from 'react';
import {
  Briefcase,
  Building2,
  Check,
  DollarSign,
  ExternalLink,
  Eye,
  EyeOff,
  MapPin,
  Plus,
  ShieldAlert,
} from 'lucide-react';
import { DiscoveredJob, Job } from '../../types';
import {
  PIPELINE_STATUS_LABELS,
  formatSalaryBadge,
  getSourceBadge,
} from './discoveryUtils';

export interface DiscoveryJobCardProps {
  job: DiscoveredJob;
  matchingPipelineJob?: Job;
  isAdded: boolean;
  isAddingThis: boolean;
  salaryRateType: 'annual' | 'hourly';
  showHiddenOnly: boolean;
  onHideJob: (job: DiscoveredJob) => void;
  onUnhideJob: (jobUrl: string) => void;
  onAddJob: (job: DiscoveredJob) => void;
}

export const DiscoveryJobCard: React.FC<DiscoveryJobCardProps> = ({
  job,
  matchingPipelineJob,
  isAdded,
  isAddingThis,
  salaryRateType,
  showHiddenOnly,
  onHideJob,
  onUnhideJob,
  onAddJob,
}) => {
  return (
    <div
      className={`bg-slate-800/80 hover:bg-slate-800 border rounded-2xl p-5 flex flex-col justify-between shadow-md hover:shadow-xl transition ${
        matchingPipelineJob
          ? 'border-purple-500/60 ring-1 ring-purple-500/30'
          : 'border-slate-700/60'
      }`}
    >
      <div className="space-y-2.5">
        {/* Header */}
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center space-x-2 text-xs font-semibold text-slate-300 min-w-0">
            <Building2 className="w-3.5 h-3.5 text-slate-400 shrink-0" />
            <span className="truncate max-w-[150px] sm:max-w-[180px]">{job.company}</span>
          </div>
          <div className="flex items-center space-x-1.5 shrink-0">
            {matchingPipelineJob && (
              <span
                className="text-[10px] px-2 py-0.5 rounded-full border font-semibold flex items-center space-x-1 bg-purple-950/80 text-purple-300 border-purple-700/60 shrink-0"
                title={`Already in your pipeline under "${PIPELINE_STATUS_LABELS[matchingPipelineJob.status] || matchingPipelineJob.status}"`}
              >
                <Briefcase className="w-3 h-3 text-purple-400 shrink-0" />
                <span>In Pipeline: {PIPELINE_STATUS_LABELS[matchingPipelineJob.status] || matchingPipelineJob.status}</span>
              </span>
            )}
            <span className={`text-[10px] px-2 py-0.5 rounded-full border font-mono font-semibold uppercase shrink-0 ${getSourceBadge(job.source)}`}>
              {job.source}
            </span>
          </div>
        </div>

        {/* Role Title */}
        <h3 className="font-bold text-slate-100 text-base leading-snug line-clamp-2">
          {job.title}
        </h3>

        {/* Scam & Shell-Listing Shield Indicator */}
        {job.scam_signals && job.scam_signals.length > 0 && (
          <div
            className={`px-2.5 py-1.5 rounded-lg text-[11px] flex items-start space-x-1.5 border ${
              job.scam_risk === 'high'
                ? 'bg-rose-950/70 border-rose-500/50 text-rose-200'
                : 'bg-amber-950/60 border-amber-500/50 text-amber-200'
            }`}
            title={job.scam_signals.map((s) => s.reason).join(' | ')}
          >
            <ShieldAlert
              className={`w-3.5 h-3.5 shrink-0 mt-0.5 ${
                job.scam_risk === 'high' ? 'text-rose-400' : 'text-amber-400'
              }`}
            />
            <span className="line-clamp-2 leading-snug">
              <strong className={job.scam_risk === 'high' ? 'text-rose-300' : 'text-amber-300'}>
                {job.scam_risk === 'high' ? 'High Scam Risk:' : 'Suspicious Listing:'}
              </strong>{' '}
              {job.scam_signals[0].reason}
            </span>
          </div>
        )}

        {/* Bot Trap Alert Indicator */}
        {job.bot_traps && job.bot_traps.length > 0 && (
          <div
            className="px-2.5 py-1.5 rounded-lg bg-amber-950/60 border border-amber-500/50 text-[11px] text-amber-200 flex items-start space-x-1.5"
            title={job.bot_traps[0].action_required}
          >
            <ShieldAlert className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
            <span className="line-clamp-2 leading-snug">
              <strong className="text-amber-300">Bot Trap:</strong> {job.bot_traps[0].action_required}
            </span>
          </div>
        )}

        {/* Meta info */}
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <span className="inline-flex items-center space-x-1 text-slate-400 bg-slate-900/60 px-2 py-0.5 rounded border border-slate-700/40">
            <MapPin className="w-3 h-3 text-slate-400 shrink-0" />
            <span className="truncate max-w-[120px]">{job.location || 'Remote'}</span>
          </span>

          {formatSalaryBadge(job.salary_min, job.salary_max, job.salary_currency, salaryRateType) && (
            <span
              className="inline-flex items-center space-x-1 text-emerald-400 bg-emerald-950/40 px-2 py-0.5 rounded border border-emerald-800/40 font-medium cursor-help"
              title={
                salaryRateType === 'hourly'
                  ? `Approx. annual: $${Math.round((job.salary_min || 0) / 1000)}k${job.salary_max ? ` - $${Math.round(job.salary_max / 1000)}k` : ''}/yr`
                  : `Approx. hourly: $${Math.round((job.salary_min || 0) / 2080)}${job.salary_max ? ` - $${Math.round(job.salary_max / 2080)}` : ''}/hr`
              }
            >
              <DollarSign className="w-3 h-3 shrink-0" />
              <span>{formatSalaryBadge(job.salary_min, job.salary_max, job.salary_currency, salaryRateType)}</span>
            </span>
          )}
        </div>

        {/* Tags */}
        {job.tags && job.tags.length > 0 && (
          <div className="flex flex-wrap gap-1 pt-1">
            {job.tags.slice(0, 4).map((tag, tIdx) => (
              <span
                key={tIdx}
                className="text-[10px] px-2 py-0.5 rounded bg-slate-900/60 text-slate-400 border border-slate-800"
              >
                {tag}
              </span>
            ))}
          </div>
        )}
      </div>

      {/* Actions */}
      <div className="pt-4 mt-4 border-t border-slate-700/60 flex items-center justify-between gap-2">
        <div className="flex items-center space-x-3 shrink-0">
          <a
            href={job.url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-xs text-slate-400 hover:text-emerald-400 flex items-center space-x-1 transition shrink-0"
          >
            <span>Posting</span>
            <ExternalLink className="w-3 h-3" />
          </a>
          {showHiddenOnly ? (
            <button
              type="button"
              onClick={() => onUnhideJob(job.url)}
              className="text-xs text-emerald-400 hover:text-emerald-300 flex items-center space-x-1 transition shrink-0 font-medium"
              title="Restore listing to active feed"
            >
              <Eye className="w-3 h-3" />
              <span>Unhide</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={() => onHideJob(job)}
              className="text-xs text-slate-500 hover:text-rose-400 flex items-center space-x-1 transition shrink-0"
              title="Hide this listing"
            >
              <EyeOff className="w-3 h-3" />
              <span>Hide</span>
            </button>
          )}
        </div>

        {matchingPipelineJob ? (
          <button
            type="button"
            disabled
            className="flex items-center space-x-1.5 px-3 py-1.5 rounded-xl text-xs font-bold bg-purple-950/70 text-purple-300 border border-purple-800/60 cursor-default shadow-xs shrink-0"
            title={`This job is already tracked in your pipeline under "${PIPELINE_STATUS_LABELS[matchingPipelineJob.status] || matchingPipelineJob.status}"`}
          >
            <Check className="w-3.5 h-3.5 text-purple-400" />
            <span>In Pipeline ({PIPELINE_STATUS_LABELS[matchingPipelineJob.status] || matchingPipelineJob.status})</span>
          </button>
        ) : (
          <button
            onClick={() => onAddJob(job)}
            disabled={isAdded || isAddingThis}
            className={`flex items-center space-x-1.5 px-3 py-1.5 rounded-xl text-xs font-bold transition shadow-xs shrink-0 ${
              isAdded
                ? 'bg-slate-700 text-emerald-400 cursor-default'
                : 'bg-emerald-600 hover:bg-emerald-500 text-white'
            } disabled:opacity-70`}
          >
            {isAdded ? (
              <>
                <Check className="w-3.5 h-3.5" />
                <span>Added to Pipeline</span>
              </>
            ) : (
              <>
                <Plus className="w-3.5 h-3.5" />
                <span>{isAddingThis ? 'Adding...' : 'Add to Pipeline'}</span>
              </>
            )}
          </button>
        )}
      </div>
    </div>
  );
};
