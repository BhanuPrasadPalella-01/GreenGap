package lockers;

/** Identity of a locker event inside the dedupe store (TTL 30 minutes). */
public record EventKey(String lockerId, EventKind kind) {

    public static EventKey of(LockerEvent e) {
        return new EventKey(e.lockerId(), e.kind());
    }
}
