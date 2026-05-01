"""
Streamlit Dashboard for Decentralized Website Monitoring System
Provides real-time visualization of node status, trust scores, and system metrics
"""

import streamlit as st
import requests
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import time
import json
from datetime import datetime, timedelta
import sys
import os
import concurrent.futures

sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))

# Import ML wrapper for integration into monitoring pipeline
try:
    from enhanced_ml_wrapper import predict_url_safety, is_minor_ml_available, get_service_status
    MINOR_ML_INTEGRATED = True
except ImportError:
    from ml_wrapper import predict_url_safety
    MINOR_ML_INTEGRATED = False
    is_minor_ml_available = lambda: False
    get_service_status = lambda: {'minor_ml_available': False}

st.set_page_config(
    page_title="Web Monitoring Dashboard",
    page_icon=":globe:",
    layout="wide",
    initial_sidebar_state="expanded"
)

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8005")


# ── API helpers ───────────────────────────────────────────────────────────────────

def _get(url, timeout=5):
    try:
        r = requests.get(url, timeout=timeout)
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None

def _post(url, payload, timeout=10):
    try:
        r = requests.post(url, json=payload, timeout=timeout)
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None


class DashboardAPI:
    @staticmethod
    def get_health(base=None):
        return _get(f"{base or API_BASE_URL}/health")

    @staticmethod
    def get_trust_info(base=None):
        return _get(f"{base or API_BASE_URL}/trust")

    @staticmethod
    def get_features(base=None):
        return _get(f"{base or API_BASE_URL}/features")

    @staticmethod
    def get_peers(base=None):
        return _get(f"{base or API_BASE_URL}/peers")

    @staticmethod
    def get_statistics(base=None):
        return _get(f"{base or API_BASE_URL}/statistics")

    @staticmethod
    def get_reports_latest(base=None, limit=20):
        return _get(f"{base or API_BASE_URL}/reports/latest?limit={limit}")

    @staticmethod
    def get_monitoring_results(base=None):
        return _get(f"{base or API_BASE_URL}/monitoring/results")

    @staticmethod
    def get_registered_peers(base=None):
        return _get(f"{base or API_BASE_URL}/peers/registered")

    @staticmethod
    def get_verdict(base=None):
        return _get(f"{base or API_BASE_URL}/verdict")

    @staticmethod
    def get_consensus_reputations(base=None):
        return _get(f"{base or API_BASE_URL}/consensus/reputations")

    @staticmethod
    def get_node_reputations(base=None):
        return _get(f"{base or API_BASE_URL}/node/reputations")

    @staticmethod
    def get_shard_performance(base=None, shard_id=None):
        url = f"{base or API_BASE_URL}/shard/performance"
        if shard_id:
            url += f"?shard_id={shard_id}"
        return _get(url)

    @staticmethod
    def trigger_monitoring(urls, base=None):
        return _post(f"{base or API_BASE_URL}/monitor", {"urls": urls}, timeout=30)

    @staticmethod
    def add_peer(node_id, host, port, base=None):
        return _post(f"{base or API_BASE_URL}/peers",
                     {"node_id": node_id, "host": host, "port": port})


# ── Utilities ─────────────────────────────────────────────────────────────────────

def fmt_ts(ts):
    try:
        return datetime.fromisoformat(ts.replace('Z', '+00:00')).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return ts or "—"

def trust_color(score):
    if score >= 0.8:   return "green"
    if score >= 0.6:   return "lightgreen"
    if score >= 0.4:   return "orange"
    if score >= 0.2:   return "red"
    return "darkred"

def create_trust_gauge(score, title="Trust Score"):
    fig = go.Figure(go.Indicator(
        mode="gauge+number+delta",
        value=score,
        domain={'x': [0, 1], 'y': [0, 1]},
        title={'text': title},
        delta={'reference': 0.5},
        gauge={
            'axis': {'range': [0, 1]},
            'bar': {'color': trust_color(score)},
            'steps': [
                {'range': [0.0, 0.4], 'color': "#ffcccc"},
                {'range': [0.4, 0.7], 'color': "#fff3cc"},
                {'range': [0.7, 1.0], 'color': "#ccffcc"},
            ],
            'threshold': {'line': {'color': "red", 'width': 4}, 'thickness': 0.75, 'value': 0.8}
        }
    ))
    fig.update_layout(height=300, margin=dict(t=40, b=10))
    return fig

def create_node_standing_gauge(score, title="Node Standing"):
    """Create gauge for node reputation standing"""
    fig = go.Figure(go.Indicator(
        mode="gauge+number+delta",
        value=score,
        domain={'x': [0, 1], 'y': [0, 1]},
        title={'text': title},
        delta={'reference': 0.5},
        gauge={
            'axis': {'range': [0, 1]},
            'bar': {'color': trust_color(score)},
            'steps': [
                {'range': [0.0, 0.2], 'color': "#ff4444"},  # Red for slash zone
                {'range': [0.2, 0.5], 'color': "#ff9900"},  # Orange for quarantine zone  
                {'range': [0.5, 0.8], 'color': "#fff3cc"},  # Yellow for suspicious
                {'range': [0.8, 1.0], 'color': "#00cc66"},  # Green for healthy
            ],
            'threshold': {
                'line': {'color': "red", 'width': 4}, 
                'thickness': 0.75, 
                'value': 0.5
            }
        }
    ))
    fig.update_layout(height=300, margin=dict(t=40, b=10))
    return fig


def fetch_node_snapshot(base_url):
    """Fetch all relevant data from one node in parallel requests."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        fh  = ex.submit(_get, f"{base_url}/health")
        ft  = ex.submit(_get, f"{base_url}/trust")
        fr  = ex.submit(_get, f"{base_url}/reports/latest?limit=20")
        fv  = ex.submit(_get, f"{base_url}/verdict")
        fc  = ex.submit(_get, f"{base_url}/consensus/reputations")
        fmr = ex.submit(_get, f"{base_url}/monitoring/results")
        frp = ex.submit(_get, f"{base_url}/peers/registered")
    return {
        "health":    fh.result(),
        "trust":     ft.result(),
        "reports":   fr.result(),
        "verdict":   fv.result(),
        "consensus": fc.result(),
        "mon_results": fmr.result(),
        "reg_peers": frp.result(),
        "base_url":  base_url,
    }


# ── Website Status helpers ────────────────────────────────────────────────────────

def reports_to_website_rows(reports_data):
    """
    Convert /reports/latest payload into per-URL summary rows.
    Returns a list of dicts with keys: url, status, status_code,
    response_ms, ssl_valid, last_seen, node_id, epoch_id.
    """
    if not reports_data:
        return []
    reports = reports_data.get("reports", [])
    if not reports:
        return []

    # Group by URL, keep the most recent entry per URL
    latest = {}
    for r in reports:
        url = r.get("url", "unknown")
        epoch = r.get("epoch_id", 0)
        if url not in latest or epoch > latest[url].get("epoch_id", 0):
            latest[url] = r

    rows = []
    for url, r in latest.items():
        status_code = r.get("status_code", 0)
        is_reachable = r.get("is_reachable", status_code in range(200, 400))
        rows.append({
            "URL": url,
            "Status": "🟢 UP" if is_reachable else "🔴 DOWN",
            "Status Code": status_code if status_code else "—",
            "Response (ms)": round(r.get("response_ms", r.get("response_time_ms", 0)), 1),
            "SSL Valid": "✅" if r.get("ssl_valid") else "❌",
            "Last_Checked": fmt_ts(r.get("timestamp", "")),
            "Reported By": r.get("node_id", r.get("node_address", "—")),
            "Epoch": r.get("epoch_id", "—"),
        })
    return rows


def mon_results_to_rows(mon_data):
    """
    Convert /monitoring/results payload (dict or list) into rows.
    """
    if not mon_data:
        return []
    results = mon_data.get("results", mon_data)
    if isinstance(results, dict):
        results = list(results.values())
    if not isinstance(results, list):
        return []
    rows = []
    for r in results:
        if not isinstance(r, dict):
            continue
        rows.append({
            "URL": r.get("url", "—"),
            "Status": "🟢 UP" if r.get("status") == "success" or r.get("is_reachable") else "🔴 DOWN",
            "Status Code": r.get("status_code", "—"),
            "Response (ms)": round(r.get("response_time_ms") or r.get("response_ms") or 0, 1),
            "SSL Valid": "✅" if r.get("ssl_valid") else "❌",
            "Content Hash": (r.get("content_hash", "") or "")[:12] + "…" if r.get("content_hash") else "—",
            "Timestamp": fmt_ts(r.get("timestamp", "")),
        })
    return rows


# ── Main ──────────────────────────────────────────────────────────────────────────

def main():
    st.title("Decentralized Website Monitoring Dashboard")
    st.markdown("---")

    # ── Sidebar ────────────────────────────────────────────────────────────────
    st.sidebar.header("Configuration")
    global API_BASE_URL
    API_BASE_URL = st.sidebar.text_input("API Base URL", value=API_BASE_URL)

    auto_refresh = st.sidebar.checkbox("Auto Refresh", value=False)
    refresh_interval = st.sidebar.selectbox("Refresh Interval", [10, 30, 60], index=2)

    # Extra node URLs for multi-node view
    st.sidebar.markdown("**Extra Node URLs** (one per line)")
    extra_nodes_raw = st.sidebar.text_area(
        "Additional nodes",
        value="http://localhost:8006\nhttp://localhost:8007\nhttp://localhost:8008",
        height=120,
        label_visibility="collapsed"
    )
    extra_node_urls = [u.strip() for u in extra_nodes_raw.splitlines() if u.strip()]

    st.sidebar.header("Configuration")
    
    # User URL input section
    st.sidebar.subheader("🌐 Website Monitoring")
    urls_input = st.sidebar.text_area(
        "Enter URLs (one per line)",
        placeholder="https://example.com\nhttps://site2.com",
        height=120,
        key="user_urls_input"
    )
    
    # Main monitoring button
    if st.sidebar.button("🚀 MONITOR SITE", type="primary", key="monitor_site_button"):
        urls = [u.strip() for u in urls_input.splitlines() if u.strip()]
        if urls:
            # Store URLs in session state for processing
            st.session_state.monitoring_urls = urls
            st.session_state.monitoring_triggered = True
            with st.sidebar.spinner("Starting monitoring pipeline…"):
                # This will trigger the full pipeline in the main content area
                pass
        else:
            st.sidebar.warning("⚠️ Please enter at least one URL to monitor")

    with st.sidebar.expander("Add Peer"):
        peer_node_id = st.text_input("Peer Node ID")
        peer_host    = st.text_input("Peer Host", value="localhost")
        peer_port    = st.number_input("Peer Port", value=8006, min_value=1, max_value=65535)
        if st.button("Add Peer"):
            if peer_node_id:
                r = DashboardAPI.add_peer(peer_node_id, peer_host, peer_port)
                if r:
                    st.sidebar.success("Peer added!")
                else:
                    st.sidebar.error("Failed to add peer")

    # ── Fetch primary node data ────────────────────────────────────────────────
    with st.spinner("Loading…"):
        snap = fetch_node_snapshot(API_BASE_URL)

    health_data  = snap["health"]
    trust_data   = snap["trust"]
    reports_data = snap["reports"]
    verdict_data = snap["verdict"]
    consensus    = snap["consensus"]
    mon_results  = snap["mon_results"]
    reg_peers    = snap["reg_peers"]

    if not health_data or health_data is None:
        st.error("Cannot reach node at " + API_BASE_URL)
        st.error("Please make sure the node is running and blockchain is available")
        st.info("Start blockchain: cd blockchain && npx hardhat node")
        st.info("Start node: cd node_service && python main.py --port 8005 --node-id node_a")
        st.stop()

    # Header row
    c1, c2, c3 = st.columns([1, 2, 1])
    c1.metric("Node ID", health_data.get("node_id", "—"))
    status = health_data.get("status", "unknown")
    c2.markdown(f"**Status:** :{'green' if status == 'healthy' else 'red'}[{status.upper()}]")
    c3.metric("Last Update", fmt_ts(health_data.get("timestamp", "")))
    st.markdown("---")

    # Display previous results if available
    if 'monitoring_results' in st.session_state:
        st.header("📊 Previous Monitoring Results")
        display_monitoring_results(st.session_state.monitoring_results)

    st.markdown("---")

    # ── Tabs ───────────────────────────────────────────────────────────────────
    tab_overview, tab_websites, tab_multi, tab_trust, tab_ml, tab_peers, tab_stats = st.tabs([
        "Overview", "Website Status", "Multi-Node", "Node Standing", "ML Features", "Peers", "Statistics"
    ])

    # ── TAB 1 — Overview ───────────────────────────────────────────────────────
    with tab_overview:
        st.header("System Overview")
        comps = health_data.get("components", {})

        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.metric("Monitoring",    "Active"      if comps.get("monitoring") == "active"   else "Inactive")
        c2.metric("Trust Engine",  "Active"      if comps.get("trust_engine") == "active" else "Inactive")
        pc = comps.get("peer_client", {})
        c3.metric("Connected Peers", pc.get("connected_peers", 0) if isinstance(pc, dict) else 0)
        c4.metric("ML Classifier", "Active"      if comps.get("ml_classifier") == "active" else "Inactive")
        bc = comps.get("blockchain", {})
        c5.metric("Blockchain", "Connected" if isinstance(bc, dict) and bc.get("status") == "healthy" else "Disconnected")
        
        # MINOR_ML Service Status
        if MINOR_ML_INTEGRATED:
            minor_ml_status = is_minor_ml_available()
            service_status = get_service_status()
            c6.metric("MINOR_ML", "🟢 Active" if minor_ml_status else "🔴 Inactive")
            if minor_ml_status:
                st.success("✅ MINOR_ML Hybrid Trust Service is active and integrated")
            else:
                st.warning("⚠️ MINOR_ML Hybrid Trust Service is not available - using fallback")
        else:
            c6.metric("MINOR_ML", "🟡 Not Integrated")
            st.info("ℹ️ MINOR_ML integration not available - using legacy ML system")

        if trust_data:
            st.subheader("Current Node Standing")
            c1, c2, c3 = st.columns(3)
            ts = trust_data.get("trust_score", 0)
            c1.plotly_chart(create_node_standing_gauge(ts, "Node Standing"), use_container_width=True)

            comp_scores = trust_data.get("components", {})
            if comp_scores:
                df = pd.DataFrame({"Component": list(comp_scores.keys()), "Score": list(comp_scores.values())})
                fig = px.bar(df, x="Component", y="Score", title="Trust Components",
                             color="Score", color_continuous_scale="RdYlGn")
                fig.update_layout(yaxis=dict(range=[0, 1]))
                c2.plotly_chart(fig, use_container_width=True)

            with c3:
                st.subheader("Trust Details")
                st.write(f"**Trust Score:** {ts:.4f}")
                st.write(f"**Report Count:** {trust_data.get('report_count', 0)}")
                st.write(f"**Peer Feedback:** {trust_data.get('peer_feedback_count', 0)}")
                st.write(f"**Last Update:** {fmt_ts(trust_data.get('last_update', ''))}")

        # Verdict / consensus block
        if verdict_data:
            st.subheader("Latest Consensus Verdicts")
            verdicts = verdict_data.get("verdicts", {})
            reps     = verdict_data.get("node_reputations", {})
            if verdicts:
                rows = []
                for epoch_id, v in sorted(verdicts.items(), reverse=True)[:5]:
                    rows.append({
                        "Epoch": epoch_id,
                        "Status": v.get("status", "—"),
                        "Majority": v.get("majority_verdict", "—"),
                        "Honest": ", ".join(v.get("honest", [])) or "—",
                        "Slashed": ", ".join(v.get("slashed", [])) or "none",
                        "Timestamp": fmt_ts(v.get("timestamp", "")),
                    })
                st.dataframe(pd.DataFrame(rows), use_container_width=True)
            if reps:
                st.markdown("**Node Reputations:**")
                rep_cols = st.columns(len(reps))
                for i, (nid, score) in enumerate(reps.items()):
                    rep_cols[i].metric(nid, f"{score:.4f}")

    # ── TAB 2 — Website Status ─────────────────────────────────────────────────
    with tab_websites:
        st.header("Website Status")
        st.caption("Live status of all monitored URLs reported by this node.")

        # Try /monitoring/results first (own node's raw checks), fall back to /reports/latest
        rows = mon_results_to_rows(mon_results)
        source = "monitoring/results"
        if not rows:
            rows = reports_to_website_rows(reports_data)
            source = "reports/latest"

        if rows:
            df = pd.DataFrame(rows)
            
            # Normalize timestamp column name (mon_results uses 'Timestamp', reports uses 'Last_Checked')
            if 'Timestamp' in df.columns and 'Last_Checked' not in df.columns:
                df = df.rename(columns={'Timestamp': 'Last_Checked'})

            # Deduplicate by URL, keeping latest entry for each URL
            df = df.sort_values('Last_Checked').drop_duplicates(subset=['URL'], keep='last')

            # Summary metrics
            total  = len(df)
            up     = (df["Status"].str.startswith("🟢")).sum()
            down   = total - up
            avg_rt = df["Response (ms)"].mean() if "Response (ms)" in df.columns else 0

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Total URLs",      total)
            c2.metric("🟢 Up",           up,   delta=None)
            c3.metric("🔴 Down",         down, delta=None)
            c4.metric("Avg Response",    f"{avg_rt:.0f} ms")

            st.markdown("---")

            # Per-URL cards
            for _, row in df.iterrows():
                with st.container():
                    cols = st.columns([3, 1, 1, 1, 1, 2])
                    cols[0].markdown(f"**{row['URL']}**")
                    cols[1].markdown(row["Status"])
                    cols[2].markdown(f"`{row.get('Status Code','—')}`")
                    cols[3].markdown(f"⏱ {row.get('Response (ms)', '—')} ms")
                    cols[4].markdown(f"SSL {row.get('SSL Valid','—')}")
                    cols[5].caption(row.get("Timestamp", row.get("Last_Checked", "—")))
                    st.divider()

            # Response time bar chart
            if "Response (ms)" in df.columns and df["Response (ms)"].sum() > 0:
                fig = px.bar(
                    df, x="URL", y="Response (ms)",
                    title="Response Times",
                    color="Response (ms)",
                    color_continuous_scale="RdYlGn_r",
                    text="Response (ms)"
                )
                fig.update_traces(texttemplate="%{text:.0f} ms", textposition="outside")
                fig.update_layout(showlegend=False, height=350)
                st.plotly_chart(fig, width='stretch', key="response_times_chart")

            st.caption(f"Source: `/{source}` — refreshed at {datetime.now().strftime('%H:%M:%S')}")
        else:
            st.info("No monitoring results yet. Wait for the next 60-second cycle, or use Manual Monitoring in the sidebar.")

    # ── TAB 3 — Multi-Node ────────────────────────────────────────────────────
    with tab_multi:
        st.header("Multi-Node View")

        all_urls = [API_BASE_URL] + [u for u in extra_node_urls if u != API_BASE_URL]

        if len(all_urls) < 2:
            st.info("Add extra node URLs in the sidebar to see the multi-node comparison.")
        else:
            st.caption(f"Polling {len(all_urls)} nodes: {', '.join(all_urls)}")

        # Fetch all nodes in parallel
        with st.spinner(f"Polling {len(all_urls)} node(s)…"):
            with concurrent.futures.ThreadPoolExecutor(max_workers=len(all_urls)) as ex:
                snaps = list(ex.map(fetch_node_snapshot, all_urls))

        # ── Node health summary table ──────────────────────────────────────────
        st.subheader("Node Health Comparison")
        health_rows = []
        for s in snaps:
            h = s.get("health") or {}
            comps = h.get("components", {})
            pc = comps.get("peer_client", {})
            bc = comps.get("blockchain", {})
            t  = s.get("trust") or {}
            health_rows.append({
                "Node ID":       h.get("node_id", s["base_url"]),
                "URL":           s["base_url"],
                "Status":        "🟢 " + h.get("status", "—").upper() if h else "🔴 UNREACHABLE",
                "Monitoring":    "✅" if comps.get("monitoring") == "active" else "❌",
                "ML Classifier": "✅" if comps.get("ml_classifier") == "active" else "❌",
                "Blockchain":    "✅" if isinstance(bc, dict) and bc.get("status") == "healthy" else "❌",
                "Peers":         pc.get("connected_peers", 0) if isinstance(pc, dict) else 0,
                "Trust Score":   f"{t.get('trust_score', 0):.4f}" if t else "—",
                "Last Update":   fmt_ts(h.get("timestamp", "")),
            })
        if health_rows:
            st.dataframe(pd.DataFrame(health_rows), use_container_width=True)

        # ── Per-node website status ────────────────────────────────────────────
        st.subheader("Website Status per Node")
        all_site_rows = []
        for s in snaps:
            h    = s.get("health") or {}
            nid  = h.get("node_id", s["base_url"])
            rows = mon_results_to_rows(s.get("mon_results"))
            if not rows:
                rows = reports_to_website_rows(s.get("reports"))
            for r in rows:
                r["Node"] = nid
                all_site_rows.append(r)

        if all_site_rows:
            df_sites = pd.DataFrame(all_site_rows)
            st.dataframe(df_sites, use_container_width=True)

            # Response time comparison across nodes
            if "Response (ms)" in df_sites.columns:
                url_col  = "URL"  if "URL"  in df_sites.columns else df_sites.columns[0]
                node_col = "Node" if "Node" in df_sites.columns else df_sites.columns[-1]
                fig = px.bar(
                    df_sites, x=url_col, y="Response (ms)", color=node_col,
                    barmode="group",
                    title="Response Time Comparison Across Nodes",
                    color_discrete_sequence=px.colors.qualitative.Set2
                )
                fig.update_layout(height=380)
                st.plotly_chart(fig, width='stretch', key="website_status_chart")
        else:
            st.info("No website results available from any node yet.")

        # ── Reputation comparison ──────────────────────────────────────────────
        st.subheader("Consensus Reputations (all nodes)")
        rep_rows = []
        for s in snaps:
            c = s.get("consensus") or {}
            reps = c.get("reputations", {})
            acts = c.get("mitigation_actions", {})
            src_node = (s.get("health") or {}).get("node_id", s["base_url"])
            for nid, score in reps.items():
                rep_rows.append({
                    "Reported By": src_node,
                    "Node":        nid,
                    "Reputation":  round(score, 4),
                    "Action":      acts.get(nid, "—"),
                })
        if rep_rows:
            df_rep = pd.DataFrame(rep_rows)
            st.dataframe(df_rep, use_container_width=True)
            fig = px.bar(
                df_rep, x="Node", y="Reputation", color="Reported By",
                barmode="group", title="Reputation Scores by Node",
                color_discrete_sequence=px.colors.qualitative.Pastel,
                range_y=[0, 1]
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No reputation data yet — consensus runs after the first epoch with 2+ peer reports.")

        # ── Shared reports across nodes ────────────────────────────────────────
        st.subheader("Recent Reports (across all nodes)")
        all_report_rows = []
        for s in snaps:
            r_data = s.get("reports") or {}
            nid    = (s.get("health") or {}).get("node_id", s["base_url"])
            for rep in r_data.get("reports", []):
                all_report_rows.append({
                    "Node":        nid,
                    "URL":         rep.get("url", "—"),
                    "Epoch":       rep.get("epoch_id", "—"),
                    "Response ms": round(rep.get("response_ms", rep.get("response_time_ms", 0)), 1),
                    "SSL":         "✅" if rep.get("ssl_valid") else "❌",
                    "Reachable":   "🟢" if rep.get("is_reachable") else "🔴",
                })
        if all_report_rows:
            df_reps = pd.DataFrame(all_report_rows).sort_values("Epoch", ascending=False)
            st.dataframe(df_reps.head(30), use_container_width=True)

    # ── TAB 4 — Node Standing ─────────────────────────────────────────────────
    with tab_trust:
        st.header("Node Standing")
        st.caption("Real-time node reputation and performance metrics.")
        
        # Fetch node reputations
        node_reputations = DashboardAPI.get_node_reputations()
        
        if node_reputations:
            # Main node standing gauge
            if isinstance(node_reputations, dict) and 'reputation_score' in node_reputations:
                main_reputation = node_reputations['reputation_score']
                st.plotly_chart(create_node_standing_gauge(main_reputation, "Current Node Standing"), use_container_width=True)
                
                # Node status details
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric("Reputation Score", f"{main_reputation:.4f}")
                with col2:
                    status = "HEALTHY" if main_reputation > 0.8 else "SUSPICIOUS" if main_reputation > 0.5 else "FAULTY" if main_reputation > 0.2 else "MALICIOUS"
                    st.metric("Status", status)
                with col3:
                    st.metric("Risk Level", "Low" if main_reputation > 0.5 else "High" if main_reputation > 0.2 else "Critical")
                
                st.markdown("---")
                
                # Shard Performance Table
                st.subheader("Shard Performance Table")
                shard_data = DashboardAPI.get_shard_performance()
                
                if shard_data and isinstance(shard_data, dict):
                    # Display shard summary
                    c1, c2, c3, c4 = st.columns(4)
                    c1.metric("Total Nodes", shard_data.get('total_nodes', 0))
                    c2.metric("Average Reputation", f"{shard_data.get('avg_reputation', 0):.4f}")
                    c3.metric("Healthy Nodes", shard_data.get('healthy_nodes', 0))
                    c4.metric("Nodes at Risk", shard_data.get('nodes_at_risk', 0))
                    
                    st.markdown("---")
                    
                    # Create detailed node table
                    if 'all_nodes_reputation' in shard_data:
                        node_data = shard_data['all_nodes_reputation']
                        if node_data:
                            df = pd.DataFrame(node_data)
                            
                            # Add status color coding
                            def get_status_color(reputation):
                                if reputation > 0.8: return "🟢"
                                elif reputation > 0.5: return "🟡"
                                elif reputation > 0.2: return "🟠"
                                else: return "🔴"
                            
                            df['Status'] = df['reputation'].apply(get_status_color)
                            df['Reputation'] = df['reputation'].round(4)
                            
                            # Reorder columns
                            display_cols = ['node_id', 'reputation', 'status', 'last_updated']
                            if all(col in df.columns for col in display_cols):
                                st.dataframe(
                                    df[display_cols].rename(columns={
                                        'node_id': 'Node ID',
                                        'reputation': 'Reputation', 
                                        'status': 'Status',
                                        'last_updated': 'Last Update'
                                    }),
                                    use_container_width=True,
                                    height=400
                                )
                            else:
                                st.warning("Node reputation data format incomplete")
                        else:
                            st.info("No detailed node data available")
                    else:
                        st.warning("Shard performance data incomplete")
                else:
                    st.error("Failed to fetch shard performance data")
                
                # Refresh button
                if st.button("🔄 Refresh Node Standing", key="refresh_node_standing"):
                    st.rerun()
            else:
                st.warning("Node reputation data not available")
        else:
            st.error("Failed to fetch node reputations")

    # ── TAB 5 — ML Features ───────────────────────────────────────────────────
    with tab_ml:
        st.header("ML Features and Predictions")
        if snap.get("health"):
            features_data = DashboardAPI.get_features()
        else:
            features_data = None

        if features_data:
            feats  = features_data.get("features", {})
            pred   = features_data.get("prediction")
            c1, c2 = st.columns(2)
            with c1:
                df = pd.DataFrame({"Feature": list(feats.keys()), "Value": list(feats.values())})
                fig = px.bar(df, x="Feature", y="Value", title="ML Feature Values",
                             color="Value", color_continuous_scale="Viridis")
                st.plotly_chart(fig, width='stretch', key="ml_features_chart")
            with c2:
                for k, v in feats.items():
                    st.metric(k.replace("_", " ").title(), f"{v:.4f}")
            if pred:
                st.subheader("ML Prediction")
                c1, c2, c3 = st.columns(3)
                lbl  = pred.get("prediction_label", "Unknown")
                conf = pred.get("confidence", 0)
                c1.metric("Prediction",  lbl)
                c1.metric("Confidence",  f"{conf:.4f}")
                hp = pred.get("honest_probability", 0)
                mp = pred.get("malicious_probability", 0)
                c2.metric("Honest Prob",    f"{hp:.4f}")
                c2.metric("Malicious Prob", f"{mp:.4f}")
                c3.plotly_chart(create_trust_gauge(hp if lbl == "Honest" else 1 - mp, "ML Trust"),
                                use_container_width=True)
        else:
            st.warning("No ML features data available")


# ── Helper Functions for Monitoring Pipeline ─────────────────────────────────────

def perform_monitoring(url):
    """Perform basic monitoring of a URL"""
    try:
        import time
        start_time = time.time()
        
        # Simple HTTP request to check status
        response = requests.get(url, timeout=10, allow_redirects=True)
        response_time = (time.time() - start_time) * 1000  # Convert to ms
        
        return {
            'status': 'up' if response.status_code == 200 else 'down',
            'status_code': response.status_code,
            'response_time': response_time,
            'ssl_valid': url.startswith('https://'),
            'content_length': len(response.content) if response.content else 0
        }
    except Exception as e:
        return {
            'status': 'error',
            'error': str(e),
            'response_time': 0,
            'ssl_valid': False,
            'content_length': 0
        }

def calculate_trust_score(ml_result, monitoring_result):
    """Calculate trust score based on ML prediction and monitoring results.
    
    If the MINOR_ML hybrid pipeline is active, the trust_score is already
    computed via the full ensemble (RF + ISO + LSTM) + EWMA smoothing,
    so we use it directly.  Otherwise, fall back to a weighted heuristic.
    """
    try:
        # If the result comes from the MINOR_ML hybrid pipeline, trust_score
        # is already the EWMA-smoothed ensemble output — use it directly.
        if ml_result.get('source') in ('MINOR_ML_Hybrid',):
            return float(ml_result.get('trust_score', 0.5))

        # Legacy / fallback path
        ml_confidence = ml_result.get('confidence', 0)
        ml_prediction = ml_result.get('prediction_label', 'Unknown')
        
        if ml_prediction in ('Safe', 'Honest', 'HEALTHY'):
            ml_score = ml_confidence
        elif ml_prediction in ('Malicious', 'MALICIOUS'):
            ml_score = 1 - ml_confidence
        else:
            ml_score = 0.5
        
        if monitoring_result.get('status') == 'up':
            response_time = monitoring_result.get('response_time', 0)
            monitoring_score = max(0, 1 - (response_time / 5000))
        else:
            monitoring_score = 0.1
        
        trust_score = 0.6 * ml_score + 0.4 * monitoring_score
        return min(1.0, max(0.0, trust_score))
        
    except Exception:
        return 0.5

def display_monitoring_results(results):
    """Display monitoring results including MINOR_ML hybrid trust scores."""
    if not results:
        st.warning("No results to display")
        return

    # ── Summary statistics ─────────────────────────────────────────────────
    total_urls = len(results)
    up_count = sum(1 for r in results if r['monitoring'].get('status') == 'up')
    healthy_count = sum(1 for r in results
                        if r['ml'].get('prediction_label') in ('HEALTHY', 'Safe', 'Honest')
                        or r['ml'].get('status') == 'HEALTHY')
    avg_trust = sum(r['trust_score'] for r in results) / total_urls if total_urls > 0 else 0.0

    # Source indicator
    source = results[0]['ml'].get('source', 'Unknown') if results else 'Unknown'
    is_hybrid = source == 'MINOR_ML_Hybrid'

    if is_hybrid:
        st.success("✅ Results from **MINOR_ML Hybrid Trust Pipeline** "
                   "(Random Forest + Isolation Forest + LSTM + EWMA)")
    else:
        st.info(f"ℹ️ Results from: {source}")

    st.subheader("📊 Summary")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total URLs", total_urls)
    c2.metric("🟢 Sites Up", up_count)
    c3.metric("🛡️ Healthy", healthy_count)
    c4.metric("⭐ Avg Trust", f"{avg_trust:.3f}")

    # ── Detailed per-URL cards ─────────────────────────────────────────────
    st.subheader("🔍 Detailed Results")

    for idx, result in enumerate(results):
        with st.expander(f"🌐 {result['url']}", expanded=(idx == 0)):
            col1, col2, col3 = st.columns(3)

            # ── Column 1: Monitoring ───────────────────────────────────────
            with col1:
                st.markdown("**📡 Monitoring Status**")
                monitoring = result['monitoring']
                status = monitoring.get('status', 'unknown')
                if status == 'up':
                    st.success(f"✅ UP ({monitoring.get('status_code', 'N/A')})")
                elif status == 'down':
                    st.error(f"❌ DOWN ({monitoring.get('status_code', 'N/A')})")
                else:
                    st.warning("⚠️ ERROR")

                if monitoring.get('response_time'):
                    st.metric("Response Time", f"{monitoring['response_time']:.0f} ms")

                if monitoring.get('ssl_valid'):
                    st.success("🔒 SSL Valid")
                else:
                    st.warning("🔓 SSL Invalid/HTTP")

            # ── Column 2: ML Analysis ──────────────────────────────────────
            with col2:
                st.markdown("**🤖 ML Hybrid Analysis**")
                ml = result['ml']
                trust_status = ml.get('status', ml.get('prediction_label', 'Unknown'))

                status_icons = {
                    'HEALTHY': ('✅', 'success'),
                    'SUSPICIOUS': ('⚠️', 'warning'),
                    'FAULTY': ('🔶', 'warning'),
                    'MALICIOUS': ('🚨', 'error'),
                }
                icon, method = status_icons.get(trust_status, ('❓', 'info'))
                getattr(st, method)(f"{icon} {trust_status}")

                trust_score = ml.get('trust_score', ml.get('confidence', 0))
                st.metric("Trust Score", f"{trust_score:.4f}")

                # Per-model scores (MINOR_ML hybrid detail)
                model_scores = ml.get('model_scores', {})
                if model_scores:
                    st.markdown("**Per-Model Risk Scores:**")
                    for model_name, score_val in model_scores.items():
                        display_name = model_name.replace('_', ' ').title()
                        bar_pct = min(100, int(score_val * 100))
                        color = '🟢' if score_val < 0.3 else '🟡' if score_val < 0.6 else '🔴'
                        st.markdown(f"{color} **{display_name}**: {score_val:.4f}")

                # EWMA vs raw
                ewma_score = ml.get('ewma_score')
                agg_score = ml.get('aggregated_score')
                if ewma_score is not None and agg_score is not None:
                    st.caption(f"Raw ensemble: {agg_score:.4f} → EWMA smoothed: {ewma_score:.4f}")

            # ── Column 3: Trust Gauge ──────────────────────────────────────
            with col3:
                st.markdown("**⭐ Trust Score**")
                trust_val = result['trust_score']

                fig = create_trust_gauge(trust_val, "Overall Trust")
                st.plotly_chart(fig, use_container_width=True)

                # Policy-based classification
                if trust_val > 0.8:
                    st.success("🌟 HEALTHY")
                elif trust_val > 0.5:
                    st.warning("⚠️ SUSPICIOUS")
                elif trust_val > 0.2:
                    st.error("🔶 FAULTY")
                else:
                    st.error("🚨 MALICIOUS")

            # ── Feature detail row ─────────────────────────────────────────
            features = ml.get('features', {})
            if features:
                st.markdown("**📋 Monitoring Features**")
                # Show at most 5 columns
                display_features = {k: v for k, v in features.items()
                                    if isinstance(v, (int, float))}
                n_cols = min(len(display_features), 5)
                if n_cols > 0:
                    feat_cols = st.columns(n_cols)
                    for i, (fname, fval) in enumerate(list(display_features.items())[:n_cols]):
                        with feat_cols[i]:
                            dname = fname.replace('_', ' ').title()
                            if 'response' in fname.lower() or 'ms' in fname.lower():
                                st.metric(dname, f"{fval:.0f} ms")
                            elif fname.endswith('_rate'):
                                st.metric(dname, f"{fval:.2%}")
                            else:
                                st.metric(dname, f"{fval:.4f}")


if __name__ == "__main__":
    main()