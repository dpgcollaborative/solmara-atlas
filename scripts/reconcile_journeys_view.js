function healthComparison() {
  if (site.category !== "health") return "";
  const rows = ["dry", "rainy"].map((season) => {
    const reach = (key) => count(study.health.find((r) => r.case === key && r.season === season).within60);
    return "<tr><td>" + (season === "dry" ? "Dry" : "Rainy") + "</td><td>" + reach("official") +
      "</td><td>" + reach("plus15") + "</td></tr>";
  });
  return "<h3>Nearest of 102 health centres</h3>" +
    "<p>Residents within one hour by mixed transport. Seven centres have mapped service stops. The other 95 use settlement stops. The last column adds 15 minutes at those stops before choosing a destination again.</p>" +
    "<table><tr><th>Season</th><th>To stop</th><th>With extra time</th></tr>" + rows.join("") +
    "</table><p>This national estimate uses the G2 travel model, independent of the travel profile, local proposal or service hours. <a href='health_access.csv'>Download the comparison</a>.</p>" +
    "<h3>Individual journeys to 14 named entrances</h3>";
}
