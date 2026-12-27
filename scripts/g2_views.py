"""Generate the national and field maps from a staged G2 reference package."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3

from address_export import encode
from field_addresses import replace_once
import field_view
from hillside import VERSION as SITES
import hillside_overview as overview
import hillside_view
import national_catalog as nc


SCRIPTS = Path(__file__).parent
VERSION = "2026.8-G2"
ADDRESSES = "2026.8-A4"


def payload(data):
    return encode(data).replace("<", "\\u003c")


def country_page(field):
    with closing(nc.read(field / "solmara.gpkg")) as db:
        db.row_factory = sqlite3.Row
        data = {"places": overview.settlements(db, field), "chart": overview.chart(db)}
    page = (SCRIPTS / "hillside_overview.html").read_text()
    for old, new in (
        ("@VERSION@", VERSION),
        ('href="index.html#terraces/0"', 'href="Field.html#terraces/0"'),
        (
            '<a href="index.html">Market Square and landmarks</a>',
            """<a href="Field.html">Market Square</a>
      <a href="Field.html#landmarks/0">Landmarks and local directions</a>
      <a id="growth" href="Growth.html">Settlement growth</a>""",
        ),
        (
            '  el("addresses").href = ',
            """  el("growth").href = "Growth.html" + (p.id ? "#"+p.id+"/2026" : "");
  el("growth").textContent = p.id ? "Growth of " + p.name : "Settlement growth";
  el("addresses").href = """,
        ),
        (
            '<a href="Crossings.html">',
            """<a href="cartography/Simulations.html">Scenario maps</a>
      <a href="Crossings.html">""",
        ),
        (
            '<a href="Studies.qgz">',
            """<a href="cartography/Chart.qgz">Atlas chart · QGIS</a>
      <a href="Studies.qgz">""",
        ),
        (
            '<a href="FIELD.md">Field guide and methods · Markdown</a>',
            """<a href="reference.json">Reference edition · JSON</a>
      <a href="REFERENCE.md">Guide and methods · Markdown</a>""",
        ),
        (
            "National base 2026.8 · Addresses A3 · Housing H2 · Climate C2",
            f"Reference {VERSION} · Addresses {ADDRESSES} · Housing 2026.8-H3 · Climate 2026.8-C3 · Hillside sites {SITES}",
        ),
        ("From each registered home,", "From each registered door,"),
        (
            "It excludes queues and hospital capacity.",
            "It excludes indoor steps, queues and hospital capacity.",
        ),
    ):
        page = replace_once(page, old, new)
    return replace_once(page, "@DATA@", payload(data))


def streets(db):
    """Keep the regional network except where a current doorstep walk replaces it."""
    roads, kinds = field_view.streets(db)
    for (edge,) in db.execute(
        """SELECT id FROM net_edges WHERE kind='approach'
           AND name IN (SELECT id FROM home_access)"""
    ):
        del roads[edge], kinds[edge]
    # home_access is already in UTM 44S, unlike the regional edges.
    for walk, line in field_view.indices(db, "home_access", "walk_id").items():
        roads[walk] = line
        kinds[walk] = "trail"
    return roads, kinds


def dataset(field):
    with (
        closing(nc.read(field / "addresses/addresses.gpkg")) as addresses,
        closing(nc.read(field / "solmara.gpkg")) as db,
    ):
        names = dict(addresses.execute("SELECT id,name FROM localities"))
        network = streets(db)
        return field_view.market(field, addresses, db, network) | dict(
            terraces=field_view.sites(field, addresses, network, names),
            landmarks=field_view.marks(field, addresses, network, names),
        )


def field_page(field):
    sites = json.loads((field / "terraces/terraces.json").read_text())
    if sites["revision"] != SITES or sites.get("context") != VERSION:
        raise ValueError(
            f"Expected {SITES} terraces with {VERSION} walks and clearances"
        )
    data = dataset(field)
    hillside_view.update_cards(
        data["terraces"], sites, field / "terraces/terraces.gpkg"
    )
    page = (SCRIPTS / "field_view.html").read_text()
    script = (SCRIPTS / "hillside_view.js").read_text()
    footer = '<footer id="more"><div class="links">'
    choose = "function choose(next,number=0){"
    for old, new in (
        ("Edition 2026.8", f"Edition {VERSION}"),
        (
            footer,
            footer
            + '<a href="index.html">National overview</a><a id="growth" href="Growth.html">Settlement growth</a>',
        ),
        (
            "function link(place,door,extra,label){",
            """function link(place,door,extra,label){
 const suffix=mode==="terraces"?"/2026/"+state().building_id:"/2026";
 $("growth").href="Growth.html#"+place+suffix;
 $("growth").textContent=mode==="terraces"?"This home on the growth map":"Local settlement growth";""",
        ),
        (choose, choose + "\n sectionHome=null;"),
        (
            """   if(t.steps){
     const u=end[0]-start[0],v=end[1]-start[1],l=Math.hypot(u,v);
     for(const [x,y] of p.slice(1,-1))s+=path([[x-.48*v/l,y+.48*u/l],[x+.48*v/l,y-.48*u/l]],ink,1.3);
   }""",
            "   if(t.steps)s+=outdoorRisers(p,path);",
        ),
        ("function terraces(){", script + "\nfunction singleTerrace(){"),
    ):
        page = replace_once(page, old, new)
    return replace_once(page, "%%VIEW%%", payload(data))


def build(field: Path):
    with closing(nc.read(field / "addresses/addresses.gpkg")) as db:
        if db.execute("SELECT version,parent FROM edition").fetchall() not in (
            [("STAGED-A4", VERSION)],
            [(ADDRESSES, VERSION)],
        ):
            raise ValueError(f"Expected an A4 address register for {VERSION}")
    pages = {
        field / "index.html": country_page(field),
        field / "Field.html": field_page(field),
    }
    for dest in pages:
        if dest.is_symlink() or (dest.exists() and dest.stat().st_nlink != 1):
            raise ValueError(f"Refusing to overwrite a linked map at {dest.name}")
    for dest, page in pages.items():
        dest.write_text(page)
