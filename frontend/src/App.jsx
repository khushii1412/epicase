import { useEffect, useMemo, useState } from "react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  ReferenceLine,
  Scatter,
} from "recharts";

const API_BASE = "http://127.0.0.1:8000";

function fmt(n) {
  if (n === null || n === undefined) return "";
  return new Intl.NumberFormat("en-IN").format(n);
}

export default function App() {
  const [states, setStates] = useState([]);
  const [state, setState] = useState("MH");

  const [series, setSeries] = useState([]);
  const [meta, setMeta] = useState(null);

  const [trend, setTrend] = useState([]);
  const [fingerprint, setFingerprint] = useState(null);
  const [anomalies, setAnomalies] = useState([]);

  const [stress, setStress] = useState(null);

  // Layer 3
  const [changePoints, setChangePoints] = useState(null);

  const [loading, setLoading] = useState(false);

  // Load available states
  useEffect(() => {
    async function loadStates() {
      const res = await fetch(`${API_BASE}/api/list?disease_key=covid`);
      const json = await res.json();
      const st = json.states || [];
      setStates(st);
      if (st.length && !st.includes(state)) setState(st[0]);
    }
    loadStates();
  }, []);

  // Load raw time series + understanding + stress test + change points
  useEffect(() => {
    if (!state) return;

    async function loadAll() {
      setLoading(true);

      const tsRes = await fetch(
        `${API_BASE}/api/timeseries?disease_key=covid&state=${state}`
      );
      const tsJson = await tsRes.json();
      setSeries(tsJson.series || []);
      setMeta(tsJson.meta || null);

      const uRes = await fetch(
        `${API_BASE}/api/understanding?disease_key=covid&state=${state}&roll_weeks=4`
      );
      const uJson = await uRes.json();

      // your backend returns series with trend inside
      // but you kept a separate trend state earlier
      // keep it consistent with your approach:
      const trendSeries = (uJson.series || []).map((x) => ({
        week_start: x.week_start,
        trend: x.trend,
      }));

      setTrend(trendSeries);
      setFingerprint(uJson.fingerprint || null);
      setAnomalies(uJson.anomalies || []);

      const sRes = await fetch(
        `${API_BASE}/api/stress_test?disease_key=covid&state=${state}&levels=10&seed=7`
      );
      const sJson = await sRes.json();
      setStress(sJson || null);

      // Layer 3 change points
      const cpRes = await fetch(
        `${API_BASE}/api/change_points?disease_key=covid&state=${state}`
      );
      const cpJson = await cpRes.json();
      setChangePoints(cpJson || null);

      setLoading(false);
    }

    loadAll();
  }, [state]);

  const changePointWeeks = useMemo(() => {
    const cps = changePoints?.change_points || [];
    return cps.map((c) => c.week_start);
  }, [changePoints]);

  const peakWeek = changePoints?.peak?.week_start || null;

  const chartData = useMemo(() => {
    const trendMap = new Map((trend || []).map((t) => [t.week_start, t]));
    return (series || []).map((p) => {
      const t = trendMap.get(p.week_start);
      const isPeak = peakWeek && p.week_start === peakWeek;

      return {
        week_start: p.week_start,
        cases: p.cases,
        trend: t ? t.trend : null,

        // for peak dot
        peak_marker: isPeak ? p.cases : null,
      };
    });
  }, [series, trend, peakWeek]);

  const anomalyTable = useMemo(() => {
    return (anomalies || []).map((a) => ({
      week_start: a.week_start,
      cases: a.cases,
      robust_z: a.robust_z,
    }));
  }, [anomalies]);

  const stressCurve = useMemo(() => {
    const curve = stress?.curve || [];
    return curve.map((c) => ({
      level: c.level,
      peak_ratio: c.delta_vs_base.peak_ratio_vs_base,
      anomaly_diff: c.delta_vs_base.anomaly_diff_vs_base,
      vol_diff: c.delta_vs_base.volatility_diff_vs_base,
      points_delta: c.delta_vs_base.points_vs_base,
      peak_week_changed: c.delta_vs_base.peak_week_changed ? 1 : 0,
    }));
  }, [stress]);

  return (
    <div style={{ padding: 24, fontFamily: "system-ui, -apple-system, sans-serif" }}>
      <h1 style={{ margin: 0 }}>EpiCase</h1>
      <p style={{ opacity: 0.75, marginTop: 6 }}>
        Layer 1: Surveillance reality. Layer 2: Data distortion stress testing. Layer 3: Signal emergence (change points).
      </p>

      <div style={{ marginTop: 12 }}>
        <label style={{ fontWeight: 600 }}>
          State
          <select
            value={state}
            onChange={(e) => setState(e.target.value)}
            style={{ marginLeft: 10, padding: 8, minWidth: 140 }}
          >
            {states.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>
        <span style={{ marginLeft: 12, opacity: 0.7 }}>
          {loading ? "Loading…" : ""}
        </span>
      </div>

      {fingerprint && (
        <div
          style={{
            marginTop: 14,
            padding: 12,
            border: "1px solid #333",
            borderRadius: 12,
            opacity: 0.95,
          }}
        >
          <div style={{ fontWeight: 700, marginBottom: 6 }}>Disease Fingerprint</div>
          <div style={{ display: "flex", gap: 14, flexWrap: "wrap", fontSize: 14 }}>
            <div>
              Peak: {fingerprint.peak_week} ({fmt(fingerprint.peak_cases)})
            </div>
            <div>Volatility (CV): {fingerprint.volatility_cv}</div>
            <div>
              Strongest growth: {fingerprint.strongest_growth_week} (+{fmt(fingerprint.strongest_weekly_growth)})
            </div>
            <div>Anomalies: {fingerprint.anomaly_count}</div>
          </div>
        </div>
      )}

      <div
        style={{
          marginTop: 16,
          border: "1px solid #333",
          borderRadius: 12,
          padding: 16,
        }}
      >
        <div style={{ fontWeight: 700, marginBottom: 6 }}>Weekly COVID cases</div>

        {meta && (
          <div style={{ opacity: 0.7, fontSize: 13, marginBottom: 10 }}>
            {meta.start} to {meta.end} | {meta.points} weeks
          </div>
        )}

        <div style={{ width: "100%", height: 440 }}>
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

              {/* Layer 3: change-point vertical markers */}
              {changePointWeeks.map((w) => (
                <ReferenceLine key={w} x={w} strokeDasharray="4 4" />
              ))}

              <Line type="monotone" dataKey="cases" dot={false} strokeWidth={2} />
              <Line type="monotone" dataKey="trend" dot={false} strokeWidth={2} />

              {/* Peak dot */}
              <Scatter dataKey="peak_marker" shape="circle" />
            </LineChart>
          </ResponsiveContainer>
        </div>

        <div style={{ marginTop: 10, opacity: 0.7, fontSize: 13 }}>
          Anomalies use robust z-score on residual (cases minus rolling trend) with threshold |z| ≥ 3.
          Change points mark regime shifts where short-term behavior diverges strongly from long-term baseline.
        </div>
      </div>

      {/* Layer 3 panel */}
      <div
        style={{
          marginTop: 16,
          border: "1px solid #333",
          borderRadius: 12,
          padding: 16,
        }}
      >
        <div style={{ fontWeight: 700, marginBottom: 10 }}>Layer 3: Change Points + Regimes</div>

        {!changePoints ? (
          <div style={{ opacity: 0.7 }}>No change point data loaded.</div>
        ) : (
          <>
            <div style={{ display: "flex", gap: 16, flexWrap: "wrap", fontSize: 14 }}>
              <div>
                Peak detected: <b>{changePoints?.peak?.week_start}</b> ({fmt(changePoints?.peak?.cases)} cases)
              </div>
              <div>
                CP count: <b>{(changePoints.change_points || []).length}</b>
              </div>
              <div style={{ opacity: 0.8 }}>
                short_win={changePoints?.meta?.short_win}, long_win={changePoints?.meta?.long_win}, z={changePoints?.meta?.z_thresh}
              </div>
            </div>

            <div style={{ marginTop: 12 }}>
              <div style={{ fontWeight: 600, marginBottom: 6 }}>Change points</div>
              <div style={{ maxHeight: 180, overflow: "auto" }}>
                {(changePoints.change_points || []).length === 0 ? (
                  <div style={{ opacity: 0.7 }}>No change points found.</div>
                ) : (
                  <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
                    <thead>
                      <tr style={{ textAlign: "left", opacity: 0.8 }}>
                        <th style={{ padding: "6px 8px" }}>week_start</th>
                        <th style={{ padding: "6px 8px" }}>index</th>
                        <th style={{ padding: "6px 8px" }}>signal_z</th>
                      </tr>
                    </thead>
                    <tbody>
                      {changePoints.change_points.map((c) => (
                        <tr key={c.week_start} style={{ borderTop: "1px solid #222" }}>
                          <td style={{ padding: "6px 8px" }}>{c.week_start}</td>
                          <td style={{ padding: "6px 8px" }}>{c.index}</td>
                          <td style={{ padding: "6px 8px" }}>{c.signal_z}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </div>

            <div style={{ marginTop: 12 }}>
              <div style={{ fontWeight: 600, marginBottom: 6 }}>Regimes</div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 8 }}>
                {(changePoints.regimes || []).map((r, idx) => (
                  <div key={idx} style={{ padding: 10, border: "1px solid #222", borderRadius: 12 }}>
                    <div style={{ fontWeight: 700 }}>{r.label}</div>
                    <div style={{ opacity: 0.75, fontSize: 12 }}>
                      {r.start_week} → {r.end_week}
                    </div>
                    <div style={{ opacity: 0.75, fontSize: 12 }}>mean_signal: {r.mean_signal}</div>
                  </div>
                ))}
              </div>
            </div>
          </>
        )}
      </div>

      <div
        style={{
          marginTop: 16,
          border: "1px solid #333",
          borderRadius: 12,
          padding: 16,
        }}
      >
        <div style={{ fontWeight: 700, marginBottom: 10 }}>Anomaly Weeks</div>
        <div style={{ maxHeight: 200, overflow: "auto", fontSize: 14 }}>
          {anomalyTable.length === 0 ? (
            <div style={{ opacity: 0.7 }}>No anomalies for this selection.</div>
          ) : (
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr style={{ textAlign: "left", opacity: 0.8 }}>
                  <th style={{ padding: "6px 8px" }}>week_start</th>
                  <th style={{ padding: "6px 8px" }}>cases</th>
                  <th style={{ padding: "6px 8px" }}>robust_z</th>
                </tr>
              </thead>
              <tbody>
                {anomalyTable.map((a) => (
                  <tr key={a.week_start} style={{ borderTop: "1px solid #222" }}>
                    <td style={{ padding: "6px 8px" }}>{a.week_start}</td>
                    <td style={{ padding: "6px 8px" }}>{fmt(a.cases)}</td>
                    <td style={{ padding: "6px 8px" }}>{a.robust_z.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      <div
        style={{
          marginTop: 16,
          border: "1px solid #333",
          borderRadius: 12,
          padding: 16,
        }}
      >
        <div style={{ fontWeight: 700, marginBottom: 6 }}>Layer 2: Stress Test Reliability</div>

        {stress?.reliability && (
          <div style={{ marginBottom: 10, fontSize: 14 }}>
            Reliability: <b>{stress.reliability.label}</b> (score {stress.reliability.score}/100)
            <div style={{ opacity: 0.75, marginTop: 6 }}>
              avg_peak_drift={stress.reliability.avg_peak_drift} | avg_vol_drift={stress.reliability.avg_vol_drift} | avg_anom_drift={stress.reliability.avg_anom_drift}
            </div>
          </div>
        )}

        <div style={{ width: "100%", height: 260 }}>
          <ResponsiveContainer>
            <LineChart data={stressCurve}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="level" />
              <YAxis />
              <Tooltip />
              <Line type="monotone" dataKey="peak_ratio" dot={false} strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        </div>
        <div style={{ marginTop: 6, opacity: 0.7, fontSize: 13 }}>
          Peak ratio vs distortion level (1.0 means stable, drifting away means fragile).
        </div>

        <div style={{ width: "100%", height: 260, marginTop: 14 }}>
          <ResponsiveContainer>
            <LineChart data={stressCurve}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="level" />
              <YAxis />
              <Tooltip />
              <Line type="monotone" dataKey="anomaly_diff" dot={false} strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        </div>
        <div style={{ marginTop: 6, opacity: 0.7, fontSize: 13 }}>
          Anomaly instability vs distortion level (higher absolute values mean less reliable detection).
        </div>

        <div style={{ marginTop: 10, opacity: 0.7, fontSize: 13 }}>
          Distortions applied: missing recent weeks (up to 20%), under-reporting (up to 30%), noise (up to 15%).
        </div>
      </div>
    </div>
  );
}
