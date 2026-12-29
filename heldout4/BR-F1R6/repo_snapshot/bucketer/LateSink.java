package com.parcel.bucketer;

final class LateSink {
    private final Duration maxDelay;

    LateSink(Duration maxDelay) {
        this.maxDelay = maxDelay;
    }

    boolean isLate(Scan scan) {
        return scan.eventTime().isBefore(scan.receivedAt().minus(maxDelay));
    }
}
