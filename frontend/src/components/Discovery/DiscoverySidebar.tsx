import React from 'react';
import {
  Briefcase,
  Check,
  ChevronDown,
  ChevronUp,
  DollarSign,
  Eye,
  EyeOff,
  Filter,
  MapPin,
  Navigation,
  Plus,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import { FILTER_GROUPS, SOURCE_FILTERS } from './discoveryFilters';

export interface DiscoverySidebarProps {
  isFiltersExpanded: boolean;
  onToggleFiltersExpanded: () => void;
  query: string;
  selectedFilters: string[];
  selectedSource: string;
  usOnly: boolean;
  onToggleUsOnly: () => void;
  showHiddenOnly: boolean;
  hiddenCount: number;
  onToggleShowHiddenOnly: () => void;
  onOpenManageHidden: () => void;
  hidePipelineJobs: boolean;
  inPipelineCount: number;
  onToggleHidePipelineJobs: () => void;
  searchLocation: string;
  searchRadius: number;
  includeRemote: boolean;
  profileLocation: string;
  detectingLocation: boolean;
  onLocationChange: (loc: string) => void;
  onLocationEnter: () => void;
  onApplyProfileLocation: () => void;
  onClearLocation: () => void;
  onDetectLocation: () => void;
  onRadiusChange: (rad: number) => void;
  onIncludeRemoteToggle: () => void;
  salaryRateType: 'annual' | 'hourly';
  minSalary: number;
  includeUnlistedSalary: boolean;
  profileSalary: string;
  onSalaryRateTypeChange: (type: 'annual' | 'hourly') => void;
  onMinSalaryChange: (val: number) => void;
  onIncludeUnlistedSalaryToggle: () => void;
  onApplyProfileSalary: () => void;
  onSourceSelect: (sourceId: string) => void;
  onFilterToggle: (filterId: string) => void;
  onClearGroup: (groupId: string) => void;
  onResetFilters: () => void;
}

export const DiscoverySidebar: React.FC<DiscoverySidebarProps> = ({
  isFiltersExpanded,
  onToggleFiltersExpanded,
  query,
  selectedFilters,
  selectedSource,
  usOnly,
  onToggleUsOnly,
  showHiddenOnly,
  hiddenCount,
  onToggleShowHiddenOnly,
  onOpenManageHidden,
  hidePipelineJobs,
  inPipelineCount,
  onToggleHidePipelineJobs,
  searchLocation,
  searchRadius,
  includeRemote,
  profileLocation,
  detectingLocation,
  onLocationChange,
  onLocationEnter,
  onApplyProfileLocation,
  onClearLocation,
  onDetectLocation,
  onRadiusChange,
  onIncludeRemoteToggle,
  salaryRateType,
  minSalary,
  includeUnlistedSalary,
  profileSalary,
  onSalaryRateTypeChange,
  onMinSalaryChange,
  onIncludeUnlistedSalaryToggle,
  onApplyProfileSalary,
  onSourceSelect,
  onFilterToggle,
  onClearGroup,
  onResetFilters,
}) => {
  return (
    <>
      {/* Mobile Filter Toggle Bar (Small screens only) */}
      <div className="w-full lg:hidden p-3 bg-slate-950 border-b border-slate-800 shrink-0">
        <button
          type="button"
          onClick={onToggleFiltersExpanded}
          className="w-full flex items-center justify-between p-3 rounded-xl bg-slate-900 border border-slate-800 text-slate-200 font-bold text-xs shadow-md"
        >
          <div className="flex items-center space-x-2">
            <SlidersHorizontal className="w-4 h-4 text-emerald-400" />
            <span>Filter Options & Sources</span>
            {(selectedFilters.length > 0 || selectedSource !== 'all') && (
              <span className="px-2 py-0.5 rounded-full text-[10px] bg-emerald-500/20 text-emerald-300 font-bold border border-emerald-500/40">
                {[...selectedFilters, selectedSource !== 'all' ? selectedSource : ''].filter(Boolean).length} active
              </span>
            )}
          </div>
          <div className="flex items-center space-x-1 text-slate-400 text-xs">
            <span>{isFiltersExpanded ? 'Hide Filters' : 'Show Filters'}</span>
            {isFiltersExpanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
          </div>
        </button>
      </div>

      {/* Left Sidebar: Vertically Oriented Filters (True Independent Scroll Container) */}
      <aside
        className={`${
          isFiltersExpanded ? 'flex' : 'hidden'
        } lg:flex w-full lg:w-80 xl:w-88 shrink-0 border-b lg:border-b-0 lg:border-r border-slate-800 bg-slate-950/60 backdrop-blur-md flex-col h-auto lg:h-full lg:max-h-full min-h-0 overflow-y-auto overscroll-contain p-4 sm:p-5 space-y-4 shadow-xl z-10`}
      >
        {/* Sidebar Title & Reset All */}
        <div className="flex items-center justify-between pb-3 border-b border-slate-800">
          <div className="flex items-center space-x-2 text-white font-bold text-sm">
            <SlidersHorizontal className="w-4 h-4 text-emerald-400" />
            <span>Filters</span>
            {(selectedFilters.length > 0 || selectedSource !== 'all' || query.trim()) && (
              <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 animate-pulse">
                {[...selectedFilters, selectedSource !== 'all' ? selectedSource : '', query.trim()].filter(Boolean).length}
              </span>
            )}
          </div>
          {(selectedFilters.length > 0 || selectedSource !== 'all' || query.trim()) && (
            <button
              type="button"
              onClick={onResetFilters}
              className="text-xs text-slate-400 hover:text-emerald-400 transition underline font-medium"
            >
              Reset all
            </button>
          )}
        </div>

        {/* US Jobs Only Toggle */}
        <button
          type="button"
          onClick={onToggleUsOnly}
          className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl text-xs font-semibold border transition ${
            usOnly
              ? 'bg-emerald-950/70 border-emerald-500/60 text-emerald-300 shadow-xs'
              : 'bg-slate-800/80 border-slate-700/80 text-slate-400 hover:text-white hover:bg-slate-800'
          }`}
          title="Toggle US-Only jobs filter"
        >
          <div className="flex items-center space-x-2">
            <span className="text-sm">🇺🇸</span>
            <span>US Jobs Only</span>
          </div>
          <span className={`w-2.5 h-2.5 rounded-full ${usOnly ? 'bg-emerald-400 animate-pulse' : 'bg-slate-500'}`} />
        </button>

        {/* Hidden Listings Toggle */}
        <div className="flex items-center space-x-2">
          <button
            type="button"
            onClick={onToggleShowHiddenOnly}
            className={`flex-1 flex items-center justify-between px-3.5 py-2.5 rounded-xl text-xs font-semibold border transition ${
              showHiddenOnly
                ? 'bg-amber-950/70 border-amber-500/60 text-amber-300 shadow-xs ring-1 ring-amber-500/30'
                : 'bg-slate-800/80 border-slate-700/80 text-slate-400 hover:text-white hover:bg-slate-800'
            }`}
            title="Toggle between active and hidden listings"
          >
            <div className="flex items-center space-x-2">
              {showHiddenOnly ? <Eye className="w-4 h-4 text-amber-400" /> : <EyeOff className="w-4 h-4 text-slate-400" />}
              <span>{showHiddenOnly ? 'Viewing Hidden' : 'Hidden Listings'}</span>
            </div>
            <span
              className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                showHiddenOnly
                  ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                  : 'bg-slate-900 text-slate-400 border border-slate-700'
              }`}
            >
              {hiddenCount}
            </span>
          </button>
          <button
            type="button"
            onClick={onOpenManageHidden}
            className="px-2.5 py-2.5 rounded-xl text-xs font-semibold border border-slate-700/80 bg-slate-800/80 hover:bg-slate-700 text-slate-300 hover:text-white transition"
            title="Manage hidden listings and company blacklist in Settings"
          >
            Manage
          </button>
        </div>

        {/* Hide In-Pipeline Toggle */}
        <button
          type="button"
          onClick={onToggleHidePipelineJobs}
          className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl text-xs font-semibold border transition ${
            hidePipelineJobs
              ? 'bg-purple-950/70 border-purple-500/60 text-purple-300 shadow-xs'
              : 'bg-slate-800/80 border-slate-700/80 text-slate-400 hover:text-white hover:bg-slate-800'
          }`}
          title="Toggle hiding jobs that are already tracked in your Pipeline Kanban"
        >
          <div className="flex items-center space-x-2">
            <Briefcase className="w-4 h-4 text-purple-400" />
            <span>Hide In Pipeline</span>
          </div>
          <span
            className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
              hidePipelineJobs
                ? 'bg-purple-500/20 text-purple-300 border border-purple-500/40'
                : 'bg-slate-900 text-slate-400 border border-slate-700'
            }`}
          >
            {inPipelineCount}
          </span>
        </button>

        {/* Location & Radius Section */}
        <div className="space-y-3 pt-3 border-t border-slate-800/80">
          <div className="flex items-center justify-between text-xs">
            <div className="flex items-center space-x-2 text-slate-200 font-semibold">
              <MapPin className="w-3.5 h-3.5 text-emerald-400" />
              <span>Location & Radius</span>
            </div>
            {searchLocation && (
              <button
                type="button"
                onClick={onClearLocation}
                className="text-[11px] text-slate-400 hover:text-emerald-400 transition underline font-normal"
              >
                Clear
              </button>
            )}
          </div>

          {/* Quick Location Input */}
          <div className="relative">
            <MapPin className="w-3.5 h-3.5 absolute left-3 top-2.5 text-slate-400" />
            <input
              type="text"
              placeholder="City, State or ZIP..."
              value={searchLocation}
              onChange={(e) => onLocationChange(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  onLocationEnter();
                }
              }}
              className="w-full pl-8 pr-10 py-1.5 bg-slate-800/80 border border-slate-700 rounded-lg text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
            />
            <div className="absolute right-1.5 top-1.5 flex items-center space-x-1">
              <button
                type="button"
                onClick={onDetectLocation}
                disabled={detectingLocation}
                className="text-slate-400 hover:text-emerald-400 p-1 rounded hover:bg-slate-700/50 transition"
                title="Detect current location"
              >
                <Navigation className={`w-3 h-3 ${detectingLocation ? 'animate-spin text-emerald-400' : ''}`} />
              </button>
            </div>
          </div>

          {/* Use Profile Location Shortcut */}
          {profileLocation && profileLocation !== searchLocation && (
            <button
              type="button"
              onClick={onApplyProfileLocation}
              className="text-[11px] text-emerald-400 hover:text-emerald-300 transition flex items-center space-x-1"
            >
              <span className="text-slate-400">Profile:</span>
              <span className="font-semibold underline truncate max-w-[180px]">{profileLocation}</span>
            </button>
          )}

          {/* Radius Selector Chips */}
          <div className="space-y-1">
            <div className="flex items-center justify-between text-[11px] text-slate-400">
              <span>Radius (miles):</span>
              <span className="text-emerald-400 font-semibold">{searchRadius > 0 ? `${searchRadius} mi` : 'Anywhere'}</span>
            </div>
            <div className="grid grid-cols-4 gap-1">
              {[10, 25, 50, 100].map((r) => (
                <button
                  key={r}
                  type="button"
                  onClick={() => onRadiusChange(r)}
                  className={`py-1 text-center rounded-lg text-xs font-medium border transition ${
                    searchRadius === r
                      ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/60 font-semibold ring-1 ring-emerald-500/30'
                      : 'bg-slate-800/70 text-slate-400 border-slate-700/60 hover:text-slate-200 hover:bg-slate-800'
                  }`}
                >
                  {r}m
                </button>
              ))}
            </div>
          </div>

          {/* Include Remote Toggle Checkbox */}
          <label className="flex items-center space-x-2 text-xs text-slate-300 cursor-pointer pt-0.5">
            <input
              type="checkbox"
              checked={includeRemote}
              onChange={onIncludeRemoteToggle}
              className="rounded bg-slate-800 border-slate-700 text-emerald-500 focus:ring-emerald-500/40"
            />
            <span>Include Remote Jobs</span>
          </label>
        </div>

        {/* Compensation / Desired Salary Section */}
        <div className="space-y-3 pt-3 border-t border-slate-800/80">
          <div className="flex items-center justify-between text-xs">
            <div className="flex items-center space-x-2 text-slate-200 font-semibold">
              <DollarSign className="w-3.5 h-3.5 text-emerald-400" />
              <span>Compensation</span>
              {minSalary > 0 && (
                <span className="px-1.5 py-0.2 rounded-full text-[10px] font-bold bg-emerald-950 text-emerald-300 border border-emerald-500/40">
                  {salaryRateType === 'hourly' ? `$${Math.round(minSalary / 2080)}/hr+` : `$${Math.round(minSalary / 1000)}k+`}
                </span>
              )}
            </div>
            {minSalary > 0 && (
              <button
                type="button"
                onClick={() => onMinSalaryChange(0)}
                className="text-[11px] text-slate-400 hover:text-emerald-400 transition underline font-normal"
              >
                Reset
              </button>
            )}
          </div>

          {/* Rate Switcher: Annual vs Hourly */}
          <div className="grid grid-cols-2 gap-1 p-0.5 bg-slate-900 border border-slate-800 rounded-xl">
            <button
              type="button"
              onClick={() => onSalaryRateTypeChange('annual')}
              className={`py-1 text-center rounded-lg text-xs font-semibold transition ${
                salaryRateType === 'annual'
                  ? 'bg-slate-800 text-emerald-300 shadow-xs'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Annual ($/yr)
            </button>
            <button
              type="button"
              onClick={() => onSalaryRateTypeChange('hourly')}
              className={`py-1 text-center rounded-lg text-xs font-semibold transition ${
                salaryRateType === 'hourly'
                  ? 'bg-slate-800 text-emerald-300 shadow-xs'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Hourly ($/hr)
            </button>
          </div>

          {/* Quick Preset Chips */}
          <div className="space-y-1">
            <div className="flex items-center justify-between text-[11px] text-slate-400">
              <span>Minimum Pay:</span>
              <span className="text-emerald-400 font-semibold">
                {minSalary > 0
                  ? salaryRateType === 'hourly'
                    ? `$${Math.round(minSalary / 2080)}/hr (~$${Math.round(minSalary / 1000)}k/yr)`
                    : `$${Math.round(minSalary / 1000)}k/yr (~$${Math.round(minSalary / 2080)}/hr)`
                  : 'Any pay'}
              </span>
            </div>
            <div className="grid grid-cols-3 gap-1">
              {(salaryRateType === 'hourly'
                ? [
                    { label: 'Any', value: 0 },
                    { label: '$25/hr', value: 25 * 2080 },
                    { label: '$35/hr', value: 35 * 2080 },
                    { label: '$45/hr', value: 45 * 2080 },
                    { label: '$55/hr', value: 55 * 2080 },
                    { label: '$70/hr', value: 70 * 2080 },
                  ]
                : [
                    { label: 'Any', value: 0 },
                    { label: '$50k', value: 50000 },
                    { label: '$70k', value: 70000 },
                    { label: '$90k', value: 90000 },
                    { label: '$110k', value: 110000 },
                    { label: '$130k', value: 130000 },
                  ]
              ).map((preset) => (
                <button
                  key={preset.label}
                  type="button"
                  onClick={() => onMinSalaryChange(preset.value)}
                  className={`py-1 text-center rounded-lg text-xs font-medium border transition ${
                    minSalary === preset.value
                      ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/60 font-semibold ring-1 ring-emerald-500/30'
                      : 'bg-slate-800/70 text-slate-400 border-slate-700/60 hover:text-slate-200 hover:bg-slate-800'
                  }`}
                >
                  {preset.label}
                </button>
              ))}
            </div>
          </div>

          {/* Custom Min Input */}
          <div className="relative">
            <span className="absolute left-3 top-2 text-xs text-slate-500 font-semibold">$</span>
            <input
              type="number"
              placeholder={salaryRateType === 'hourly' ? 'Custom /hr (e.g. 40)' : 'Custom /yr (e.g. 85000)'}
              value={
                minSalary > 0
                  ? salaryRateType === 'hourly'
                    ? Math.round(minSalary / 2080)
                    : minSalary
                  : ''
              }
              onChange={(e) => {
                const val = Number(e.target.value);
                if (salaryRateType === 'hourly') {
                  onMinSalaryChange(val > 0 ? val * 2080 : 0);
                } else {
                  onMinSalaryChange(val > 0 ? val : 0);
                }
              }}
              className="w-full pl-7 pr-12 py-1.5 bg-slate-800/80 border border-slate-700 rounded-lg text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
            />
            <span className="absolute right-3 top-2 text-[10px] text-slate-500 font-semibold uppercase">
              {salaryRateType === 'hourly' ? '/hr' : '/yr'}
            </span>
          </div>

          {/* Profile Salary Target Shortcut */}
          {profileSalary && (
            <button
              type="button"
              onClick={onApplyProfileSalary}
              className="text-[11px] text-emerald-400 hover:text-emerald-300 transition flex items-center space-x-1"
            >
              <span className="text-slate-400">Profile Target:</span>
              <span className="font-semibold underline truncate max-w-[160px]">{profileSalary}</span>
            </button>
          )}

          {/* Include Unlisted Compensation Toggle */}
          <label className="flex items-start space-x-2 text-xs text-slate-300 cursor-pointer pt-0.5">
            <input
              type="checkbox"
              checked={includeUnlistedSalary}
              onChange={onIncludeUnlistedSalaryToggle}
              className="mt-0.5 rounded bg-slate-800 border-slate-700 text-emerald-500 focus:ring-emerald-500/40"
            />
            <div className="flex flex-col">
              <span className="font-medium text-slate-200 text-xs">Include Unlisted Pay</span>
              <span className="text-[10px] text-slate-500">
                {includeUnlistedSalary ? 'Showing roles with undisclosed pay' : 'Only showing roles with verified pay'}
              </span>
            </div>
          </label>
        </div>

        {/* Source Platform Section */}
        <div className="space-y-2 pt-2 border-t border-slate-800/80">
          <div className="flex items-center justify-between text-xs">
            <div className="flex items-center space-x-2 text-slate-200 font-semibold">
              <Filter className="w-3.5 h-3.5 text-emerald-400" />
              <span>Source Platform</span>
              {selectedSource !== 'all' && (
                <span className="px-1.5 py-0.2 rounded-full text-[10px] font-bold bg-emerald-950 text-emerald-300 border border-emerald-500/40">
                  1
                </span>
              )}
            </div>
            {selectedSource !== 'all' && (
              <button
                type="button"
                onClick={() => onSourceSelect('all')}
                className="text-[11px] text-slate-400 hover:text-emerald-400 transition underline font-normal"
              >
                Clear
              </button>
            )}
          </div>
          <div className="flex flex-wrap gap-1.5 pt-1">
            {SOURCE_FILTERS.map((s) => {
              const isActive = selectedSource === s.id;
              return (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => onSourceSelect(s.id)}
                  className={`inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-lg text-xs transition border ${
                    isActive
                      ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/60 font-semibold shadow-xs ring-1 ring-emerald-500/30'
                      : 'bg-slate-800/70 hover:bg-slate-700/80 text-slate-300 border-slate-700/60 hover:text-white'
                  }`}
                  title={
                    isActive
                      ? s.id === 'all'
                        ? 'All sources active'
                        : `Click to remove "${s.label}" filter`
                      : `Click to filter by "${s.label}"`
                  }
                >
                  {isActive && <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />}
                  <span>{s.label}</span>
                  {isActive ? (
                    s.id === 'all' ? (
                      <Check className="w-3 h-3 ml-0.5 opacity-80" />
                    ) : (
                      <X className="w-3 h-3 ml-0.5 opacity-80 hover:opacity-100" />
                    )
                  ) : (
                    <Plus className="w-3 h-3 ml-0.5 opacity-30 hover:opacity-80" />
                  )}
                </button>
              );
            })}
          </div>
        </div>

        {/* Categorized Filter Groups (Vertical Stack) */}
        {FILTER_GROUPS.map((group) => {
          const activeInGroup = group.options.filter((opt) => selectedFilters.includes(opt.id));
          return (
            <div key={group.id} className="space-y-2 pt-3 border-t border-slate-800/80">
              <div className="flex items-center justify-between text-xs">
                <div className="flex items-center space-x-2 text-slate-200 font-semibold">
                  <span>{group.icon}</span>
                  <span>{group.title}</span>
                  {activeInGroup.length > 0 && (
                    <span className="px-1.5 py-0.2 rounded-full text-[10px] font-bold bg-emerald-950 text-emerald-300 border border-emerald-500/40">
                      {activeInGroup.length}
                    </span>
                  )}
                </div>
                {activeInGroup.length > 0 && (
                  <button
                    type="button"
                    onClick={() => onClearGroup(group.id)}
                    className="text-[11px] text-slate-400 hover:text-emerald-400 transition underline font-normal"
                  >
                    Clear
                  </button>
                )}
              </div>
              <div className="flex flex-wrap gap-1.5 pt-1">
                {group.options.map((option) => {
                  const isActive = selectedFilters.includes(option.id);
                  return (
                    <button
                      key={option.id}
                      type="button"
                      onClick={() => onFilterToggle(option.id)}
                      className={`inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-lg text-xs transition border ${
                        isActive
                          ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/60 font-semibold shadow-xs ring-1 ring-emerald-500/30'
                          : 'bg-slate-800/70 hover:bg-slate-700/80 text-slate-300 border-slate-700/60 hover:text-white'
                      }`}
                      title={
                        isActive ? `Click to remove "${option.label}" filter` : `Click to filter by "${option.label}"`
                      }
                    >
                      {isActive && <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />}
                      <span>{option.label}</span>
                      {isActive ? (
                        <X className="w-3 h-3 ml-0.5 opacity-80 hover:opacity-100" />
                      ) : (
                        <Plus className="w-3 h-3 ml-0.5 opacity-30 hover:opacity-80" />
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          );
        })}
      </aside>
    </>
  );
};
