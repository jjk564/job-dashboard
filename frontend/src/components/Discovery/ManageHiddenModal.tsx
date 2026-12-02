import React from 'react';
import { ExternalLink, Eye, EyeOff, Undo2, X } from 'lucide-react';
import { DiscoveredJob } from '../../types';
import { getSourceBadge } from './discoveryUtils';

export interface ManageHiddenModalProps {
  isOpen: boolean;
  hiddenCount: number;
  hiddenJobsMap: Record<string, DiscoveredJob & { hiddenAt: string }>;
  onClose: () => void;
  onUnhideJob: (jobUrl: string) => void;
  onUnhideAll: () => void;
}

export const ManageHiddenModal: React.FC<ManageHiddenModalProps> = ({
  isOpen,
  hiddenCount,
  hiddenJobsMap,
  onClose,
  onUnhideJob,
  onUnhideAll,
}) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 bg-slate-950/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
      <div className="bg-slate-900 border border-slate-800 rounded-3xl w-full max-w-2xl max-h-[85vh] flex flex-col shadow-2xl overflow-hidden animate-in fade-in zoom-in-95 duration-150">
        {/* Modal Header */}
        <div className="p-5 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center space-x-2.5">
            <div className="p-2 bg-amber-500/10 text-amber-400 rounded-xl">
              <EyeOff className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-white">Hidden Listings</h3>
              <p className="text-xs text-slate-400">
                {hiddenCount} total hidden {hiddenCount === 1 ? 'listing' : 'listings'}
              </p>
            </div>
          </div>
          <div className="flex items-center space-x-2">
            {hiddenCount > 0 && (
              <button
                type="button"
                onClick={onUnhideAll}
                className="px-3 py-1.5 rounded-xl text-xs font-medium text-rose-400 hover:text-rose-300 hover:bg-rose-950/30 border border-rose-900/40 transition"
              >
                Unhide All
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 text-slate-400 hover:text-white rounded-xl hover:bg-slate-800 transition"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Modal Body */}
        <div className="flex-1 overflow-y-auto p-5 space-y-3">
          {hiddenCount === 0 ? (
            <div className="py-12 text-center text-slate-400 text-xs space-y-2">
              <EyeOff className="w-8 h-8 text-slate-600 mx-auto" />
              <p className="text-slate-300 font-medium">No hidden listings</p>
              <p className="text-slate-500 max-w-xs mx-auto">
                When you click "Hide" on any job card, it will be saved here so you can easily restore it anytime.
              </p>
            </div>
          ) : (
            Object.values(hiddenJobsMap).map((job) => (
              <div
                key={job.url}
                className="bg-slate-800/60 border border-slate-700/60 rounded-xl p-3.5 flex items-center justify-between gap-3 hover:bg-slate-800 transition"
              >
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex items-center space-x-2">
                    <span className="font-semibold text-slate-200 text-sm truncate">{job.title}</span>
                    <span className={`text-[10px] px-1.5 py-0.2 rounded-full border uppercase font-mono ${getSourceBadge(job.source)}`}>
                      {job.source}
                    </span>
                  </div>
                  <div className="flex items-center space-x-3 text-xs text-slate-400">
                    <span>{job.company}</span>
                    <span>•</span>
                    <span>{job.location || 'Remote'}</span>
                  </div>
                </div>

                <div className="flex items-center space-x-2 shrink-0">
                  <a
                    href={job.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="p-1.5 text-slate-400 hover:text-emerald-400 rounded-lg hover:bg-slate-700 transition"
                    title="Open posting"
                  >
                    <ExternalLink className="w-4 h-4" />
                  </a>
                  <button
                    type="button"
                    onClick={() => onUnhideJob(job.url)}
                    className="px-3 py-1.5 rounded-lg text-xs font-bold bg-emerald-600/20 text-emerald-300 hover:bg-emerald-600/30 border border-emerald-500/40 transition flex items-center space-x-1"
                  >
                    <Eye className="w-3.5 h-3.5" />
                    <span>Unhide</span>
                  </button>
                </div>
              </div>
            ))
          )}
        </div>

        {/* Modal Footer */}
        <div className="p-4 border-t border-slate-800 bg-slate-900/50 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-white rounded-xl text-xs font-bold transition"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
};

export interface HiddenUndoToastProps {
  toastJob: DiscoveredJob | null;
  onUndo: () => void;
  onDismiss: () => void;
}

export const HiddenUndoToast: React.FC<HiddenUndoToastProps> = ({
  toastJob,
  onUndo,
  onDismiss,
}) => {
  if (!toastJob) return null;

  return (
    <div className="fixed bottom-6 right-6 z-50 flex items-center space-x-3 bg-slate-800 text-white border border-slate-700 px-4 py-3 rounded-2xl shadow-2xl animate-in fade-in slide-in-from-bottom-5 duration-200">
      <EyeOff className="w-4 h-4 text-rose-400 shrink-0" />
      <div className="text-xs max-w-xs truncate">
        Hidden <span className="font-semibold text-slate-200">{toastJob.title}</span> at{' '}
        <span className="text-slate-300">{toastJob.company}</span>
      </div>
      <button
        type="button"
        onClick={onUndo}
        className="text-xs font-bold text-emerald-400 hover:text-emerald-300 underline pl-1 shrink-0 flex items-center space-x-1"
      >
        <Undo2 className="w-3 h-3" />
        <span>Undo</span>
      </button>
      <button
        type="button"
        onClick={onDismiss}
        className="text-slate-400 hover:text-white p-0.5 ml-1"
      >
        <X className="w-3.5 h-3.5" />
      </button>
    </div>
  );
};
