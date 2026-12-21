# Desktop tiles for the Frappe/ERPNext desktop icons: shadcn zinc tile + Lucide glyph (lucide-static, pinned),
# written to bpt/public/icons/desktop_icons/{solid,subtle}/<label>.svg. brand.bundle.js makes Desk use them.
# Run: python3 tools/desktop_icons.py, then bench build --app bpt and bench --site bpt.localhost clear-cache.
import os, re, urllib.request
OUT = os.path.join(os.path.dirname(__file__), "..", "bpt", "public", "icons", "desktop_icons")
LUCIDE = "https://unpkg.com/lucide-static@0.460.0/icons/{}.svg"
BLUE = {"System", "Users", "Manufacturing", "Stock", "Laporan", "Laporan SPBE", "Alokasi", "SPBE", "Data Kendaraan", "Dokumen SPA LO", "CCTV Gate", "Developer"}  # Jesse 2026-10-18/20: PERTA blue like the BPT tile; the rest stay zinc
MAP = {"Accounts Setup": "calculator", "Assets": "boxes", "Banking": "landmark", "Budget": "piggy-bank",
  "Buying": "shopping-cart", "CRM": "handshake", "Financial Reports": "chart-column", "Home": "house",
  "Invoicing": "receipt", "Manufacturing": "factory", "Payments": "credit-card", "Projects": "folder-kanban",
  "Quality": "badge-check", "Selling": "tag", "Share Management": "chart-pie", "Stock": "package",
  "Subcontracting": "workflow", "Subscription": "repeat", "Support": "life-buoy", "Taxes": "percent",
  "Automation": "zap", "Build": "hammer", "Data": "database", "Email": "mail", "Integrations": "plug",
  "Printing": "printer", "System": "monitor-cog", "Users": "users", "Website": "globe",
  "AutoERP Settings": "settings", "My Workspaces": "layout-grid", "Laporan": "chart-column", "Alokasi": "split",
  "SPBE": "fuel", "Data Kendaraan": "truck", "Developer": "code", "Laporan SPBE": "chart-line",
  "Dokumen SPA LO": "file-text", "CCTV Gate": "cctv"}  # the last eight: bpt's own (desktop_icon/*.json)
TILE = "M38.5714 0H15.4286C6.90761 0 0 6.90761 0 15.4286V38.5714C0 47.0924 6.90761 54 15.4286 54H38.5714C47.0924 54 54 47.0924 54 38.5714V15.4286C54 6.90761 47.0924 0 38.5714 0Z"
STYLE = {  # tile fill, 1px edge (visible on a dark Desk), glyph; blue matches bpt.svg (solid, and subtle at 9%)
  "solid": ("#18181b", "#3f3f46", "#fafafa"),
  "subtle": ("#f4f4f5", "#e4e4e7", "#18181b"),
}
STYLE_BLUE = {"solid": ("#0455B5", "#0455B5", "#ffffff"), "subtle": ('#0455B5" fill-opacity="0.09', "none", "#0455B5")}
glyphs = {n: urllib.request.urlopen(LUCIDE.format(n)).read().decode() for n in set(MAP.values())}
for variant in STYLE:
  os.makedirs(f"{OUT}/{variant}", exist_ok=True)
  for label, name in MAP.items():
    fill, edge, ink = (STYLE_BLUE if label in BLUE else STYLE)[variant]
    body = re.search(r"<svg[^>]*>(.*)</svg>", glyphs[name], re.S).group(1)
    body = re.sub(r"\s+", " ", body).strip()
    svg = (f'<svg width="54" height="54" viewBox="0 0 54 54" fill="none" xmlns="http://www.w3.org/2000/svg">\n'
      f'<!-- glyph: Lucide "{name}" (ISC licence, lucide.dev) -->\n'
      f'<path d="{TILE}" fill="{fill}"/>\n'
      f'<path d="{TILE}" transform="translate(.5 .5) scale(.98148)" stroke="{edge}"/>\n'
      f'<g transform="translate(13 13) scale(1.16667)" stroke="{ink}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">{body}</g>\n'
      f'</svg>\n')
    fname = label.lower().replace(" ", "_").replace("-", "_") + ".svg"
    open(f"{OUT}/{variant}/{fname}", "w").write(svg)
print("wrote", len(MAP) * 2)
