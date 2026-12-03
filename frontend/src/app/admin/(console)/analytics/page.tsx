"use client";

import dynamic from "next/dynamic";
import { useEffect, useMemo, useState } from "react";
import { BarList, ColumnChart, TierStack } from "@/components/admin/charts";
import { Badge, Card, EmptyState, ErrorText, fmtMonth, fmtNum, fmtPct, inputClass, Loading, PageTitle, PrivacyChip, Segmented, Table, td, th } from "@/components/admin/ui";
import { HAZARD_RAMP, RAMP, type HazardPoint, type MapPoint } from "@/components/admin/VulnerabilityMap";
import { AdminProgram, Barangay, DemandData, getDemand, HAZARD_FIELDS, HazardLevel, listBarangays, listPrograms } from "@/lib/adminApi";
import { BarangayAgg, BarangayTrend, barangayTrends, byBarangay, byMonth, byProgram, byTier, filterDemand, monthsFor, programLabel, Range, RANGE_OPTIONS, sum, UNTAGGED } from "@/lib/adminAnalytics";

// "View Geographic Vulnerability Heatmap" (Fig. 10). Built only from
// anonymized demand_logs aggregates: barangay × program × vulnerability tier × month.

const VulnerabilityMap = dynamic(() => import("@/components/admin/VulnerabilityMap"), {
  ssr: false,
  loading: () => <div className="h-[420px] animate-pulse rounded-2xl bg-gray-100 dark:bg-white/5" />,
});

type Metric = "high_share" | "high_count" | "gap";
const METRICS: { value: Metric; label: string; legend: string }[] = [
  { value: "high_share", label: "High-risk share", legend: "share of assessed households classified high risk" },
  { value: "high_count", label: "High-risk count", legend: "number of high-risk households" },
  { value: "gap", label: "Eligibility gap", legend: "households that matched no program" },
];

type HazardLayer = "off" | "worst" | "flood_level" | "landslide_level" | "storm_surge_level";
const HAZARD_LAYERS: { value: HazardLayer; label: string }[] = [
  { value: "off", label: "Off" },
  { value: "worst", label: "Worst hazard" },
  ...HAZARD_FIELDS.map((h) => ({ value: h.key as HazardLayer, label: h.label })),
];
// The PWD ID and the Senior Citizen ID (OSCA) are IDs for a category of person, not aid programs,
// so the heatmap leaves them out of the program filter and "Programs matched".
// Assessments are still counted in every total.
const isPersonCategory = (p: AdminProgram) => /\((PWD|OSCA)\)/i.test(p.program_name);

const LEVEL_NUM: Record<HazardLevel, number> = { none: 0, low: 1, moderate: 2, high: 3 };
const LEVEL_NAME = ["None", "Low", "Moderate", "High"];

/** "Map Housing and Infrastructure Exposure" (Appendix R #26): hazard triangles per barangay. */
function hazardPoints(barangays: Barangay[], layer: HazardLayer): HazardPoint[] {
  if (layer === "off") return [];
  const out: HazardPoint[] = [];
  for (const b of barangays) {
    if (b.latitude == null || b.longitude == null) continue;
    const levels = HAZARD_FIELDS.map((h) => (b[h.key] ? LEVEL_NUM[b[h.key] as HazardLevel] : null));
    const level = layer === "worst" ? Math.max(...levels.map((v) => v ?? 0)) : levels[HAZARD_FIELDS.findIndex((h) => h.key === layer)] ?? 0;
    if (level <= 0) continue;
    const label = HAZARD_FIELDS.map((h, i) => `${h.label}: ${levels[i] == null ? "not assessed" : LEVEL_NAME[levels[i]!]}`).join(" · ");
    out.push({ code: b.barangay_code, name: b.barangay_name, lat: b.latitude, lng: b.longitude, level: level as 1 | 2 | 3, label });
  }
  return out;
}

export default function AnalyticsPage() {
  const [demand, setDemand] = useState<DemandData | null>(null);
  const [barangays, setBarangays] = useState<Barangay[]>([]);
  const [programs, setPrograms] = useState<AdminProgram[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [range, setRange] = useState<Range>("6m");
  const [program, setProgram] = useState("all");
  const [metric, setMetric] = useState<Metric>("high_share");
  const [focus, setFocus] = useState<string | null>(null);
  const [showTable, setShowTable] = useState(false);
  const [hazardLayer, setHazardLayer] = useState<HazardLayer>("off");

  useEffect(() => {
    Promise.all([getDemand(12), listBarangays(), listPrograms()])
      .then(([d, b, p]) => {
        setDemand(d);
        setBarangays(b);
        setPrograms(p);
      })
      .catch((e) => setError(e.message));
  }, []);

  const months = useMemo(() => (demand ? monthsFor(demand.months, range) : []), [demand, range]);
  const rows = useMemo(() => (demand ? filterDemand(demand, months, program) : []), [demand, months, program]);
  const aggs = useMemo(() => byBarangay(rows), [rows]);
  const bMeta = Object.fromEntries(barangays.map((b) => [b.barangay_code, b]));
  const bName = (code: string) => (code === UNTAGGED ? "Unlisted barangay" : bMeta[code]?.barangay_name ?? code);

  const valueOf = (a: BarangayAgg) => (metric === "high_share" ? a.high / Math.max(1, a.total) : metric === "high_count" ? a.high : a.gap);
  const fmtValue = (v: number) => (metric === "high_share" ? fmtPct(v, 0) : fmtNum(v));
  const metricMeta = METRICS.find((m) => m.value === metric)!;
  const points: MapPoint[] = aggs
    .filter((a) => bMeta[a.code]?.latitude != null && bMeta[a.code]?.longitude != null)
    .map((a) => ({
      code: a.code,
      name: bMeta[a.code].barangay_name,
      lat: bMeta[a.code].latitude!,
      lng: bMeta[a.code].longitude!,
      total: a.total,
      value: valueOf(a),
      label: `${metricMeta.label}: <strong>${fmtValue(valueOf(a))}</strong>`,
    }));
  const offMap = aggs.filter((a) => !points.some((p) => p.code === a.code)).reduce((n, a) => n + a.total, 0);
  const maxValue = Math.max(0, ...points.map((p) => p.value));
  const ranked = [...aggs].sort((a, b) => valueOf(b) - valueOf(a));

  const focusAgg = focus ? aggs.find((a) => a.code === focus) : null;
  const focusRows = focus ? rows.filter((r) => (r.barangay_code ?? UNTAGGED) === focus) : rows;
  const tiers = byTier(focusRows);
  const trend = byMonth(focusRows, months);
  const hidden = new Set(programs.filter(isPersonCategory).map((p) => p.program_id));
  const shownPrograms = programs.filter((p) => !hidden.has(p.program_id));
  const matched = demand ? byProgram(demand, months, focus ?? undefined).filter((m) => !hidden.has(m.id)) : [];
  const total = sum(rows);
  const trends = useMemo(() => barangayTrends(rows, months), [rows, months]);
  const trendOf = Object.fromEntries(trends.map((t) => [t.code, t]));
  const moving = trends
    .filter((t) => t.direction === "rising" || t.direction === "falling" || t.volatile)
    .sort((a, b) => Math.abs(b.change ?? 0) - Math.abs(a.change ?? 0));

  return (
    <>
      <PageTitle title="Vulnerability Heatmap" description="Where households with the greatest need are concentrated, based on completed assessments. No names, numbers or chat content are stored — only anonymized counts per barangay." actions={<PrivacyChip />} />
      {error && <div className="mb-4"><ErrorText>{error}</ErrorText></div>}

      {/* One filter row above all charts */}
      <div className="mb-4 flex flex-col gap-2 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap gap-2">
          <Segmented label="Time range" value={range} onChange={setRange} options={RANGE_OPTIONS} />
          <Segmented label="Map metric" value={metric} onChange={setMetric} options={METRICS} />
          <select aria-label="Hazard overlay" className={`${inputClass} w-auto`} value={hazardLayer} onChange={(e) => setHazardLayer(e.target.value as HazardLayer)}>
            {HAZARD_LAYERS.map((h) => <option key={h.value} value={h.value}>Hazard overlay: {h.label}</option>)}
          </select>
        </div>
        <select aria-label="Program" className={`${inputClass} lg:w-64`} value={program} onChange={(e) => setProgram(e.target.value)}>
          <option value="all">All assessments</option>
          {shownPrograms.map((p) => <option key={p.program_id} value={p.program_id}>Matched: {programLabel(programs, p.program_id)}</option>)}
        </select>
      </div>

      {!demand && !error && <Loading />}
      {demand && total === 0 && (
        <EmptyState title="No assessments in this period">
          The map fills in as citizens complete assessments. Each finished assessment adds one anonymized record for its barangay.
        </EmptyState>
      )}
      {demand && total > 0 && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
            <Card
              className="xl:col-span-2"
              title="Barangays"
              subtitle={`${fmtMonth(months[0])} – ${fmtMonth(months[months.length - 1])} · click a circle to focus`}
              actions={<button type="button" onClick={() => setShowTable((v) => !v)} className="text-xs font-semibold text-brand-700 hover:underline dark:text-brand-300">{showTable ? "Show map" : "Show as table"}</button>}
            >
              {showTable ? (
                <Table>
                  <thead>
                    <tr>
                      <th className={th}>Barangay</th>
                      <th className={`${th} text-right`}>Assessments</th>
                      <th className={`${th} text-right`}>High</th>
                      <th className={`${th} text-right`}>Moderate</th>
                      <th className={`${th} text-right`}>Low</th>
                      <th className={`${th} text-right`}>No match</th>
                      <th className={th}>Trend</th>
                    </tr>
                  </thead>
                  <tbody>
                    {ranked.map((a) => (
                      <tr key={a.code}>
                        <td className={td}>{bName(a.code)}</td>
                        <td className={`${td} text-right tabular-nums`}>{fmtNum(a.total)}</td>
                        <td className={`${td} text-right tabular-nums`}>{fmtNum(a.high)}</td>
                        <td className={`${td} text-right tabular-nums`}>{fmtNum(a.moderate)}</td>
                        <td className={`${td} text-right tabular-nums`}>{fmtNum(a.low)}</td>
                        <td className={`${td} text-right tabular-nums`}>{fmtNum(a.gap)}</td>
                        <td className={td}><TrendBadge t={trendOf[a.code]} /></td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
              ) : (
                <>
                  <VulnerabilityMap points={points} maxValue={maxValue} onSelect={setFocus} hazards={hazardPoints(barangays, hazardLayer)} />
                  <div className="mt-3 flex flex-col gap-2 text-[11px] text-gray-500 sm:flex-row sm:items-center sm:justify-between dark:text-gray-400">
                    <div className="flex items-center gap-2">
                      <span>Low</span>
                      <div className="flex overflow-hidden rounded-full">
                        {RAMP.map((c) => <span key={c} className="h-2.5 w-7" style={{ background: c }} />)}
                      </div>
                      <span>High · {metricMeta.legend}</span>
                    </div>
                    <span>Circle size = number of assessments</span>
                  </div>
                  {hazardLayer !== "off" && (
                    <div className="mt-2 flex items-center gap-2 text-[11px] text-gray-500 dark:text-gray-400">
                      <span>{HAZARD_LAYERS.find((h) => h.value === hazardLayer)?.label}:</span>
                      {(["Low", "Moderate", "High"] as const).map((l, i) => (
                        <span key={l} className="inline-flex items-center gap-1">
                          <svg width="12" height="12" viewBox="0 0 20 20" aria-hidden="true"><path d="M10 2 L19 18 L1 18 Z" fill={HAZARD_RAMP[i]} /></svg>
                          {l}
                        </span>
                      ))}
                      <span>· HazardHunterPH / Project NOAH, by barangay</span>
                    </div>
                  )}
                  {offMap > 0 && (
                    <p className="mt-2 text-[11px] text-amber-700 dark:text-amber-300">
                      {fmtNum(offMap)} assessments are from barangays without map coordinates — add them in Office Directory → Barangays. They still count in the table and charts.
                    </p>
                  )}
                </>
              )}
            </Card>

            <Card
              title={focusAgg ? bName(focusAgg.code) : "All barangays"}
              subtitle={`${fmtNum(sum(focusRows))} assessments${program !== "all" ? ` · matched ${programLabel(programs, program)}` : ""}`}
              actions={focus ? <button type="button" onClick={() => setFocus(null)} className="text-xs font-semibold text-brand-700 hover:underline dark:text-brand-300">Clear</button> : undefined}
            >
              <TierStack {...tiers} />
              <p className="mb-3 mt-6 text-xs font-semibold text-gray-500 dark:text-gray-400">Programs matched</p>
              {matched.length ? <BarList data={matched.slice(0, 6).map((p) => ({ label: programLabel(programs, p.id), value: p.value }))} /> : <p className="text-xs text-gray-400">No program matches.</p>}
            </Card>
          </div>

          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            <Card title="Seasonal demand" subtitle={focusAgg ? `Assessments per month in ${bName(focusAgg.code)}` : "Assessments per month, all barangays"}>
              <ColumnChart ariaLabel="Assessments per month" data={trend.map((t) => ({ label: fmtMonth(t.month), value: t.value }))} />
            </Card>
            <Card title={`Top barangays · ${metricMeta.label.toLowerCase()}`} subtitle="Where outreach may have the most impact">
              <BarList
                data={ranked.slice(0, 8).map((a) => ({ label: bName(a.code), value: valueOf(a), sub: metric === "high_share" ? `${fmtNum(a.high)} of ${fmtNum(a.total)}` : undefined }))}
                format={fmtValue}
                max={metric === "high_share" ? 1 : undefined}
              />
            </Card>
          </div>

          <Card
            title="Rising and falling"
            subtitle={months.length >= 2
              ? `Change in the high-risk share from ${fmtMonth(months[months.length - 2])} to ${fmtMonth(months[months.length - 1])}. Months with fewer than 3 assessments are left out.`
              : "Pick a longer time range to compare months."}
          >
            {moving.length === 0 ? (
              <p className="text-xs text-gray-500 dark:text-gray-400">No barangay changed by 10 points or more, and none swung sharply month to month.</p>
            ) : (
              <Table>
                <thead>
                  <tr>
                    <th className={th}>Barangay</th>
                    <th className={`${th} text-right`}>Before</th>
                    <th className={`${th} text-right`}>Latest</th>
                    <th className={`${th} text-right`}>Change</th>
                    <th className={th}>Trend</th>
                  </tr>
                </thead>
                <tbody>
                  {moving.map((t) => (
                    <tr key={t.code}>
                      <td className={td}>{bName(t.code)}</td>
                      <td className={`${td} text-right tabular-nums`}>{t.prev === null ? "—" : fmtPct(t.prev, 0)}</td>
                      <td className={`${td} text-right tabular-nums`}>{t.last === null ? "—" : fmtPct(t.last, 0)}</td>
                      <td className={`${td} text-right tabular-nums`}>{t.change === null ? "—" : `${t.change > 0 ? "+" : ""}${Math.round(t.change * 100)} pts`}</td>
                      <td className={td}><TrendBadge t={t} /></td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            )}
          </Card>
        </div>
      )}
    </>
  );
}

function TrendBadge({ t }: { t?: BarangayTrend }) {
  if (!t) return null;
  return (
    <span className="inline-flex flex-wrap gap-1">
      {t.direction === "rising" && <Badge tone="red">▲ Rising</Badge>}
      {t.direction === "falling" && <Badge tone="green">▼ Falling</Badge>}
      {t.direction === "steady" && <Badge tone="gray">Steady</Badge>}
      {t.direction === "unknown" && <span className="text-xs text-gray-400">Not enough data</span>}
      {t.volatile && <Badge tone="amber">Volatile</Badge>}
    </span>
  );
}
