import { useEffect, useMemo, useState } from "react";
import {
    LineChart,
    Line,
    XAxis,
    YAxis,
    Tooltip,
    CartesianGrid,
    ResponsiveContainer,
    ReferenceLine,
    Scatter,
} from "recharts";

const API_BASE = "http://127.0.0.1:8000";

function fmt(n) {
    if (n === null || n === undefined) return "";
    return new Intl.NumberFormat("en-IN").format(n);
}

export default function Explore() {
    const [diseaseKey, setDiseaseKey] = useState("covid");
    const [stateKey, setStateKey] = useState("MH");

    const [series, setSeries] = useState([]);
    const [cp, setCp] = useState(null);
    const [under, setUnder] = useState(null);
    const [loading, setLoading] = useState(false);
    const [err, setErr] = useState("");

    async function fetchAll() {
        setLoading(true);
        setErr("");

        try {
            const tsUrl = `${API_BASE}/api/timeseries?disease_key=${encodeURIComponent(
                diseaseKey
            )}&state=${encodeURIComponent(stateKey)}`;

            const cpUrl = `${API_BASE}/api/change_points?disease_key=${encodeURIComponent(
                diseaseKey
            )}&state=${encodeURIComponent(stateKey)}`;

            const underUrl = `${API_BASE}/api/understanding?disease_key=${encodeURIComponent(
                diseaseKey
            )}&state=${encodeURIComponent(stateKey)}&roll_weeks=4`;

            const [tsRes, cpRes, underRes] = await Promise.all([
                fetch(tsUrl),
                fetch(cpUrl),
                fetch(underUrl),
            ]);

            const tsJson = await tsRes.json();
            const cpJson = await cpRes.json();
            const underJson = await underRes.json();

            setSeries(tsJson.series || []);
            setCp(cpJson);
            setUnder(underJson);
        } catch (e) {
            setErr(String(e));
        } finally {
            setLoading(false);
        }
    }

    useEffect(() => {
        fetchAll();
    }, []);

    const changePointWeeks = useMemo(() => {
        if (!cp?.change_points) return new Set();
        return new Set(cp.change_points.map((x) => x.week_start));
    }, [cp]);

    const peakWeek = cp?.peak?.week_start || null;

    const chartData = useMemo(() => {
        // merge understanding trend if present
        const trendMap = new Map();
        if (under?.series) {
            for (const row of under.series) {
                trendMap.set(row.week_start, row.trend);
            }
        }

        return (series || []).map((r) => {
            const isCP = changePointWeeks.has(r.week_start);
            const isPeak = peakWeek && r.week_start === peakWeek;

            return {
                week_start: r.week_start,
                cases: r.cases,
                trend: trendMap.has(r.week_start) ? trendMap.get(r.week_start) : null,
                cp_marker: isCP ? r.cases : null,
                peak_marker: isPeak ? r.cases : null,
            };
        });
    }, [series, under, changePointWeeks, peakWeek]);

    const referenceLines = useMemo(() => {
        if (!cp?.change_points) return [];
        return cp.change_points.map((x) => x.week_start);
    }, [cp]);

    return (
        <div style={{ padding: 16, fontFamily: "system-ui, -apple-system, sans-serif" }}>
            <h2 style={{ margin: 0 }}>EpiCase Explore</h2>
            <p style={{ marginTop: 6, color: "#aaa" }}>
                Layer 1 (Understanding) + Layer 3 (Change Points / Regimes)
            </p>

            <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
                <label>
                    Disease:&nbsp;
                    <select value={diseaseKey} onChange={(e) => setDiseaseKey(e.target.value)}>
                        <option value="covid">covid</option>
                    </select>
                </label>

                <label>
                    State:&nbsp;
                    <select value={stateKey} onChange={(e) => setStateKey(e.target.value)}>
                        <option value="MH">MH</option>
                        <option value="DL">DL</option>
                        <option value="KA">KA</option>
                        <option value="TN">TN</option>
                        <option value="UP">UP</option>
                        <option value="GJ">GJ</option>
                    </select>
                </label>

                <button onClick={fetchAll} disabled={loading}>
                    {loading ? "Loading..." : "Refresh"}
                </button>
            </div>

            {err ? (
                <div style={{ marginTop: 12, color: "tomato" }}>{err}</div>
            ) : null}

            <div style={{ marginTop: 16, display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 12 }}>
                <div style={{ padding: 12, border: "1px solid #333", borderRadius: 12 }}>
                    <div style={{ color: "#aaa", fontSize: 12 }}>Peak</div>
                    <div style={{ fontSize: 18, marginTop: 4 }}>
                        {cp?.peak ? `${fmt(cp.peak.cases)} cases` : "-"}
                    </div>
                    <div style={{ color: "#aaa", fontSize: 12, marginTop: 6 }}>
                        {cp?.peak ? `Week: ${cp.peak.week_start}` : ""}
                    </div>
                </div>

                <div style={{ padding: 12, border: "1px solid #333", borderRadius: 12 }}>
                    <div style={{ color: "#aaa", fontSize: 12 }}>Fingerprint</div>
                    <div style={{ fontSize: 14, marginTop: 6 }}>
                        {under?.fingerprint ? (
                            <>
                                <div>Volatility CV: {under.fingerprint.volatility_cv}</div>
                                <div>Anomalies: {under.fingerprint.anomaly_count}</div>
                                <div>Strongest Growth: {fmt(under.fingerprint.strongest_weekly_growth)}</div>
                            </>
                        ) : (
                            "-"
                        )}
                    </div>
                </div>

                <div style={{ padding: 12, border: "1px solid #333", borderRadius: 12 }}>
                    <div style={{ color: "#aaa", fontSize: 12 }}>Change Points</div>
                    <div style={{ fontSize: 18, marginTop: 4 }}>
                        {cp?.change_points ? cp.change_points.length : 0}
                    </div>
                    <div style={{ color: "#aaa", fontSize: 12, marginTop: 6 }}>
                        short_win {cp?.meta?.short_win}, long_win {cp?.meta?.long_win}, z {cp?.meta?.z_thresh}
                    </div>
                </div>
            </div>

            <div style={{ marginTop: 18, padding: 12, border: "1px solid #333", borderRadius: 12 }}>
                <div style={{ marginBottom: 10, color: "#aaa" }}>
                    Weekly cases (Line) | Rolling trend (Line) | Change points (vertical) | Peak (dot)
                </div>

                <div style={{ width: "100%", height: 380 }}>
                    <ResponsiveContainer>
                        <LineChart data={chartData}>
                            <CartesianGrid strokeDasharray="3 3" />
                            <XAxis dataKey="week_start" hide />
                            <YAxis tickFormatter={fmt} />
                            <Tooltip
                                formatter={(value, name) => {
                                    if (name === "cases") return [fmt(value), "cases"];
                                    if (name === "trend") return [fmt(value), "trend"];
                                    return [value, name];
                                }}
                                labelFormatter={(l) => `Week: ${l}`}
                            />

                            {referenceLines.map((w) => (
                                <ReferenceLine key={w} x={w} strokeDasharray="4 4" />
                            ))}

                            <Line type="monotone" dataKey="cases" dot={false} strokeWidth={2} />
                            <Line type="monotone" dataKey="trend" dot={false} strokeWidth={2} />

                            <Scatter dataKey="cp_marker" shape="circle" />
                            <Scatter dataKey="peak_marker" shape="circle" />
                        </LineChart>
                    </ResponsiveContainer>
                </div>

                <div style={{ marginTop: 12 }}>
                    <div style={{ color: "#aaa", marginBottom: 6 }}>Regimes</div>
                    <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 8 }}>
                        {(cp?.regimes || []).map((r, idx) => (
                            <div key={idx} style={{ padding: 10, border: "1px solid #333", borderRadius: 12 }}>
                                <div style={{ fontWeight: 600 }}>{r.label}</div>
                                <div style={{ color: "#aaa", fontSize: 12 }}>
                                    {r.start_week} → {r.end_week}
                                </div>
                                <div style={{ color: "#aaa", fontSize: 12 }}>mean signal: {r.mean_signal}</div>
                            </div>
                        ))}
                    </div>
                </div>
            </div>
        </div>
    );
}
