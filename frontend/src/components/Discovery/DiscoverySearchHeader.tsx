import React from 'react';
import {
  Briefcase,
  Compass,
  DollarSign,
  Filter,
  MapPin,
  Navigation,
  RefreshCw,
  Search,
  X,
} from 'lucide-react';
import { ALL_FILTER_OPTIONS, SOURCE_FILTERS } from './discoveryFilters';

export interface DiscoverySearchHeaderProps {
  activeTrack: 'all' | 'software' | 'it_admin';
  onSelectTrack: (track: 'all' | 'software' | 'it_admin') => void;
  query: string;
  onQueryChange: (val: string) => void;
  onClearQuery: () => void;
  searchLocation: string;
  onLocationChange: (loc: string) => void;
  onClearLocation: () => void;
  detectingLocation: boolean;
  onDetectLocation: () => void;
  searchRadius: number;
  onRadiusChange: (rad: number) => void;
  loading: boolean;
  onSearchSubmit: (e: React.FormEvent) => void;
  selectedFilters: string[];
  onFilterToggle: (filterId: string) => void;
  selectedSource: string;
  onSourceSelect: (sourceId: string) => void;
  usOnly: boolean;
  minSalary: number;
  salaryRateType: 'annual' | 'hourly';
  includeUnlistedSalary: boolean;
  onMinSalaryChange: (val: number) => void;
  hidePipelineJobs: boolean;
  inPipelineCount: number;
  onToggleHidePipelineJobs: () => void;
  onResetFilters: () => void;
}

export const DiscoverySearchHeader: React.FC<DiscoverySearchHeaderProps> = ({
  activeTrack,
  onSelectTrack,
  query,
  onQueryChange,
  onClearQuery,
  searchLocation,
  onLocationChange,
  onClearLocation,
  detectingLocation,
  onDetectLocation,
  searchRadius,
  onRadiusChange,
  loading,
  onSearchSubmit,
  selectedFilters,
  onFilterToggle,
  selectedSource,
  onSourceSelect,
  usOnly,
  minSalary,
  salaryRateType,
  includeUnlistedSalary,
  onMinSalaryChange,
  hidePipelineJobs,
  inPipelineCount,
  onToggleHidePipelineJobs,
  onResetFilters,
}) => {
  return (
    <>
      {/* Header Banner */}
      <div className="bg-gradient-to-r from-emerald-950/40 via-slate-900 to-slate-900 border border-emerald-800/30 rounded-3xl p-6 sm:p-8 shrink-0">
        <div className="max-w-3xl space-y-3">
          <div className="flex items-center space-x-2 text-emerald-400 font-semibold text-xs tracking-wide uppercase">
            <Compass className="w-4 h-4" />
            <span>Multi-Board Live Job Aggregator</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
            Discover Active Tech Opportunities
          </h1>
          <p className="text-slate-400 text-sm">
            Searches directly across{' '}
            <span className="text-slate-200 font-medium">
              Big Tech Careers (Google, Microsoft, Amazon, Apple, NVIDIA, Netflix, Salesforce)
            </span>
            ,{' '}
            <span className="text-slate-200 font-medium">
              25+ Top Tech ATS Boards (OpenAI, Anthropic, Stripe, Cloudflare, Databricks...)
            </span>
            , <span className="text-slate-200 font-medium">SimplifyJobs (Entry-Level &amp; New Grad)</span>,{' '}
            <span className="text-slate-200 font-medium">LinkedIn</span>,{' '}
            <span className="text-slate-200 font-medium">Glassdoor</span>,{' '}
            <span className="text-slate-200 font-medium">Indeed</span>,{' '}
            <span className="text-slate-200 font-medium">ZipRecruiter</span>,{' '}
            <span className="text-slate-200 font-medium">The Muse</span>,{' '}
            <span className="text-slate-200 font-medium">Himalayas</span>, and{' '}
            <span className="text-slate-200 font-medium">Hacker News</span>.
          </p>

          {/* Quick Career Track Presets */}
          <div className="flex flex-wrap items-center gap-2 pt-2 pb-1">
            <span className="text-xs font-semibold text-slate-400 mr-1">Target Profile:</span>
            <button
              type="button"
              onClick={() => onSelectTrack('all')}
              className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition border ${
                activeTrack === 'all'
                  ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/50 shadow-xs'
                  : 'bg-slate-800/80 text-slate-400 hover:text-white hover:bg-slate-800 border-slate-700/60'
              }`}
              title="Search across all tech roles"
            >
              🌐 All Tech Roles
            </button>
            <button
              type="button"
              onClick={() => onSelectTrack('software')}
              className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition border ${
                activeTrack === 'software'
                  ? 'bg-blue-500/20 text-blue-300 border-blue-500/50 shadow-xs'
                  : 'bg-slate-800/80 text-slate-400 hover:text-white hover:bg-slate-800 border-slate-700/60'
              }`}
              title="Filter for Software Developer, Backend, and Data Engineering roles (Resume 1)"
            >
              💻 Software & Backend (Resume 1)
            </button>
            <button
              type="button"
              onClick={() => onSelectTrack('it_admin')}
              className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition border ${
                activeTrack === 'it_admin'
                  ? 'bg-purple-500/20 text-purple-300 border-purple-500/50 shadow-xs'
                  : 'bg-slate-800/80 text-slate-400 hover:text-white hover:bg-slate-800 border-slate-700/60'
              }`}
              title="Filter for IT Support, Systems Administration, and Desktop roles (Resume 2)"
            >
              🛠️ IT Support & SysAdmin (Resume 2)
            </button>
          </div>

          {/* Search Box */}
          <form onSubmit={onSearchSubmit} className="flex flex-col sm:flex-row gap-2 pt-2">
            {/* Keyword / Role input */}
            <div className="relative flex-[1.6]">
              <Search className="w-4 h-4 absolute left-3.5 top-3 text-slate-400" />
              <input
                type="text"
                placeholder="Role, skills, or keywords (e.g. Senior Python, Full Stack, React)..."
                value={query}
                onChange={(e) => onQueryChange(e.target.value)}
                className="w-full pl-10 pr-10 py-2.5 bg-slate-800/90 border border-slate-700 rounded-xl text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/50"
              />
              {query && (
                <button
                  type="button"
                  onClick={onClearQuery}
                  className="absolute right-3.5 top-3 text-slate-400 hover:text-slate-100 transition"
                  title="Clear search query"
                >
                  <X className="w-4 h-4" />
                </button>
              )}
            </div>

            {/* Location Input with GPS detection */}
            <div className="relative flex-1">
              <MapPin className="w-4 h-4 absolute left-3.5 top-3 text-emerald-400" />
              <input
                type="text"
                placeholder="City, State or ZIP..."
                value={searchLocation}
                onChange={(e) => onLocationChange(e.target.value)}
                className="w-full pl-10 pr-14 py-2.5 bg-slate-800/90 border border-slate-700 rounded-xl text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/50"
              />
              <div className="absolute right-2 top-2 flex items-center space-x-1">
                {searchLocation ? (
                  <button
                    type="button"
                    onClick={onClearLocation}
                    className="text-slate-400 hover:text-slate-100 transition p-1"
                    title="Clear location"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                ) : null}
                <button
                  type="button"
                  onClick={onDetectLocation}
                  disabled={detectingLocation}
                  className="text-slate-400 hover:text-emerald-400 transition p-1 rounded-md hover:bg-slate-700/60"
                  title="Use my current location (GPS / Geolocation)"
                >
                  <Navigation className={`w-3.5 h-3.5 ${detectingLocation ? 'animate-spin text-emerald-400' : ''}`} />
                </button>
              </div>
            </div>

            {/* Radius Dropdown */}
            <div className="flex items-center sm:w-36">
              <select
                value={searchRadius}
                onChange={(e) => onRadiusChange(Number(e.target.value))}
                className="w-full py-2.5 px-3 bg-slate-800/90 border border-slate-700 rounded-xl text-xs sm:text-sm text-slate-200 focus:outline-none focus:ring-2 focus:ring-emerald-500/50 cursor-pointer"
                title="Search radius in miles"
              >
                <option value={10}>Within 10 mi</option>
                <option value={25}>Within 25 mi</option>
                <option value={50}>Within 50 mi</option>
                <option value={100}>Within 100 mi</option>
                <option value={0}>Entire US / Any</option>
              </select>
            </div>

            {/* Search Submit Button */}
            <button
              type="submit"
              disabled={loading}
              className="px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-sm shadow-md transition flex items-center justify-center space-x-2 disabled:opacity-50"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
              <span>Search</span>
            </button>
          </form>
        </div>
      </div>

      {/* Active Filter Indicators Bar */}
      {(query.trim() ||
        selectedFilters.length > 0 ||
        selectedSource !== 'all' ||
        usOnly ||
        searchLocation.trim() ||
        minSalary > 0 ||
        !includeUnlistedSalary) && (
        <div className="flex flex-wrap items-center gap-2 p-2.5 bg-slate-800/50 border border-slate-700/50 rounded-xl text-xs">
          <span className="text-slate-400 flex items-center gap-1.5 font-medium">
            <Filter className="w-3.5 h-3.5 text-emerald-400" />
            <span>
              Active filters (
              {[
                query.trim(),
                searchLocation.trim() ? `near:${searchLocation}` : '',
                minSalary > 0 ? `min:${minSalary}` : '',
                !includeUnlistedSalary ? 'verified-pay-only' : '',
                ...selectedFilters,
                selectedSource !== 'all' ? selectedSource : '',
              ].filter(Boolean).length}
              ):
            </span>
          </span>

          {/* Compensation Pill */}
          {minSalary > 0 && (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-950/70 text-emerald-300 border border-emerald-500/40 font-medium shadow-xs">
              <DollarSign className="w-3 h-3 text-emerald-400" />
              <span>
                Pay:{' '}
                <strong>
                  {salaryRateType === 'hourly'
                    ? `$${Math.round(minSalary / 2080)}/hr+`
                    : `$${Math.round(minSalary / 1000)}k/yr+`}
                </strong>
                {!includeUnlistedSalary && ' (Verified)'}
              </span>
              <button
                type="button"
                onClick={() => onMinSalaryChange(0)}
                className="hover:text-white transition p-0.5 rounded-full hover:bg-emerald-800/50"
                title="Remove salary filter"
              >
                <X className="w-3 h-3" />
              </button>
            </span>
          )}

          {/* Location Pill */}
          {searchLocation.trim() && (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-950/70 text-emerald-300 border border-emerald-500/40 font-medium shadow-xs">
              <MapPin className="w-3 h-3 text-emerald-400" />
              <span>
                Near: <strong>{searchLocation}</strong> {searchRadius > 0 ? `(within ${searchRadius} mi)` : ''}
              </span>
              <button
                type="button"
                onClick={onClearLocation}
                className="hover:text-white transition p-0.5 rounded-full hover:bg-emerald-800/50"
                title="Remove location filter"
              >
                <X className="w-3 h-3" />
              </button>
            </span>
          )}

          {/* Custom Search Query Pill */}
          {query.trim() && (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-950/70 text-emerald-300 border border-emerald-500/40 font-medium shadow-xs">
              <span>
                Search: <strong>"{query}"</strong>
              </span>
              <button
                type="button"
                onClick={onClearQuery}
                className="hover:text-white transition p-0.5 rounded-full hover:bg-emerald-800/50"
                title="Remove search query"
              >
                <X className="w-3 h-3" />
              </button>
            </span>
          )}

          {/* Selected Category Filter Pills */}
          {selectedFilters.map((filterId) => {
            const option = ALL_FILTER_OPTIONS.find((o) => o.id === filterId);
            if (!option) return null;
            const groupPrefix =
              option.category === 'experience'
                ? 'Exp'
                : option.category === 'language'
                ? 'Tech'
                : option.category === 'role'
                ? 'Role'
                : 'Work';
            return (
              <span
                key={filterId}
                className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-950/70 text-emerald-300 border border-emerald-500/40 font-medium shadow-xs"
              >
                <span className="text-emerald-400/70 font-normal">{groupPrefix}:</span>
                <strong>{option.label}</strong>
                <button
                  type="button"
                  onClick={() => onFilterToggle(filterId)}
                  className="hover:text-white transition p-0.5 rounded-full hover:bg-emerald-800/50"
                  title={`Remove ${option.label} filter`}
                >
                  <X className="w-3 h-3" />
                </button>
              </span>
            );
          })}

          {/* Source Board Pill */}
          {selectedSource !== 'all' && (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-950/70 text-emerald-300 border border-emerald-500/40 font-medium shadow-xs">
              <span className="text-emerald-400/70 font-normal">Source:</span>
              <strong>{SOURCE_FILTERS.find((s) => s.id === selectedSource)?.label || selectedSource}</strong>
              <button
                type="button"
                onClick={() => onSourceSelect('all')}
                className="hover:text-white transition p-0.5 rounded-full hover:bg-emerald-800/50"
                title="Reset to All Sources"
              >
                <X className="w-3 h-3" />
              </button>
            </span>
          )}

          {/* US Only Pill */}
          {usOnly && (
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-slate-800/80 text-emerald-400 border border-emerald-900/40 font-medium">
              <span>🇺🇸 US Jobs Only</span>
            </span>
          )}

          {/* Hide In Pipeline Pill */}
          {hidePipelineJobs && inPipelineCount > 0 && (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-purple-950/70 text-purple-300 border border-purple-500/40 font-medium shadow-xs">
              <Briefcase className="w-3 h-3 text-purple-400" />
              <span>Hide In Pipeline</span>
              <button
                type="button"
                onClick={onToggleHidePipelineJobs}
                className="hover:text-white transition p-0.5 rounded-full hover:bg-purple-800/50"
                title="Show in-pipeline jobs in discovery"
              >
                <X className="w-3 h-3" />
              </button>
            </span>
          )}

          {/* Clear All Filters Button */}
          {(query.trim() || selectedFilters.length > 0 || selectedSource !== 'all') && (
            <button
              type="button"
              onClick={onResetFilters}
              className="text-slate-400 hover:text-emerald-400 text-xs ml-auto transition underline font-medium"
            >
              Clear all filters
            </button>
          )}
        </div>
      )}
    </>
  );
};
