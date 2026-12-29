package lockers;

public final class DedupeJob {
    private final KeyStore store;
    private final Sink sink;

    DedupeJob(KeyStore store, Sink sink) {
        this.store = store;
        this.sink = sink;
    }

    /** Lockers resend events after a lost connection. Only the first copy goes on. */
    void onEvent(LockerEvent e) {
        if (store.putIfAbsent(EventKey.of(e))) {
            sink.emit(e);
        } else {
            Counters.DUPLICATES.increment();
        }
    }
}
