"""
Streamlit dashboard talks to the API over HTTP.
This keeps the database credentials server-side and makes the frontend replaceable.
"""

import os
import math
import numpy as np
import pandas as pd
import requests
import streamlit as st
import matplotlib.pyplot as plt


API = os.getenv("API_URL", "http://localhost:8000")
st.set_page_config(page_title="Asteroid Close Approach and Collision Risk Tracker", layout="wide")

@st.cache_data(ttl=300)
def get(path, **params):
    try:
        r = requests.get(API + path, params=params, timeout=30)
    except requests.exceptions.RequestException as error:
        st.error("Cannot reach the API at %s.\n\nIs uvicorn running?\n\n%s"
                 % (API, error))
        st.stop()
    if r.status_code in (404, 503):
        return None
    if r.status_code != 200:
        st.error("%s returned %d\n\n%s" % (path, r.status_code, r.text[:400]))
        st.stop()
    return r.json()

LABELS = {
    # identity
    "des": "Designation", "pdes": "Designation", "spkid": "JPL ID",
    "full_name": "Name", "class": "Orbit class", "is_comet": "Comet",

    # physical
    "h": "Brightness (H)", "h_sigma": "Brightness uncertainty",
    "diameter": "Diameter (km)", "albedo": "Albedo",
    "has_diameter": "Diameter measured",

    # risk
    "ip": "Impact probability",
    "ps_cum": "Palermo scale (cumulative)",
    "ps_max": "Palermo scale (highest)",
    "ts_max": "Torino scale",
    "n_imp": "Possible impacts",
    "v_inf": "Approach speed (km/s)",
    "range_start": "First possible impact",
    "range_end": "Last possible impact",
    "range_span": "Impact window (years)",

    # observation
    "last_observed": "Last observed", "last_obs_ts": "Last observed",
    "days_since_last_obs": "Days since last seen",
    "n_obs_used": "Observations used",
    "n_del_obs_used": "Radar range measurements",
    "n_dop_obs_used": "Radar speed measurements",
    "has_radar": "Radar observed",
    "data_arc": "Observation span (days)",
    "rms": "Orbit fit error (arcsec)",
    "condition_code": "Orbit quality (0 best, 9 worst)",

    # orbit
    "moid": "Closest approach to Earth's orbit (AU)",
    "a": "Orbit size (AU)", "e": "Eccentricity",
    "q": "Closest to Sun (AU)", "i": "Tilt from Earth's orbit (deg)",
    "om": "Node longitude (deg)", "w": "Perihelion argument (deg)",
    "epoch": "Reference date", "orbit_id_num": "Solution",
    "valid_from": "In use from", "valid_to": "In use until",
    "is_current": "Current", "pha": "Potentially hazardous",
    "sigma_a": "Orbit size uncertainty", "sigma_e": "Eccentricity uncertainty",

    # approaches
    "approach_date": "Date", "dist": "Distance (AU)",
    "dist_lunar": "Distance (lunar distances)",
    "dist_min": "Closest possible (AU)", "dist_max": "Furthest possible (AU)",
    "v_rel": "Relative speed (km/s)", "t_sigma_f": "Timing uncertainty",

    # changes
    "fetched": "Snapshot", "prev_fetched": "Previous snapshot",
    "ip_before": "Impact probability before",
    "ip_after": "Impact probability after",
    "d_ip": "Change in probability",
    "ps_cum_before": "Palermo before", "ps_cum_after": "Palermo after",
    "d_ps_cum": "Change in Palermo",
    "n_imp_before": "Impacts before", "n_imp_after": "Impacts after",
    "d_n_imp": "Change in impacts",
    "left_sentry": "Left the risk list",

    # model
    "probability_removed": "Chance of being cleared",
    "removed": "Removed", "scored_on": "Scored on",
    "this_week": "This week", "last_week": "Last week", "change": "Change",
    "actually_removed": "Actually removed",
    "model_said": "Model said", "objects_scored": "Objects scored",
    "removed_since": "Removed since", "removal_rate_pct": "Removal rate (%)",

    # pipeline
    "collection": "Source", "fetches": "Fetches",
    "latest_fetch": "Most recent", "api_version": "API version",
    "avg_rows_returned": "Average rows", "objects": "Objects",
    "bucket": "Time since last seen", "size_bin": "Diameter",
    "all_objects": "Whole catalogue", "on_risk_list": "On the risk list",
    "period": "Period", "approaches": "Approaches",
    "closest_au": "Closest (AU)",
}

def show(rows, **kwargs):
    """Render records as a table with readable column names."""
    df = pd.DataFrame(rows)
    return st.dataframe(df.rename(columns=LABELS),
                        use_container_width=True, **kwargs)

def as_percent(p):
    if p is None:
        return "n/a"
    if p > 0.999:
        return ">99.9%"
    if p < 0.001:
        return "<0.1%"
    return "{:.1%}".format(p)

# Visualize orbit

def orbit_xy(a, e, i_deg, om_deg, w_deg, points=400):
    """
    Ecliptic x and y of one orbit, in astronomical units.

    The ellipse is built in the orbital plane from the semi-major axis
    and eccentricity, then rotated into ecliptic coordinates by the
    argument of perihelion, the inclination and the longitude of the
    ascending node, in that order. The z component is dropped, so this
    is the orbit seen from above the ecliptic.
    """
    i = math.radians(i_deg)
    om = math.radians(om_deg)
    w = math.radians(w_deg)

    nu = np.linspace(0, 2 * math.pi, points)
    r = a * (1 - e * e) / (1 + e * np.cos(nu))

    xp = r * np.cos(nu)
    yp = r * np.sin(nu)

    x1 = xp * math.cos(w) - yp * math.sin(w)
    y1 = xp * math.sin(w) + yp * math.cos(w)

    y2 = y1 * math.cos(i)

    x = x1 * math.cos(om) - y2 * math.sin(om)
    y = x1 * math.sin(om) + y2 * math.cos(om)
    return x, y


def draw_orbit(sol, name):
    """The object's orbit with Earth's for scale."""
    fig, ax = plt.subplots(figsize=(5.5, 5.5))

    ex, ey = orbit_xy(1.0, 0.0167, 0.0, 0.0, 0.0)
    ax.plot(ex, ey, color="tab:green", linewidth=1.2, label="Earth")

    ax.plot(0, 0, marker="o", color="orange", markersize=9)

    x, y = orbit_xy(sol["a"], sol["e"], sol["i"], sol["om"], sol["w"])
    ax.plot(x, y, color="tab:blue", linewidth=1.4, label=name)

    ax.set_aspect("equal")
    ax.set_xlabel("x (au)")
    ax.set_ylabel("y (au)")
    ax.legend(loc="upper right", fontsize=8)
    ax.grid(alpha=0.25)
    return fig


# ---------------------------------------------------------------------
#  Page
# ---------------------------------------------------------------------

def page_trajectory():
    st.header("One object through time")
    st.caption("How an orbit became better known, and what the risk "
               "assessment and the model said while it did.")

    if st.button("Pick a random object"):
        picked = get("/random-object")
        if picked is None:
            st.error("No object has more than one orbit solution yet.")
            return
        st.session_state["traj_spkid"] = picked["spkid"]

    spkid = st.session_state.get("traj_spkid")
    if spkid is None:
        st.info("Press the button to choose an object.")
        return

    d = get("/object/%s/history" % spkid)
    if d is None:
        st.error("No history for spkid %s." % spkid)
        return

    obj = d["object"]
    solutions = d["solutions"]
    removal = d["removal"]
    predictions = d["predictions"]

    st.subheader(obj["full_name"] or obj["pdes"])

    a, b, c, e = st.columns(4)
    a.metric("Class", obj["class"])
    b.metric("Orbit solutions", len(solutions))
    c.metric("Absolute magnitude",
             "n/a" if obj["h"] is None else round(obj["h"], 2))
    e.metric("Removed from list", "yes" if removal else "no")

    left, right = st.columns([1, 1.3])

    with left:
        current = [s for s in solutions if s["is_current"]]
        sol = current[0] if current else solutions[-1]
        st.pyplot(draw_orbit(sol, obj["pdes"]))
        st.caption("Orbit drawn from the current solution. Successive "
                   "solutions differ in the fourth decimal place or "
                   "beyond, so they are indistinguishable at this "
                   "scale. The panel on the right is where the "
                   "refinement is visible.")
    with right:
        st.markdown("**How the orbit became better known**")
        table = []
        for s in solutions:
            if str(s["valid_from"])[:4] == "1900":
                came_into_use = "before collection"
            else:
                came_into_use = str(s["valid_from"])[:10]
            table.append({
                "orbit_id_num": s["orbit_id_num"],
                "valid_from": came_into_use,
                "condition_code": s["condition_code"],
                "n_obs_used": s["n_obs_used"],
                "data_arc": s["data_arc"],
                "sigma_a": s["sigma_a"],
                "sigma_e": s["sigma_e"],
                "moid": s["moid"],
            })
        show(table, hide_index=True)
        st.caption("One row per orbit solution, oldest first. The "
                    "uncertainties shrink as observations accumulate - "
                    "that is what eventually clears an object from the "
                    "risk list. This is NOT and it is visible in the ellipse.") 
        st.line_chart(pd.DataFrame(table).set_index("orbit_id_num")["sigma_a"])  
        
    if removal is not None:
        at = d["solution_at_removal"]
        if at is not None:
            st.success(
                "Removed on %s, while orbit solution %s was current "
                "(condition code %s, moid %.4f au)."
                % (removal["removed"][:10], at["orbit_id_num"],
                   at["condition_code"], at["moid"]))
        else:
            st.warning(
                "Removed on %s, which is before the first collected "
                "snapshot, so no stored orbit solution was current at "
                "that moment."
                % removal["removed"][:10])

    if predictions:
        st.subheader("What the model said")
        p = pd.DataFrame(predictions)
        p["probability_removed"] = p["probability_removed"].map(as_percent)
        st.dataframe(p, use_container_width=True)
    else:
        st.info("This object has not been scored. Only objects "
                "currently on the risk list are scored.")
        
PAGES = ["Overview", "Risk list", "What changed?", "Observation gaps",
         "Close approaches", "Size distribution", "Object lookup",
         "Prediction", "Does the model work?", "Data quality", "One object through time"]

page = st.sidebar.radio("Page", PAGES)

health = get("/health")
st.sidebar.divider()
st.sidebar.caption("Latest snapshot: %s" % health["latest_snapshot"][:10])
st.sidebar.caption("Model: %s" % ("loaded" if health["model_loaded"] else "not available"))

# Overview 

if page == "Overview":
    st.title("Asteroid Close Approach and Collision Risk Tracker")
    st.caption("Data from NASA/JPL, with the day-by-day history of the Sentry risk list reconstructed from daily snapshots.")

    d = get("/stats/overview")

    a, b, c, e = st.columns(4)
    a.metric("Objects tracked", "{:,}".format(d["objects_tracked"]))
    b.metric("On the risk list", "{:,}".format(d["on_risk_list"]))
    c.metric("Objects removed from list", "{:,}".format(d["removed_from_list"]))
    e.metric("Changes recorded", "{:,}".format(d["risk_changes_logged"]))

    st.subheader("What the catalogue contains")
    classes = pd.DataFrame(d["by_class"]).rename(columns=LABELS).set_index("Orbit class")
    st.bar_chart(classes["Objects"])
    st.caption("APO, ATE and AMO are near-Earth asteroid classes. APO and ATE cross Earth's orbit; AMO approaches without crossing.")

# Risk list 

elif page == "Risk list":
    st.title("Current risk list")
    limit = st.slider("Objects to show", 10, 200, 25, step=5)

    d = get("/risk", limit=limit)
    st.info(d["note"])
    show(d["objects"])
    st.caption("Sorted by cumulative Palermo scale, not by raw impact probability. "
               "The probability leaders are metre-scale objects "
               "whose orbits are poorly determined - that is high uncertainty, not high danger.")

# What changed?

elif page == "What changed?":
    st.title("What changed on the risk list?")
    st.caption("JPL publishes only today's list. This history exists nowhere else: "
               "it is rebuilt by comparing each daily snapshot with the one before it.")

    chosen = st.date_input("Date", value=None)
    d = get("/changes", date=str(chosen) if chosen else None)

    if d["count"] == 0:
        st.warning("No changes recorded on %s." % d["date"])
    else:
        a, b, c = st.columns(3)
        a.metric("Changes", d["count"])
        b.metric("Left the list", d["left_sentry"])
        c.metric("Risk updated", d["updated"])
        show(d["changes"])

# Observation gaps 

elif page == "Observation gaps":
    st.title("How long since anyone looked?")

    d = get("/stats/observation-gaps")
    buckets = pd.DataFrame(d["buckets"]).set_index("bucket")
    st.bar_chart(buckets["objects"])
    st.caption("An object stays on the risk list until fresh observations rule an impact out. "
               "Most are not being observed, "
               "so the list states information about our ignorance, than danger.")

    st.subheader("Longest unobserved")
    show(d["longest_unobserved"])

# Close approaches 

elif page == "Close approaches":
    st.title("Close approaches")

    gran = st.radio("Group by", ["month", "year"], horizontal=True)
    d = get("/stats/approaches-timeline", granularity=gran)
    st.line_chart(pd.DataFrame(d["series"]).set_index("period")["approaches"])

    st.subheader("Coming up")
    col1, col2 = st.columns(2)
    days = col1.slider("Within days", 7, 365, 90)
    lunar = col2.slider("Closer than (lunar distances)", 1, 50, 20)

    u = get("/approaches", days=days, max_dist=lunar * 0.00257)
    st.caption("%d approaches within %d days and %.1f lunar distances."
               % (u["count"], u["window_days"], u["max_distance_lunar"]))
    show(u["approaches"])

# Size distribution 

elif page == "Size distribution":
    st.title("How big are they?")

    d = get("/stats/size-distribution")
    bins = pd.DataFrame(d["bins"]).set_index("size_bin")
    st.bar_chart(bins[["all_objects", "on_risk_list"]])
    st.caption("Diameter is estimated from brightness assuming an albedo of "
               "%s, because under 3%% of objects have a measured one. The "
               "smallest bins reflect our detection limit, not how many such "
               "objects exist." % d["albedo_assumed"])

# Object lookup 

elif page == "Object lookup":
    st.title("Look up an object")
    q = st.text_input("Catalogue number, designation or name", "Apophis")

    if q:
        d = get("/object/" + q)
        if d is None:
            st.warning("Nothing matches '%s'." % q)
        else:
            obj = d["object"]
            st.subheader(obj["full_name"] or obj["pdes"])
            st.caption("Status: %s" % d["status"].replace("_", " "))

            a, b, c = st.columns(3)
            a.metric("Class", obj["class"])
            b.metric("Absolute magnitude", obj["h"])
            c.metric("MOID (AU)",
                     d["current_orbit"]["moid"] if d["current_orbit"] else "-")

            if d["current_risk"]:
                st.subheader("Current risk assessment")
                show([{LABELS.get(k, k): v
                       for k, v in d["current_risk"].items()}])

            if d["upcoming_approaches"]:
                st.subheader("Upcoming approaches")
                show(d["upcoming_approaches"])

            if d["risk_history"]:
                st.subheader("Risk history")
                show(d["risk_history"])

# Prediction

elif page == "Prediction":
    st.title("Will this object be cleared?")
    st.caption("The model is trained on objects whose outcome is known - "
               "still listed versus already removed - and scores the ones still open.")

    q = st.text_input("Designation", "Apophis")
    if q:
        d = get("/predict/" + q)
        if d is None:
            h = get("/health")
            if h is not None and not h["model_loaded"]:
                st.error("The model is not loaded. Check the API logs.")
            else:
                st.warning("'%s' has never been on the Sentry risk list "
                           "in the collected snapshots." % q)
        else:
            st.metric("Probability of being cleared",
                      as_percent(d["probability_removed"]))
            st.caption("Already removed: %s" % d["already_removed"])

    st.divider()
    st.subheader("Most likely to be cleared next")
    s = get("/model/scores", limit=25)
    if s and s["most_likely_to_be_cleared"]:
        show(s["most_likely_to_be_cleared"])
    else:
        st.info("No scores logged yet - score.py has not run.")

# Validation 

elif page == "Does the model work?":
    st.title("Does the model work?")
    st.caption("Every row below is a prediction recorded BEFORE the outcome existed.")

    d = get("/model/validation")

    if not d or not d["summary"]:
        st.info("No predictions logged yet. score.py writes them weekly.")
    else:
        st.caption("Baseline scoring date: %s" % d["baseline_date"])
        cols = st.columns(len(d["summary"]))
        for col, row in zip(cols, d["summary"]):
            col.metric("Model said %s" % row["model_said"],
                       "{:.1f}%".format(row["removal_rate_pct"]),
                       "%d of %d removed since"
                       % (row["removed_since"], row["objects_scored"]))
        st.warning(d["note"])

        if d["confirmed"]:
            st.subheader("Confirmed outcomes")
            show(d["confirmed"])

    st.divider()
    st.subheader("How the model was evaluated?")
    info = get("/model/info")
    if info is None:
        st.info("The model is not loaded.")
    else:
        a, b, c = st.columns(3)
        a.metric("PR-AUC", info["pr_auc_test"])
        b.metric("Accuracy", info["accuracy_test"])
        c.metric("Majority baseline", info["pr_auc_majority_baseline"])

        groups = info.get("pr_auc_by_feature_group")
        if groups:
            st.bar_chart(pd.Series(groups))
            st.caption("The orbit alone outperforms observational effort, "
                       "which answers the obvious objection that the model "
                       "is simply restating the removal rule.")

# Data quality 

elif page == "Data quality":
    st.title("Is the pipeline healthy?")

    d = get("/stats/data-quality")
    st.subheader("Sources")
    show(d["sources"])

    st.subheader("Missing values")
    a, b = st.columns(2)
    a.json(d["object_nulls_pct"])
    b.json(d["orbit_nulls_pct"])
    st.info(d["note"])

elif page == "One object through time":     
    page_trajectory()
