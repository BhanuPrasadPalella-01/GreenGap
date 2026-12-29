fun slot(p: Pickup): Slot? {
    if (p.lat == null || p.lon == null) return reject(p, "missing_point")
    return grid.nearest(p.lat, p.lon)
}

fun summary(ok: Int, bad: Int) = mapOf("ok" to ok, "rejected" to bad)
