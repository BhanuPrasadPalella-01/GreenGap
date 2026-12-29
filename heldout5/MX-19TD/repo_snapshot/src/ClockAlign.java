package com.parcelhaus.lockers;

final class ClockAlign {
    static final long TOLERANCE_S = 900;

    /** Event times without a zone are read as UTC. */
    static boolean keep(LockerEvent e) {
        long skew = Times.parseUtcDefault(e.rawTime()) - e.receivedAt();
        return Math.abs(skew) <= TOLERANCE_S;
    }
}
