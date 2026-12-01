#!/usr/bin/env python3
"""Build grafana/dashboards/homelab/homelab-overview.json.

Every Prometheus query groups by the `host` and `role` labels that render.sh adds from
NODE_HOSTS in .env, so no IP appears in the dashboard. Edit this file, run it, and Grafana
picks the JSON up within a minute (file provisioning).

    python3 grafana/build-overview.py

Colours: series hues follow a fixed categorical order per entity (never cycled); red, amber
and green are kept for state (thresholds) only.
"""
import json
import pathlib

OUT = pathlib.Path(__file__).parent / "dashboards/homelab/homelab-overview.json"

PROM = {"type": "prometheus", "uid": "prometheus"}
GRAPHITE = {"type": "graphite", "uid": "graphite"}

# Categorical slots, dark-surface steps (slot 6 green and slot 8 red are skipped: too close
# to the good/critical state colours).
SLOT = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#9085e9"]
ACCENT = SLOT[0]
GOOD, WARN, BAD = "#0ca30c", "#fab219", "#d03b3b"

# Entity -> colour. Same host keeps its colour on every panel it appears in.
PROXMOX = ["homeserver", "homeservertoo", "proxmox3"]
VMS = ["ghostgpu", "nextcloud", "utility", "ghostmedia", "ghostbots", "wazuh"]
# TrueNAS disks by serial fragment (Graphite names them by serial).
DISKS = [("S251NXAG", "Boot SSD"), ("ZL2C2AZM", "Exos 12 TB A"), ("ZL2CCDQT", "Exos 12 TB B")]
VLANS = [("vlan0.10", "Servers"), ("vlan0.20", "Personal"), ("vlan0.30", "Tenants"),
         ("vlan0.40", "IoT"), ("vlan0.50", "PC"), ("vlan0.60", "Security")]

ROOT_FS = 'mountpoint="/",fstype!~"tmpfs|overlay|squashfs"'

_id = 0


def nid():
    global _id
    _id += 1
    return _id


def steps(*pairs):
    """Threshold steps: steps(GOOD, (WARN, 70), (BAD, 85))."""
    base, *rest = pairs
    return {"mode": "absolute",
            "steps": [{"color": base, "value": None}] + [{"color": c, "value": v} for c, v in rest]}


PCT = steps(ACCENT, (WARN, 70), (BAD, 85))
MEM = steps(ACCENT, (WARN, 85), (BAD, 95))


def target(expr, legend="", ref="A", **kw):
    t = {"datasource": PROM, "expr": expr, "legendFormat": legend, "refId": ref, "range": True}
    t.update(kw)
    return t


def gtarget(expr, ref="A"):
    return {"datasource": GRAPHITE, "target": expr, "refId": ref}


def colour_overrides(names, regex=False):
    out = []
    for i, n in enumerate(names):
        colour = SLOT[i % len(SLOT)]
        matcher = ({"id": "byRegexp", "options": f"{n}( .*)?"} if regex
                   else {"id": "byName", "options": n})
        out.append({"matcher": matcher,
                    "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": colour}}]})
    return out


def row(title, y, collapsed=False):
    return {"type": "row", "id": nid(), "title": title, "collapsed": collapsed,
            "gridPos": {"h": 1, "w": 24, "x": 0, "y": y}, "panels": []}


def stat(title, targets, x, y, w=3, h=4, unit="none", decimals=None, ds=PROM,
         colour_mode="none", thresholds=None, spark=True, mappings=None, text_mode="value",
         description=None, fixed=ACCENT, reduce="lastNotNull", min_=None, max_=None):
    defaults = {"unit": unit, "color": {"mode": "thresholds" if thresholds else "fixed",
                                        "fixedColor": fixed},
                "thresholds": thresholds or steps(fixed)}
    if decimals is not None:
        defaults["decimals"] = decimals
    if mappings:
        defaults["mappings"] = mappings
    if min_ is not None:
        defaults["min"] = min_
    if max_ is not None:
        defaults["max"] = max_
    p = {"type": "stat", "id": nid(), "title": title, "datasource": ds,
         "gridPos": {"h": h, "w": w, "x": x, "y": y},
         "fieldConfig": {"defaults": defaults, "overrides": []},
         "options": {"colorMode": colour_mode, "graphMode": "area" if spark else "none",
                     "justifyMode": "auto", "textMode": text_mode, "wideLayout": True,
                     "showPercentChange": False, "orientation": "auto",
                     "reduceOptions": {"calcs": [reduce], "fields": "", "values": False},
                     "text": {"titleSize": 12, "valueSize": 28}},
         "targets": targets}
    if description:
        p["description"] = description
    return p


def timeseries(title, targets, x, y, w=12, h=8, unit="none", ds=PROM, overrides=None,
               min_=None, max_=None, stack=False, fill=14, description=None, legend_calcs=None,
               thresholds_line=None):
    defaults = {
        "unit": unit, "color": {"mode": "palette-classic"},
        "custom": {"drawStyle": "line", "lineInterpolation": "smooth", "lineWidth": 2,
                   "fillOpacity": fill, "gradientMode": "opacity", "showPoints": "never",
                   "pointSize": 4, "spanNulls": 300000, "axisBorderShow": False,
                   "axisPlacement": "auto", "axisLabel": "", "barAlignment": 0,
                   "stacking": {"mode": "normal" if stack else "none", "group": "A"},
                   "thresholdsStyle": {"mode": "dashed" if thresholds_line else "off"},
                   "insertNulls": False,
                   "hideFrom": {"legend": False, "tooltip": False, "viz": False}},
        "thresholds": steps("transparent", (BAD, thresholds_line)) if thresholds_line else steps(GOOD)}
    if min_ is not None:
        defaults["min"] = min_
    if max_ is not None:
        defaults["max"] = max_
    p = {"type": "timeseries", "id": nid(), "title": title, "datasource": ds,
         "gridPos": {"h": h, "w": w, "x": x, "y": y},
         "fieldConfig": {"defaults": defaults, "overrides": overrides or []},
         "options": {"legend": {"displayMode": "list", "placement": "bottom", "showLegend": True,
                                "calcs": legend_calcs or []},
                     "tooltip": {"mode": "multi", "sort": "desc"}},
         "targets": targets}
    if description:
        p["description"] = description
    return p


def mirror(regex):
    """Draw matching series below zero (outbound / writes), one axis."""
    return {"matcher": {"id": "byRegexp", "options": regex},
            "properties": [{"id": "custom.transform", "value": "negative-Y"}]}


def bargauge(title, targets, x, y, w=12, h=9, unit="none"):
    return {"type": "bargauge", "id": nid(), "title": title, "datasource": PROM,
            "gridPos": {"h": h, "w": w, "x": x, "y": y},
            "fieldConfig": {"defaults": {"unit": unit, "min": 0,
                                         "color": {"mode": "fixed", "fixedColor": ACCENT},
                                         "thresholds": steps(ACCENT)}, "overrides": []},
            "options": {"displayMode": "basic", "orientation": "horizontal",
                        "valueMode": "text", "namePlacement": "left", "showUnfilled": True,
                        "sizing": "manual", "minVizHeight": 14, "maxVizHeight": 18,
                        "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}},
            "targets": targets}


panels = []
y = 0

# ── Headline strip ────────────────────────────────────────────────────────────────────────
down = 'count(up{job=~"node-exporter|cadvisor|opnsense"} == 0) or vector(0)'
panels += [
    stat("Targets down", [target(down, instant=True, range=False)], 0, y, spark=False,
         colour_mode="value", thresholds=steps(GOOD, (BAD, 1)),
         mappings=[{"type": "value", "options": {"0": {"text": "All up", "color": GOOD}}}],
         description="Exporters Prometheus cannot scrape right now (node-exporter, cAdvisor, OPNsense)."),
    stat("Fleet CPU", [target('100 - avg(rate(node_cpu_seconds_total{mode="idle",job="node-exporter"}[5m])) * 100')],
         3, y, unit="percent", decimals=1),
    stat("Fleet memory", [target('100 * (1 - sum(node_memory_MemAvailable_bytes) / sum(node_memory_MemTotal_bytes))')],
         6, y, unit="percent", decimals=1),
    stat("Fullest disk", [target(f'topk(1, 100 * (1 - node_filesystem_avail_bytes{{{ROOT_FS}}} / node_filesystem_size_bytes{{{ROOT_FS}}}))',
                                 "{{host}}", instant=True, range=False)],
         9, y, unit="percent", decimals=0, spark=False, colour_mode="value", thresholds=PCT,
         text_mode="value_and_name", description="Root filesystem with the least space left."),
    stat("WAN in", [target('rate(node_network_receive_bytes_total{host="opnsense",device="re1"}[5m]) * 8')],
         12, y, unit="bps", decimals=1),
    stat("WAN out", [target('rate(node_network_transmit_bytes_total{host="opnsense",device="re1"}[5m]) * 8')],
         15, y, unit="bps", decimals=1, fixed=SLOT[1]),
    stat("NAS pool used", [gtarget("asPercent(scale.truenas.truenas_pool.usage.used, scale.truenas.truenas_pool.usage.total)")],
         18, y, unit="percent", decimals=1, ds=GRAPHITE, colour_mode="value",
         thresholds=steps(GOOD, (WARN, 70), (BAD, 80)), spark=False,
         description="TrueNAS ghostdata, from its Graphite export (10-minute points)."),
    stat("Containers", [target('count(time() - container_last_seen{name!=""} < 120)')],
         21, y, decimals=0, description="Containers cAdvisor saw in the last two minutes."),
]
y += 4

# ── Fleet table ───────────────────────────────────────────────────────────────────────────
mem_used = ('100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes) or '
            '100 * (1 - (node_memory_free_bytes + node_memory_inactive_bytes + node_memory_cache_bytes)'
            ' / node_memory_size_bytes)')
fleet_q = [
    ("A", 'max by (host, role) (up{job=~"node-exporter|opnsense"})'),
    ("B", 'clamp_min(100 - avg by (host) (rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100, 0)'),
    ("C", f'max by (host) ({mem_used})'),
    ("D", f'max by (host) (100 * (1 - node_filesystem_avail_bytes{{{ROOT_FS}}} / node_filesystem_size_bytes{{{ROOT_FS}}}))'),
    ("E", 'max by (host) (node_load5) / count by (host) (node_cpu_seconds_total{mode="idle"})'),
    ("F", 'count by (host) (node_cpu_seconds_total{mode="idle"})'),
    ("G", 'max by (host) (node_memory_MemTotal_bytes or node_memory_size_bytes)'),
    ("H", 'max by (host) (node_hwmon_temp_celsius{chip=~"platform_coretemp_0|pci0000:00_0000:00:18_3",sensor="temp1"})'),
    ("I", 'max by (host) (time() - node_boot_time_seconds)'),
]
cols = {"Value #A": "Status", "Value #B": "CPU", "Value #C": "Memory", "Value #D": "Disk /",
        "Value #E": "Load / core", "Value #F": "Cores", "Value #G": "RAM", "Value #H": "Temp",
        "Value #I": "Uptime", "host": "Machine", "role": "Kind"}


def col(name, *props):
    return {"matcher": {"id": "byName", "options": name}, "properties": list(props)}


def gauge_col(name, th=None):
    th = th or PCT
    return col(name, {"id": "unit", "value": "percent"}, {"id": "decimals", "value": 0},
               {"id": "min", "value": 0}, {"id": "max", "value": 100},
               {"id": "thresholds", "value": th}, {"id": "color", "value": {"mode": "thresholds"}},
               {"id": "custom.cellOptions", "value": {"type": "gauge", "mode": "basic",
                                                       "valueDisplayMode": "text"}},
               {"id": "custom.width", "value": 160})


panels.append({
    "type": "table", "id": nid(), "title": "Fleet", "datasource": PROM,
    "description": "One row per machine. Load / core above 1.0 means work is queueing.",
    "gridPos": {"h": 12, "w": 24, "x": 0, "y": y},
    "targets": [target(q, ref=r, format="table", instant=True, range=False) for r, q in fleet_q],
    "transformations": [
        {"id": "joinByField", "options": {"byField": "host", "mode": "outer"}},
        {"id": "filterFieldsByName", "options": {"include": {"pattern": "^(host|role|Value #[A-I])$"}}},
        {"id": "sortBy", "options": {"sort": [{"field": "role"}]}},
        {"id": "organize", "options": {
            "renameByName": cols,
            "indexByName": {k: i for i, k in enumerate(
                ["host", "role", "Value #A", "Value #B", "Value #C", "Value #D", "Value #E",
                 "Value #H", "Value #F", "Value #G", "Value #I"])}}},
    ],
    "fieldConfig": {
        "defaults": {"custom": {"align": "auto", "cellOptions": {"type": "auto"},
                                "inspect": False, "filterable": False},
                     "color": {"mode": "fixed", "fixedColor": "text"}, "thresholds": steps(GOOD)},
        "overrides": [
            col("Machine", {"id": "custom.width", "value": 140},
                {"id": "custom.cellOptions", "value": {"type": "auto"}}),
            col("Kind", {"id": "custom.width", "value": 90},
                {"id": "mappings", "value": [{"type": "value", "options": {
                    "proxmox": {"text": "Proxmox", "index": 0},
                    "vm": {"text": "VM", "index": 1},
                    "router": {"text": "Router", "index": 2}}}]}),
            col("Status", {"id": "custom.width", "value": 90},
                {"id": "mappings", "value": [{"type": "value", "options": {
                    "1": {"text": "● Up", "color": GOOD, "index": 0},
                    "0": {"text": "● Down", "color": BAD, "index": 1}}}]},
                {"id": "custom.cellOptions", "value": {"type": "color-text"}}),
            gauge_col("CPU"), gauge_col("Memory", MEM), gauge_col("Disk /"),
            col("Load / core", {"id": "decimals", "value": 2}, {"id": "custom.width", "value": 100},
                {"id": "thresholds", "value": steps("text", (WARN, 0.8), (BAD, 1.2))},
                {"id": "color", "value": {"mode": "thresholds"}},
                {"id": "custom.cellOptions", "value": {"type": "color-text"}}),
            col("Temp", {"id": "unit", "value": "celsius"}, {"id": "custom.width", "value": 80}, {"id": "decimals", "value": 0},
                {"id": "thresholds", "value": steps("text", (WARN, 75), (BAD, 88))},
                {"id": "color", "value": {"mode": "thresholds"}},
                {"id": "custom.cellOptions", "value": {"type": "color-text"}},
                {"id": "noValue", "value": "–"}),
            col("Cores", {"id": "decimals", "value": 0}, {"id": "custom.width", "value": 70}),
            col("RAM", {"id": "unit", "value": "bytes"}, {"id": "decimals", "value": 0},
                {"id": "custom.width", "value": 80}),
            col("Uptime", {"id": "unit", "value": "dtdurations"}, {"id": "decimals", "value": 0}),
        ]},
    "options": {"showHeader": True, "cellHeight": "sm", "footer": {"show": False}},
})
y += 12

# ── Proxmox nodes ─────────────────────────────────────────────────────────────────────────
panels.append(row("Proxmox nodes", y)); y += 1
px = PROXMOX
panels += [
    timeseries("CPU", [target('100 - avg by (host) (rate(node_cpu_seconds_total{mode="idle",role="proxmox"}[5m])) * 100', "{{host}}")],
               0, y, w=8, h=7, unit="percent", min_=0, overrides=colour_overrides(px)),
    timeseries("Memory", [target('100 * (1 - node_memory_MemAvailable_bytes{role="proxmox"} / node_memory_MemTotal_bytes{role="proxmox"})', "{{host}}")],
               8, y, w=8, h=7, unit="percent", min_=0, max_=100, overrides=colour_overrides(px)),
    timeseries("CPU temperature", [target('max by (host) (node_hwmon_temp_celsius{role="proxmox",chip=~"platform_coretemp_0|pci0000:00_0000:00:18_3",sensor="temp1"})', "{{host}}")],
               16, y, w=8, h=7, unit="celsius", fill=0, overrides=colour_overrides(px)),
]
y += 7

# ── Virtual machines ──────────────────────────────────────────────────────────────────────
panels.append(row("Virtual machines", y)); y += 1
NIC = 'device!~"lo|veth.*|br-.*|docker.*|virbr.*"'
DISK = 'device!~"dm-.*|sr.*|loop.*|nbd.*"'
panels += [
    timeseries("CPU", [target('clamp_min(100 - avg by (host) (rate(node_cpu_seconds_total{mode="idle",role="vm"}[5m])) * 100, 0)', "{{host}}")],
               0, y, unit="percent", min_=0, overrides=colour_overrides(VMS)),
    timeseries("Memory", [target('100 * (1 - node_memory_MemAvailable_bytes{role="vm"} / node_memory_MemTotal_bytes{role="vm"})', "{{host}}")],
               12, y, unit="percent", min_=0, max_=100, overrides=colour_overrides(VMS)),
]
y += 8
panels += [
    timeseries("Network (in above, out below)", [
        target(f'sum by (host) (rate(node_network_receive_bytes_total{{role="vm",{NIC}}}[5m])) * 8', "{{host}} in"),
        target(f'sum by (host) (rate(node_network_transmit_bytes_total{{role="vm",{NIC}}}[5m])) * 8', "{{host}} out", ref="B")],
        0, y, unit="bps", fill=8, overrides=colour_overrides(VMS, regex=True) + [mirror(".* out")]),
    timeseries("Disk (reads above, writes below)", [
        target(f'sum by (host) (rate(node_disk_read_bytes_total{{role="vm",{DISK}}}[5m]))', "{{host}} read"),
        target(f'sum by (host) (rate(node_disk_written_bytes_total{{role="vm",{DISK}}}[5m]))', "{{host}} write", ref="B")],
        12, y, unit="Bps", fill=8, overrides=colour_overrides(VMS, regex=True) + [mirror(".* write")]),
]
y += 8

# ── Network ───────────────────────────────────────────────────────────────────────────────
panels.append(row("Network · OPNsense", y)); y += 1
vlan_names = [n for _, n in VLANS]
vlan_regex = "|".join(d for d, _ in VLANS)
panels += [
    timeseries("WAN (in above, out below)", [
        target('rate(node_network_receive_bytes_total{host="opnsense",device="re1"}[5m]) * 8', "in"),
        target('rate(node_network_transmit_bytes_total{host="opnsense",device="re1"}[5m]) * 8', "out", ref="B")],
        0, y, w=10, unit="bps", overrides=colour_overrides(["in", "out"]) + [mirror("^out$")]),
    timeseries("Traffic into each VLAN", [target(
        f'rate(node_network_transmit_bytes_total{{host="opnsense",device=~"{vlan_regex}"}}[5m]) * 8',
        "{{device}}")],
        10, y, w=14, unit="bps", fill=6,
        description="What the router sends into each VLAN (downloads to its devices).",
        overrides=[{"matcher": {"id": "byName", "options": d},
                    "properties": [{"id": "displayName", "value": n},
                                   {"id": "color", "value": {"mode": "fixed", "fixedColor": SLOT[i]}}]}
                   for i, (d, n) in enumerate(VLANS)]),
]
y += 8

# ── Storage ───────────────────────────────────────────────────────────────────────────────
panels.append(row("Storage · TrueNAS", y)); y += 1
tn = "scale.truenas."
panels += [
    stat("Pool used", [gtarget(f"asPercent({tn}truenas_pool.usage.used, {tn}truenas_pool.usage.total)")],
         0, y, w=4, unit="percent", decimals=1, ds=GRAPHITE, colour_mode="value",
         thresholds=steps(GOOD, (WARN, 70), (BAD, 80))),
    stat("Pool free", [gtarget(f"{tn}truenas_pool.usage.available")], 4, y, w=4, unit="bytes",
         decimals=1, ds=GRAPHITE),
    stat("CPU", [gtarget(f"{tn}truenas_cpu_usage.cpu.cpu")], 8, y, w=4, unit="percent",
         decimals=1, ds=GRAPHITE),
    stat("Memory", [gtarget(f"asPercent(diffSeries({tn}truenas_meminfo.total.total, {tn}truenas_meminfo.available.available), {tn}truenas_meminfo.total.total)")],
         12, y, w=4, unit="percent", decimals=1, ds=GRAPHITE),
    stat("ZFS ARC", [gtarget(f"{tn}truenas_arcstats.size.size")], 16, y, w=4, unit="bytes",
         decimals=1, ds=GRAPHITE),
    stat("Uptime", [gtarget(f"{tn}system.uptime.uptime")], 20, y, w=4, unit="dtdurations",
         ds=GRAPHITE, spark=False),
]
y += 4
panels += [
    timeseries("Disk temperatures", [gtarget(f"aliasByNode({tn}truenas_disk_temp.*.temp, 3)")],
               0, y, unit="celsius", ds=GRAPHITE, fill=0, overrides=[
                   {"matcher": {"id": "byRegexp", "options": f".*{serial}.*"},
                    "properties": [{"id": "displayName", "value": label},
                                   {"id": "color", "value": {"mode": "fixed", "fixedColor": SLOT[i]}}]}
                   for i, (serial, label) in enumerate(DISKS)]),
    timeseries("Pool used (alert at 80 %)", [gtarget(f"alias(asPercent({tn}truenas_pool.usage.used, {tn}truenas_pool.usage.total), 'used')")],
               12, y, unit="percent", ds=GRAPHITE, min_=0, max_=100, thresholds_line=80,
               overrides=colour_overrides(["used"])),
]
y += 8

# ── Containers ────────────────────────────────────────────────────────────────────────────
panels.append(row("Containers", y)); y += 1
panels += [
    bargauge("Top 10 by CPU", [target('topk(10, sum by (name, host) (rate(container_cpu_usage_seconds_total{name!=""}[5m])) * 100)',
                                      "{{name}} · {{host}}", instant=True, range=False)],
             0, y, unit="percent"),
    bargauge("Top 10 by memory", [target('topk(10, sum by (name, host) (container_memory_working_set_bytes{name!=""}))',
                                         "{{name}} · {{host}}", instant=True, range=False)],
             12, y, unit="bytes"),
]

dashboard = {
    "uid": "homelab-overview", "title": "Homelab Overview", "tags": ["homelab"],
    "editable": False, "graphTooltip": 1, "refresh": "1m", "liveNow": False,
    "time": {"from": "now-6h", "to": "now"}, "timepicker": {}, "timezone": "browser",
    "schemaVersion": 41, "version": 3, "fiscalYearStartMonth": 0, "weekStart": "",
    "annotations": {"list": []}, "templating": {"list": []}, "links": [],
    "panels": panels,
}
OUT.write_text(json.dumps(dashboard, indent=2) + "\n")
print(f"wrote {OUT} ({len(panels)} panels)")
